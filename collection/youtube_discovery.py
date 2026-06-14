"""YouTube candidate discovery via yt-dlp's ytsearchNN: meta-search.

Surfaces ~50 candidates per query (deduplicated by `video_id` across queries),
applies a 3–60 min duration filter, and writes one CSV-ish JSONL row per
candidate to disk so the downstream transcript pass can resume independently.

Usage:
    python3 youtube_discovery.py \
        --seeds   youtube_seeds.yaml \
        --output  output/youtube/candidates.jsonl \
        [--per-query 50] [--min-duration 180] [--max-duration 3600]
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import yaml
import yt_dlp

logger = logging.getLogger("youtube_discovery")


# We use yt-dlp's "extract_flat" mode for metadata-only listings.  That gives us
# video_id, title, channel, duration, view_count, language etc. without
# downloading the actual media.
_YDL_OPTS_BASE: dict = {
    "quiet": True,
    "no_warnings": True,
    "extract_flat": True,
    "skip_download": True,
    "extractor_args": {
        "youtube": {
            # Force the 'web' client so we don't get rate-limited by the
            # mweb / Android client (which sometimes returns short stubs).
            "player_client": ["web"],
        }
    },
    "socket_timeout": 30,
}


def search_one(query: str, per_query: int, retries: int = 2) -> list[dict]:
    """Issue a single `ytsearchNN:` query; return list of entry dicts."""
    opts = {**_YDL_OPTS_BASE, "default_search": "ytsearch"}
    search_term = f"ytsearch{per_query}:{query}"
    for attempt in range(retries + 1):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(search_term, download=False)
            return info.get("entries", []) or []
        except Exception as e:
            logger.warning("Search retry %s for %r: %s", attempt + 1, query, e)
            time.sleep(2 ** attempt)
    logger.error("Giving up on query %r", query)
    return []


def normalise(entry: dict, fandom: str, language: str, query: str) -> dict | None:
    """Flatten a yt-dlp entry into the schema we store."""
    if not entry:
        return None
    video_id = entry.get("id") or entry.get("video_id")
    if not video_id:
        return None
    url = entry.get("url") or f"https://www.youtube.com/watch?v={video_id}"
    duration = entry.get("duration")
    return {
        "video_id": video_id,
        "url": url if url.startswith("http") else f"https://www.youtube.com/watch?v={video_id}",
        "title": entry.get("title", "") or "",
        "channel": entry.get("channel") or entry.get("uploader") or "",
        "channel_id": entry.get("channel_id") or entry.get("uploader_id") or "",
        "duration_s": int(duration) if isinstance(duration, (int, float)) else None,
        "view_count": entry.get("view_count"),
        "publish_date": entry.get("upload_date"),
        "description_snippet": (entry.get("description") or "")[:400],
        "fandom_hint": fandom,
        "language_hint": language,
        "discovered_via": query,
    }


def passes_duration(c: dict, min_d: int, max_d: int) -> bool:
    d = c.get("duration_s")
    if d is None:
        return True
    return min_d <= d <= max_d


def run(seeds_path: Path, out_path: Path, per_query: int,
        min_d: int, max_d: int, delay: float) -> None:
    seeds = yaml.safe_load(seeds_path.read_text(encoding="utf-8"))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    seen: dict[str, dict] = {}
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                seen[row["video_id"]] = row
        logger.info("Resuming with %d candidates already on disk", len(seen))

    flat_queries: list[tuple[str, str, str]] = []
    for fandom, by_lang in seeds.items():
        if not isinstance(by_lang, dict):
            continue
        for language, queries in by_lang.items():
            for q in queries or []:
                flat_queries.append((fandom, language, q))
    logger.info("Total queries to issue: %d", len(flat_queries))

    new_count = 0
    rejected_duration = 0
    for i, (fandom, language, query) in enumerate(flat_queries, 1):
        logger.info("[%d/%d] %s · %s · %r", i, len(flat_queries), fandom, language, query)
        entries = search_one(query, per_query)
        for entry in entries:
            c = normalise(entry, fandom, language, query)
            if not c:
                continue
            if c["video_id"] in seen:
                continue
            if not passes_duration(c, min_d, max_d):
                rejected_duration += 1
                continue
            seen[c["video_id"]] = c
            new_count += 1
        # Persist after every query so we can interrupt safely.
        with open(out_path, "w", encoding="utf-8") as f:
            for row in seen.values():
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        if delay > 0:
            time.sleep(delay)

    logger.info("Discovery done: %d total candidates (+%d new) — rejected by duration: %d",
                len(seen), new_count, rejected_duration)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", default="youtube_seeds.yaml")
    parser.add_argument("--output", default="output/youtube/candidates.jsonl")
    parser.add_argument("--per-query", type=int, default=50)
    parser.add_argument("--min-duration", type=int, default=180,
                        help="Reject videos shorter than this many seconds.")
    parser.add_argument("--max-duration", type=int, default=3600,
                        help="Reject videos longer than this many seconds.")
    parser.add_argument("--delay", type=float, default=0.5,
                        help="Seconds between queries (politeness).")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    run(Path(args.seeds), Path(args.output), args.per_query,
        args.min_duration, args.max_duration, args.delay)


if __name__ == "__main__":
    main()
