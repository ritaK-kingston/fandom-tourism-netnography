"""Transcript extraction for YouTube candidates.

Two strategies:
  A. youtube-transcript-api  — fetch manual / auto-generated captions.
                               Free, fast, no audio download.
  B. faster-whisper          — only when (A) yields nothing or text is too
                               short. Downloads audio with yt-dlp, transcribes
                               locally with large-v3, then deletes the audio.

Each candidate row from `candidates.jsonl` is processed in turn.  The function
`transcript_for(candidate, ...)` returns a dict augmented with `text`,
`language`, `caption_source` and `transcript_words`.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
)

logger = logging.getLogger("youtube_transcripts")


# yt-dlp subtitle fetch is the *primary* caption source — it talks to a
# different YouTube endpoint than youtube-transcript-api and is much harder
# to rate-limit per-IP. We use youtube-transcript-api only as a fallback.
#
# Set YT_DLP_COOKIES_FROM_BROWSER=chrome|firefox|safari in the environment to
# pass --cookies-from-browser to yt-dlp; that authenticates with the user's
# logged-in YouTube session and effectively removes IP-based throttling.
_COOKIES_FROM_BROWSER = os.environ.get("YT_DLP_COOKIES_FROM_BROWSER", "").strip()


# Language-code priority per `language_hint`. We try the candidate's hinted
# language first, then fallbacks (the show might be in English even if the
# query was Japanese).  Maps directly to YouTube caption codes.
_LANG_FALLBACKS: dict[str, list[str]] = {
    "en": ["en", "en-US", "en-GB"],
    "ja": ["ja", "ja-JP", "en"],
    "ko": ["ko", "ko-KR", "en"],
    "zh": ["zh-Hans", "zh-CN", "zh", "zh-Hant", "zh-TW", "en"],
    "th": ["th", "th-TH", "en"],
    "es": ["es", "es-ES", "es-419", "en"],
    "fr": ["fr", "fr-FR", "en"],
    "de": ["de", "de-DE", "en"],
    "it": ["it", "it-IT", "en"],
    "pt": ["pt", "pt-BR", "pt-PT", "en"],
}


@dataclass
class TranscriptResult:
    text: str
    language: str
    caption_source: str   # 'manual' | 'auto-generated' | 'whisper' | 'none'
    duration_used_s: Optional[float] = None
    error: Optional[str] = None


# ── Strategy A: yt-dlp subtitle extraction (PRIMARY) ───────────────────


def _ytdlp_base_cmd() -> list[str]:
    cmd = [
        "yt-dlp",
        "--quiet", "--no-warnings",
        "--no-playlist",
        "--skip-download",
        # `web` client serves the most subtitle tracks; android/ios are
        # backups when web is blocked.
        "--extractor-args", "youtube:player_client=web,android,ios",
        # Sleep between API requests so we don't trigger global rate-limits.
        "--sleep-requests", "1",
    ]
    if _COOKIES_FROM_BROWSER:
        cmd += ["--cookies-from-browser", _COOKIES_FROM_BROWSER]
    return cmd


_VTT_TIMING_RE = re.compile(r"^\d{2}:\d{2}:\d{2}\.\d{3} --> ")
_VTT_TAG_RE = re.compile(r"<[^>]+>")
_VTT_INLINE_TS = re.compile(r"<\d{2}:\d{2}:\d{2}\.\d{3}>")


def _parse_vtt(path: Path) -> str:
    """Strip VTT timing/header/tag noise and return plain text."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    lines = raw.splitlines()
    cues: list[str] = []
    prev_text = ""
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if s.startswith("WEBVTT") or s.startswith("NOTE") or s.startswith("STYLE"):
            continue
        if s.startswith("Kind:") or s.startswith("Language:"):
            continue
        if "-->" in s and _VTT_TIMING_RE.match(s):
            continue
        if s.isdigit():
            continue
        s = _VTT_INLINE_TS.sub("", s)
        s = _VTT_TAG_RE.sub("", s).strip()
        if not s or s == prev_text:
            continue
        cues.append(s)
        prev_text = s
    return " ".join(cues)


