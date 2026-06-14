#!/usr/bin/env python3
"""
Asian-platform direct harvester (Option #4).

Bypasses Serper and discovers candidate URLs directly from each platform's
native search / tag / room surface (Naver, Brunch, Hatena, Pantip), then
processes them through the existing extraction + v2.3 filter pipeline.

Acceptance is strict — the v2.3 filter still requires:
  * fandom + visit verb + first-person in the same window
  * minimum word count, fandom density, anti-pattern hits, etc.

Outputs
-------
output/accepted/posts_asian.jsonl    accepted records (deduped vs seen URLs)
output/rejected/posts_asian.jsonl    rejection log
output/urls_seen.txt                 shared URL ledger (same as main harvester)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml
from tqdm import tqdm

from asian_direct_discovery import discover_all_asian_direct
from extractor import extract_article
from filters import evaluate

logger = logging.getLogger("asian_direct_harvester")


class AsianDirectHarvester:
    def __init__(self, config_path: str = "config.yaml"):
        with open(config_path) as fh:
            self.cfg = yaml.safe_load(fh)

        out_dir = Path(self.cfg["output"]["directory"])
        (out_dir / "accepted").mkdir(parents=True, exist_ok=True)
        (out_dir / "rejected").mkdir(parents=True, exist_ok=True)

        self.accepted_path = out_dir / "accepted" / "posts_asian.jsonl"
        self.rejected_path = out_dir / "rejected" / "posts_asian.jsonl"
        self.seen_path = out_dir / "urls_seen.txt"
        self.urls_seen = self._load_seen()

    def _load_seen(self) -> set[str]:
        if self.seen_path.exists():
            return set(self.seen_path.read_text().strip().splitlines())
        return set()

    def _mark_seen(self, url: str) -> None:
        self.urls_seen.add(url)
        with open(self.seen_path, "a") as f:
            f.write(url + "\n")

    def _write_accepted(self, record: dict) -> None:
        with open(self.accepted_path, "a") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _write_rejected(self, record: dict) -> None:
        with open(self.rejected_path, "a") as f:
            slim = {k: v for k, v in record.items() if k != "text"}
            slim["text_preview"] = (record.get("text") or "")[:300]
            f.write(json.dumps(slim, ensure_ascii=False) + "\n")

    def _process(self, url: str, fandom_hint: str | None, lang: str, stats: dict) -> None:
        if url in self.urls_seen:
            stats["already_seen"] += 1
            return
        self._mark_seen(url)

        try:
            article = extract_article(url, timeout=self.cfg["extraction"].get("timeout", 30))
        except Exception as exc:
            logger.debug("extract error %s: %s", url, exc)
            self._write_rejected({"url": url, "source": f"asian_direct:{lang}",
                                   "reject_reason": f"extract_error:{exc}"})
            stats["fetched_failed"] += 1
            return
        if article is None:
            self._write_rejected({"url": url, "source": f"asian_direct:{lang}",
                                   "reject_reason": "extraction_returned_none"})
            stats["fetched_failed"] += 1
            return

        stats["fetched_ok"] += 1
        evaluated = evaluate(article, fandom_hint, self.cfg["filtering"])
        evaluated["source"] = f"asian_direct:{lang}"
        evaluated["fandom_hint"] = fandom_hint
        evaluated["harvested_at"] = datetime.now(timezone.utc).isoformat()

        if evaluated["accepted"]:
            self._write_accepted(evaluated)
            stats["accepted"] += 1
            logger.info("✓ %s [%s, %s, %dw]",
                        evaluated["domain"],
                        evaluated.get("detected_fandom") or fandom_hint or "?",
                        evaluated["language"], evaluated.get("word_count", 0))
        else:
            self._write_rejected(evaluated)
            stats["rejected"] += 1

    def run(self, fandoms: list[str], *, lang_filter: list[str] | None,
            max_pages: int, per_keyword_cap: int) -> dict:
        stats = {
            "discovered": 0, "already_seen": 0, "fetched_ok": 0,
            "fetched_failed": 0, "accepted": 0, "rejected": 0,
        }

        logger.info("Discovering candidate URLs across Asian platforms …")
        cands = discover_all_asian_direct(
            fandoms,
            lang_filter=lang_filter,
            max_pages=max_pages,
            per_keyword_cap=per_keyword_cap,
        )
        stats["discovered"] = len(cands)
        logger.info("Discovery → %d candidate URLs", len(cands))

        fetch_delay = self.cfg["extraction"].get("delay_between_fetches", 1.5)
        for url, fandom_hint, lang in tqdm(cands, desc="Asian-direct", unit="url"):
            self._process(url, fandom_hint, lang, stats)
            time.sleep(fetch_delay)
        return stats


def main():
    parser = argparse.ArgumentParser(description="Asian platform direct harvester")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--fandom", help="Restrict to a single fandom key")
    parser.add_argument("--lang", help="Comma-separated language filter (ja,ko,th)")
    parser.add_argument("--max-pages", type=int, default=2,
                        help="Max search/tag result pages per query")
    parser.add_argument("--per-keyword-cap", type=int, default=40,
                        help="Hard cap of URLs from any single keyword")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr),
                  logging.FileHandler("asian_direct_harvester.log", encoding="utf-8")],
    )
    for noisy in ("trafilatura", "urllib3", "charset_normalizer"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    h = AsianDirectHarvester(config_path=args.config)
    fandoms = [args.fandom] if args.fandom else h.cfg["fandoms"]
    lang_filter = [s.strip() for s in args.lang.split(",")] if args.lang else None

    stats = h.run(
        fandoms,
        lang_filter=lang_filter,
        max_pages=args.max_pages,
        per_keyword_cap=args.per_keyword_cap,
    )

    print(f"\n{'='*70}\n  ASIAN-DIRECT HARVEST COMPLETE\n{'='*70}")
    for k, v in stats.items():
        print(f"  {k:25s} {v:>7,}")
    print(f"\n  Accepted → {h.accepted_path}")
    print(f"  Rejected → {h.rejected_path}\n")


if __name__ == "__main__":
    main()
