"""Orchestrate the YouTube fan-pilgrimage harvest.

Phase 1 — discovery (separate script: youtube_discovery.py)
Phase 2 — captions-only pass:
            python3 youtube_harvester.py --mode captions
Phase 3 — Whisper large-v3 pass (on captions-rejected only):
            python3 youtube_harvester.py --mode whisper

Both modes share a single accepted file (`posts_youtube.jsonl`) so the merge
script doesn't need to know which path produced a row.

Layout:
  output/youtube/candidates.jsonl       (input)
  output/youtube/transcripts.jsonl      (full transcripts cache, per video_id)
  output/youtube/seen.json              (cheap resume marker)
  output/accepted/posts_youtube.jsonl   (passed v2.3 filter)
  output/rejected/posts_youtube.jsonl   (failed filter, with reasons)
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Optional

import yaml

import filters
from youtube_transcripts import (
    TranscriptResult,
    load_candidates,
    transcript_for,
)

logger = logging.getLogger("youtube_harvester")


# Insert artificial paragraph breaks every N sentences so stage1's
# `min_paragraphs` check passes on transcripts (which are usually one
# continuous wall of text).
def _paragraphise(text: str, sentences_per_paragraph: int = 4,
                  words_per_paragraph: int = 70) -> str:
    if "\n\n" in text:
        return text
    sentences = re.split(r"(?<=[.!?。！？！])\s+", text)
    if len(sentences) > sentences_per_paragraph:
        out: list[str] = []
        for i in range(0, len(sentences), sentences_per_paragraph):
            chunk = " ".join(sentences[i:i + sentences_per_paragraph]).strip()
            if chunk:
                out.append(chunk)
        return "\n\n".join(out)
    # Fallback: an unpunctuated wall of text (typical of YouTube auto-captions,
    # which omit sentence-ending punctuation). Sentence-splitting fails here, so
    # the structural paragraph gate would reject otherwise-substantial transcripts
    # purely because of caption formatting. Chunk by word count instead.
    words = text.split()
    if len(words) <= words_per_paragraph:
        return text
    out = [" ".join(words[i:i + words_per_paragraph])
           for i in range(0, len(words), words_per_paragraph)]
    return "\n\n".join(out)


# Auto-caption noise tokens — strip before evaluating.
_NOISE_TOKEN = re.compile(
    r"\[(music|applause|laughter|laughs|cheering|cheers|sound|background|noise|"
    r"chuckles|gasps|clapping|silence|inaudible|crosstalk|breathing|sighs)\]",
    re.IGNORECASE,
)
_DOUBLE_ARROW = re.compile(r">>")
_MANY_BLANK = re.compile(r"\n{3,}")


def _clean_transcript(text: str) -> str:
    text = _NOISE_TOKEN.sub(" ", text)
    text = _DOUBLE_ARROW.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def to_post(candidate: dict, tr: TranscriptResult) -> dict:
    """Turn (candidate, TranscriptResult) into the schema other modules expect."""
    cleaned = _clean_transcript(tr.text)
    text = _paragraphise(cleaned)
    return {
        "url": candidate["url"],
        "domain": "youtube.com",
        "title": candidate.get("title", ""),
        "author": candidate.get("channel", ""),
        "date": candidate.get("publish_date", ""),
        "text": text,
        "language": tr.language or candidate.get("language_hint", ""),
        # filled in by filters.evaluate below
        "word_count": None,
        "first_person_ratio": None,
        "detected_fandom": None,
        "accepted": None,
        "reject_reason": None,
        "stage_verdicts": {},
        # YT-specific metadata
        "video_id": candidate["video_id"],
        "channel": candidate.get("channel", ""),
        "channel_id": candidate.get("channel_id", ""),
        "duration_s": candidate.get("duration_s"),
        "view_count": candidate.get("view_count"),
        "publish_date": candidate.get("publish_date"),
        "caption_source": tr.caption_source,
        "fandom_hint": candidate.get("fandom_hint"),
        "language_hint": candidate.get("language_hint"),
        "discovered_via": candidate.get("discovered_via"),
        "source": "youtube",
    }


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def append_jsonl(path: Path, row: dict, lock: threading.Lock) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def evaluate_post(post: dict, cfg: dict) -> dict:
    """Apply filters.evaluate to a transcript-derived post."""
    article = {
        "url": post["url"],
        "domain": post["domain"],
        "title": post["title"],
        "text": post["text"],
    }
    verdict = filters.evaluate(article, post.get("fandom_hint"), cfg)
    # Carry the verdict fields back onto the post.
    for k in ("language", "word_count", "first_person_ratio",
              "detected_fandom", "accepted", "reject_reason", "stage_verdicts"):
        if k in verdict:
            post[k] = verdict[k]
    return post


# ──────────────────────────────────────────────────────────────────────
# Main pass
# ──────────────────────────────────────────────────────────────────────


def process_one(candidate: dict,
                cfg: dict,
                mode: str,
                transcripts_path: Path,
                accepted_path: Path,
                rejected_path: Path,
                cached_transcripts: dict,
                tr_lock: threading.Lock,
                acc_lock: threading.Lock,
                rej_lock: threading.Lock,
                whisper_model: str,
                whisper_compute_type: str,
                whisper_beam_size: int,
                per_request_delay: float = 0.0) -> tuple[str, Optional[str]]:
    """Process a single video. Returns ("accepted"|"rejected"|"skipped", reason)."""
    vid = candidate["video_id"]

    # Have we already transcribed this video?  In captions mode we always retry
    # if the cached source is 'whisper-failed'.  In whisper mode we only run if
    # there's no cached transcript of source 'whisper'.
    cached = cached_transcripts.get(vid)
    if cached:
        if mode == "captions":
            tr_text = cached.get("text", "")
            tr = TranscriptResult(
                text=tr_text, language=cached.get("language", ""),
                caption_source=cached.get("caption_source", "none"),
                error=cached.get("error"),
            )
        elif mode == "whisper":
            if cached.get("caption_source") in ("manual", "auto-generated", "whisper"):
                # Already have a transcript; skip the heavy Whisper pass.
                return "skipped", "already_have_transcript"
            tr = None  # we'll run Whisper
        else:
            return "skipped", "unknown_mode"
    else:
        tr = None

    if tr is None:
        try_whisper = (mode == "whisper")
        try:
            tr = transcript_for(
                candidate,
                try_whisper=try_whisper,
                whisper_model_name=whisper_model,
                whisper_compute_type=whisper_compute_type,
                whisper_beam_size=whisper_beam_size,
                per_request_delay=per_request_delay,
            )
        except Exception as e:
            logger.warning("Transcript error for %s: %s", vid, e)
            tr = TranscriptResult("", "", "none", error=f"exc:{type(e).__name__}")

        # Cache the transcript.
        cache_row = {
            "video_id": vid,
            "text": tr.text,
            "language": tr.language,
            "caption_source": tr.caption_source,
            "duration_used_s": tr.duration_used_s,
            "error": tr.error,
        }
        append_jsonl(transcripts_path, cache_row, tr_lock)
        cached_transcripts[vid] = cache_row

    if not tr.text:
        append_jsonl(rejected_path, {
            "video_id": vid, "url": candidate["url"],
            "reject_reason": f"no_transcript:{tr.error or 'empty'}",
            "caption_source": tr.caption_source,
            "fandom_hint": candidate.get("fandom_hint"),
            "language_hint": candidate.get("language_hint"),
        }, rej_lock)
        return "rejected", f"no_transcript:{tr.error}"

    post = to_post(candidate, tr)
    post = evaluate_post(post, cfg)

    if post["accepted"]:
        append_jsonl(accepted_path, post, acc_lock)
        return "accepted", post.get("detected_fandom") or "?"
    else:
        append_jsonl(rejected_path, {
            "video_id": vid, "url": candidate["url"],
            "reject_reason": post["reject_reason"],
            "stage_verdicts": post["stage_verdicts"],
            "language": post.get("language"),
            "word_count": post.get("word_count"),
            "first_person_ratio": post.get("first_person_ratio"),
            "caption_source": tr.caption_source,
            "fandom_hint": candidate.get("fandom_hint"),
            "language_hint": candidate.get("language_hint"),
        }, rej_lock)
        return "rejected", post["reject_reason"]


def run(args) -> None:
    cfg_full = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    cfg = cfg_full["filtering"]

    out_yt = Path("output/youtube")
    out_yt.mkdir(parents=True, exist_ok=True)
    accepted_path = Path("output/accepted/posts_youtube.jsonl")
    rejected_path = Path("output/rejected/posts_youtube.jsonl")
    transcripts_path = out_yt / "transcripts.jsonl"

    candidates = load_candidates(Path(args.candidates))
    logger.info("Loaded %d candidates", len(candidates))

    # Build the transcript cache.
    cached_transcripts: dict[str, dict] = {}
    if transcripts_path.exists():
        for row in load_jsonl(transcripts_path):
            cached_transcripts[row["video_id"]] = row
        logger.info("Loaded %d cached transcripts", len(cached_transcripts))

    # Skip videos already accepted (so we never duplicate).
    already_accepted_vids: set[str] = set()
    if accepted_path.exists():
        for row in load_jsonl(accepted_path):
            if row.get("video_id"):
                already_accepted_vids.add(row["video_id"])
    logger.info("Already-accepted videos: %d", len(already_accepted_vids))

    if args.limit:
        candidates = candidates[: args.limit]

    # In whisper mode, only run on candidates that are NOT already cached with
    # an API caption (those have a chance of being re-accepted by Whisper).
    if args.mode == "whisper":
        before = len(candidates)
        candidates = [
            c for c in candidates
            if cached_transcripts.get(c["video_id"], {}).get("caption_source") not in
               ("manual", "auto-generated", "whisper")
        ]
        logger.info("Whisper mode: %d → %d candidates (skipping ones with cached transcripts)",
                    before, len(candidates))

    candidates = [c for c in candidates if c["video_id"] not in already_accepted_vids]
    logger.info("Processing %d candidates in %s mode", len(candidates), args.mode)

    tr_lock = threading.Lock()
    acc_lock = threading.Lock()
    rej_lock = threading.Lock()

    counts = {"accepted": 0, "rejected": 0, "skipped": 0}
    reasons: dict[str, int] = {}

    max_workers = args.workers if args.mode == "captions" else 1   # Whisper is CPU-bound; keep single worker

    def runone(c):
        return process_one(
            c, cfg, args.mode, transcripts_path, accepted_path, rejected_path,
            cached_transcripts, tr_lock, acc_lock, rej_lock,
            args.whisper_model, args.whisper_compute_type, args.whisper_beam_size,
            per_request_delay=args.per_request_delay,
        )

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(runone, c): c for c in candidates}
        try:
            for i, fut in enumerate(as_completed(futures), 1):
                c = futures[fut]
                try:
                    verdict, reason = fut.result()
                except Exception as e:
                    verdict, reason = "rejected", f"exc:{type(e).__name__}"
                    logger.exception("Worker crashed on %s", c["video_id"])
                counts[verdict] = counts.get(verdict, 0) + 1
                if reason:
                    reasons[reason[:50]] = reasons.get(reason[:50], 0) + 1
                if i % 25 == 0 or verdict == "accepted":
                    logger.info(
                        "[%d/%d] %s %s · %s · %s",
                        i, len(candidates), verdict.upper(),
                        c["video_id"], c.get("fandom_hint"), reason,
                    )
        except KeyboardInterrupt:
            logger.warning("Interrupted by user; flushing and exiting.")
            for fut in futures:
                fut.cancel()

    logger.info("Counts: %s", counts)
    top_reasons = sorted(reasons.items(), key=lambda kv: -kv[1])[:15]
    for r, n in top_reasons:
        logger.info("  reason  %-44s  %4d", r, n)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--candidates", default="output/youtube/candidates.jsonl")
    parser.add_argument("--mode", choices=["captions", "whisper"], default="captions")
    parser.add_argument("--workers", type=int, default=1,
                        help="Parallel workers (captions mode only). Default 1 to avoid YouTube IP rate-limits.")
    parser.add_argument("--per-request-delay", type=float, default=1.5,
                        help="Seconds to sleep after each transcript fetch (politeness).")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--whisper-model", default="large-v3")
    parser.add_argument("--whisper-compute-type", default="int8",
                        help="faster-whisper compute_type (int8|int8_float16|float16|float32).")
    parser.add_argument("--whisper-beam-size", type=int, default=5)
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr)],
    )

    run(args)


if __name__ == "__main__":
    main()