def _ytdlp_lang_priority(language_hint: str) -> list[str]:
    """Subtitle language codes to try, in order."""
    return _LANG_FALLBACKS.get(language_hint, [language_hint, "en"])


def _fetch_via_ytdlp_subs(video_id: str, language_hint: str) -> Optional[TranscriptResult]:
    """Try yt-dlp's subtitle download (manual subs first, then auto-subs)."""
    work = Path(tempfile.mkdtemp(prefix=f"sub_{video_id}_"))
    try:
        # Try manual subs first across the language priority order.
        for prefer_auto in (False, True):
            for code in _ytdlp_lang_priority(language_hint):
                cmd = _ytdlp_base_cmd() + [
                    "--write-auto-subs" if prefer_auto else "--write-subs",
                    "--sub-langs", code,
                    "--convert-subs", "vtt",
                    "--output", str(work / "%(id)s.%(ext)s"),
                    f"https://www.youtube.com/watch?v={video_id}",
                ]
                try:
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                except subprocess.TimeoutExpired:
                    continue

                if r.returncode != 0:
                    err = (r.stderr or "")[-400:]
                    # If we hit a hard block, surface it.
                    if "Sign in to confirm" in err or "HTTP Error 429" in err:
                        return TranscriptResult("", "", "none",
                                                error="ytdlp_blocked")
                    continue

                # Find any .vtt that lands in `work` (yt-dlp adds .<lang>.vtt suffix)
                vtt_files = list(work.glob(f"{video_id}*.vtt"))
                if not vtt_files:
                    continue
                text = _parse_vtt(vtt_files[0])
                # Clean up so subsequent loops don't pick up a stale file
                for f in vtt_files:
                    f.unlink(missing_ok=True)
                if not text:
                    continue
                return TranscriptResult(
                    text=text,
                    language=code,
                    caption_source="auto-generated" if prefer_auto else "manual",
                )
        return None
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ── Strategy B: youtube-transcript-api (FALLBACK) ──────────────────────


def _fetch_via_api(video_id: str, language_hint: str) -> Optional[TranscriptResult]:
    """Try the youtube-transcript-api library; secondary path when yt-dlp misses."""
    api = YouTubeTranscriptApi()
    try:
        tlist = api.list(video_id)
    except (TranscriptsDisabled, VideoUnavailable) as e:
        return TranscriptResult("", "", "none", error=type(e).__name__)
    except Exception as e:
        return TranscriptResult("", "", "none", error=f"list:{type(e).__name__}")

    fallbacks = _LANG_FALLBACKS.get(language_hint, [language_hint, "en"])

    for prefer_manual in (True, False):
        for code in fallbacks:
            try:
                if prefer_manual:
                    track = tlist.find_manually_created_transcript([code])
                else:
                    track = tlist.find_generated_transcript([code])
            except NoTranscriptFound:
                continue
            except Exception:
                continue
            try:
                fetched = track.fetch()
            except Exception as e:
                logger.debug("Fetch error %s for %s/%s: %s",
                             type(e).__name__, video_id, code, e)
                continue
            text = " ".join(s.text for s in fetched.snippets if s.text).strip()
            if text:
                return TranscriptResult(
                    text=text,
                    language=track.language_code,
                    caption_source="auto-generated" if track.is_generated else "manual",
                )
    return None


# ── Whisper fallback ──────────────────────────────────────────────────


_WHISPER_MODEL = None


def _whisper_model(model_name: str, compute_type: str):
    """Lazy-load a single shared `faster_whisper.WhisperModel`."""
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        from faster_whisper import WhisperModel
        logger.info("Loading faster-whisper model %s (compute_type=%s) …",
                    model_name, compute_type)
        _WHISPER_MODEL = WhisperModel(
            model_name,
            device="cpu",        # CPU is reliable across macOS versions; large-v3 fits
            compute_type=compute_type,
            cpu_threads=max(1, (os.cpu_count() or 4) - 2),
        )
    return _WHISPER_MODEL


def _download_audio(video_id: str, dest_dir: Path) -> Optional[Path]:
    """Use yt-dlp to fetch the audio track to a temp dir; return path or None."""
    out_template = str(dest_dir / "%(id)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "--quiet", "--no-warnings",
        "--no-playlist",
        "-f", "bestaudio[ext=m4a]/bestaudio/best",
        "--extract-audio", "--audio-format", "mp3",
        "--audio-quality", "5",       # 5 ≈ 130 kbps VBR; fine for ASR
        "--output", out_template,
        f"https://www.youtube.com/watch?v={video_id}",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        logger.warning("yt-dlp timed out for %s", video_id)
        return None
    if r.returncode != 0:
        logger.warning("yt-dlp failed for %s: %s", video_id, r.stderr.strip()[-200:])
        return None
    # Find the produced .mp3
    for p in dest_dir.iterdir():
        if p.suffix == ".mp3" and p.stem.startswith(video_id):
            return p
    return None


def _fetch_via_whisper(video_id: str, language_hint: str,
                       model_name: str, compute_type: str,
                       beam_size: int) -> Optional[TranscriptResult]:
    """Download audio, transcribe with Whisper, return text."""
    work = Path(tempfile.mkdtemp(prefix=f"yt_{video_id}_"))
    try:
        audio = _download_audio(video_id, work)
        if not audio:
            return TranscriptResult("", "", "none", error="audio_download_failed")

        model = _whisper_model(model_name, compute_type)
        # Whisper's language code is "ja", "ko", "zh", "th", "en", "es", …
        # Use the hint if it maps cleanly; otherwise let Whisper auto-detect.
        wh_lang = language_hint if language_hint in {
            "en", "ja", "ko", "zh", "th", "es", "fr", "de", "it", "pt",
        } else None

        segments, info = model.transcribe(
            str(audio),
            language=wh_lang,
            beam_size=beam_size,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500},
            condition_on_previous_text=False,
        )
        chunks = [seg.text for seg in segments]
        text = " ".join(c.strip() for c in chunks if c).strip()
        if not text:
            return TranscriptResult("", info.language or "", "none",
                                    error="whisper_empty_transcript")
        return TranscriptResult(
            text=text,
            language=info.language or wh_lang or language_hint,
            caption_source="whisper",
            duration_used_s=info.duration,
        )
    finally:
        shutil.rmtree(work, ignore_errors=True)


def transcript_for(candidate: dict, *,
                   try_whisper: bool,
                   whisper_model_name: str = "large-v3",
                   whisper_compute_type: str = "int8",
                   whisper_beam_size: int = 5,
                   min_words_for_caption: int = 350,
                   per_request_delay: float = 0.0) -> TranscriptResult:
    """High-level: yt-dlp subs first, transcript-api as fallback, then Whisper."""
    video_id = candidate["video_id"]
    language_hint = candidate.get("language_hint") or "en"

    # Strategy A: yt-dlp subtitles (much less rate-limited than transcript-api).
    yt_result = _fetch_via_ytdlp_subs(video_id, language_hint)

    # Strategy B: youtube-transcript-api fallback (only if yt-dlp had nothing).
    api_result: Optional[TranscriptResult] = None
    if not yt_result or not yt_result.text:
        api_result = _fetch_via_api(video_id, language_hint)

    # Honour the politeness delay between API hits.
    if per_request_delay > 0:
        time.sleep(per_request_delay)

    # Pick the better of the two by word count.
    best = max(
        (r for r in (yt_result, api_result) if r and r.text),
        key=lambda r: len(r.text.split()),
        default=None,
    )

    if best and len(best.text.split()) >= min_words_for_caption:
        return best

    if not try_whisper:
        if best and best.text:
            return best
        # No caption text at all — surface the error from whichever path tried.
        err = (yt_result.error if yt_result else None) \
              or (api_result.error if api_result else None) \
              or "no_captions"
        return TranscriptResult("", "", "none", error=err)

    return _fetch_via_whisper(
        video_id, language_hint,
        whisper_model_name, whisper_compute_type, whisper_beam_size,
    )


def load_candidates(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
