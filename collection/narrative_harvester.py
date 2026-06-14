#!/usr/bin/env python3
"""
Narrative Harvester — main orchestrator.

Two-phase corpus build:
  PHASE A   Seed-crawl  — every curated source from seed_sources.SEEDS
  PHASE B   Search       — narrative-bridge queries across all fandoms × languages

Every URL discovered runs through extractor.extract_article and the four-stage
filter (filters.evaluate). Accepted records are written to
output/accepted/posts.jsonl; rejected records to output/rejected/posts.jsonl
with their stage verdicts so we can audit precision.

Usage
-----
    python narrative_harvester.py                          # full run
    python narrative_harvester.py --dry-run                # show plan only
    python narrative_harvester.py --skip-seed-crawl
    python narrative_harvester.py --skip-search
    python narrative_harvester.py --tier 1                 # only tier 1 seeds
    python narrative_harvester.py --fandom harry_potter
    python narrative_harvester.py --resume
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

from seed_sources import SEEDS, by_tier
from narrative_queries import generate_narrative_queries
from seed_crawler import discover_urls_for_seed
from search_backends import get_search_backend, hl_gl_for
from extractor import extract_article
from filters import evaluate
from asian_sources import discover_asian_platform_urls

logger = logging.getLogger("narrative_harvester")


class NarrativeHarvester:
    def __init__(self, config_path: str = "config.yaml"):
        with open(config_path) as fh:
            self.cfg = yaml.safe_load(fh)

        out_dir = Path(self.cfg["output"]["directory"])
        (out_dir / "accepted").mkdir(parents=True, exist_ok=True)
        (out_dir / "rejected").mkdir(parents=True, exist_ok=True)
        (out_dir / "raw").mkdir(parents=True, exist_ok=True)

        self.accepted_path = out_dir / "accepted" / "posts.jsonl"
        self.rejected_path = out_dir / "rejected" / "posts.jsonl"
        self.seen_path = out_dir / "urls_seen.txt"
        self.seed_log_path = out_dir / "seed_log.jsonl"
        self.search_log_path = out_dir / "search_log.jsonl"

        self.urls_seen = self._load_seen()
        self.backend = get_search_backend(self.cfg["search"])

    # ── persistence ─────────────────────────────────────────────────────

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

    def _log_seed(self, seed_id: str, urls_found: int) -> None:
        with open(self.seed_log_path, "a") as f:
            f.write(json.dumps({
                "seed_id": seed_id,
                "urls_found": urls_found,
                "ts": datetime.now(timezone.utc).isoformat(),
            }) + "\n")

    def _log_search(self, query: str, fandom: str, lang: str, n: int) -> None:
        with open(self.search_log_path, "a") as f:
            f.write(json.dumps({
                "query": query,
                "fandom": fandom,
                "language": lang,
                "urls_found": n,
                "ts": datetime.now(timezone.utc).isoformat(),
            }) + "\n")

    def _completed_queries(self) -> set[str]:
        if not self.search_log_path.exists():
            return set()
        out: set[str] = set()
        for line in self.search_log_path.read_text().strip().splitlines():
            try:
                out.add(json.loads(line)["query"])
            except (json.JSONDecodeError, KeyError):
                continue
        return out

    def _completed_seeds(self) -> set[str]:
        if not self.seed_log_path.exists():
            return set()
        out: set[str] = set()
        for line in self.seed_log_path.read_text().strip().splitlines():
            try:
                out.add(json.loads(line)["seed_id"])
            except (json.JSONDecodeError, KeyError):
                continue
        return out

    # ── core URL processing ─────────────────────────────────────────────

    def _process_url(self, url: str, fandom_hint: str | None, source_label: str, stats: dict) -> None:
        if url in self.urls_seen:
            return
        self._mark_seen(url)

        try:
            article = extract_article(url, timeout=self.cfg["extraction"].get("timeout", 30))
        except Exception as exc:
            logger.debug("Extraction error %s: %s", url, exc)
            self._write_rejected({"url": url, "source": source_label, "reject_reason": f"extract_error:{exc}"})
            stats["fetched_failed"] += 1
            return

        if article is None:
            self._write_rejected({"url": url, "source": source_label, "reject_reason": "extraction_returned_none"})
            stats["fetched_failed"] += 1
            return

        stats["fetched_ok"] += 1
        evaluated = evaluate(article, fandom_hint, self.cfg["filtering"])
        evaluated["source"] = source_label
        evaluated["fandom_hint"] = fandom_hint
        evaluated["harvested_at"] = datetime.now(timezone.utc).isoformat()

        if evaluated["accepted"]:
            self._write_accepted(evaluated)
            stats["accepted"] += 1
            logger.info("✓ %s [%s, %s, %dw]  %s",
                        evaluated["domain"], fandom_hint or "?", evaluated["language"],
                        evaluated.get("word_count", 0), source_label)
        else:
            self._write_rejected(evaluated)
            stats["rejected"] += 1

    # ── PHASE A: seed crawl ─────────────────────────────────────────────

    def run_seed_crawl(self, tier: int | None = None, fandom_filter: str | None = None,
                       resume: bool = False) -> dict:
        seeds = SEEDS if tier is None else by_tier(tier)
        if fandom_filter:
            seeds = [s for s in seeds if not s["fandom_tag"] or fandom_filter in s["fandom_tag"]]
        if resume:
            done = self._completed_seeds()
            seeds = [s for s in seeds if s["id"] not in done]

        max_per_seed = self.cfg["crawl"].get("max_pages_per_seed", 80)
        fetch_delay = self.cfg["extraction"].get("delay_between_fetches", 1.5)
        all_fandoms = self.cfg["fandoms"]

        stats = {"seeds": 0, "urls_discovered": 0, "fetched_ok": 0, "fetched_failed": 0, "accepted": 0, "rejected": 0}

        logger.info("PHASE A — seed-crawling %d seeds", len(seeds))
        for seed in tqdm(seeds, desc="Seeds", unit="seed"):
            urls = discover_urls_for_seed(seed, self.backend, all_fandoms, max_per_seed=max_per_seed)
            self._log_seed(seed["id"], len(urls))
            stats["seeds"] += 1
            stats["urls_discovered"] += len(urls)

            fandom_hint = seed["fandom_tag"][0] if seed["fandom_tag"] else None
            source_label = f"seed:{seed['id']}"

            for url in urls:
                self._process_url(url, fandom_hint, source_label, stats)
                time.sleep(fetch_delay)

        return stats

    # ── PHASE B: narrative-arc search ───────────────────────────────────

    def run_search(self, fandom_filter: str | None = None, resume: bool = False) -> dict:
        queries = generate_narrative_queries(self.cfg)
        if fandom_filter:
            queries = [(q, f, l) for q, f, l in queries if f == fandom_filter]
        if resume:
            done = self._completed_queries()
            queries = [(q, f, l) for q, f, l in queries if q not in done]

        search_delay = self.cfg["search"].get("delay_between_requests", 2.0)
        fetch_delay = self.cfg["extraction"].get("delay_between_fetches", 1.5)
        num_results = self.cfg["search"].get("results_per_query", 10)

        stats = {"queries": 0, "urls_discovered": 0, "fetched_ok": 0, "fetched_failed": 0, "accepted": 0, "rejected": 0}

        logger.info("PHASE B — narrative-arc search (%d queries)", len(queries))
        for query, fandom, lang in tqdm(queries, desc="Queries", unit="query"):
            hl, gl = hl_gl_for(lang)
            urls = self.backend.search(query, num_results=num_results, hl=hl, gl=gl)
            self._log_search(query, fandom, lang, len(urls))
            stats["queries"] += 1
            stats["urls_discovered"] += len(urls)

            for url in urls:
                self._process_url(url, fandom, f"search:{lang}:{fandom}", stats)
                time.sleep(fetch_delay)

            time.sleep(search_delay)

        return stats

    # ── PHASE C: Asian platform deep-narrative discovery ────────────────

    def run_asian_discovery(self, fandom_filter: str | None = None) -> dict:
        fandoms = [fandom_filter] if fandom_filter else self.cfg["fandoms"]
        fetch_delay = self.cfg["extraction"].get("delay_between_fetches", 1.5)

        stats = {"asian_urls_discovered": 0, "fetched_ok": 0, "fetched_failed": 0,
                 "accepted": 0, "rejected": 0}

        logger.info("PHASE C — Asian-platform deep-narrative discovery")
        results = discover_asian_platform_urls(self.backend, fandoms, max_per_query=10)
        stats["asian_urls_discovered"] = len(results)
        logger.info("Asian discovery → %d candidate URLs", len(results))

        for url, fandom, lang in tqdm(results, desc="Asian", unit="url"):
            self._process_url(url, fandom, f"asian:{lang}:{fandom}", stats)
            time.sleep(fetch_delay)

        return stats

    # ── dry-run preview ─────────────────────────────────────────────────

    def dry_run(self) -> None:
        from asian_sources import generate_asian_platform_queries
        seeds = SEEDS
        queries = generate_narrative_queries(self.cfg)
        asian_queries = generate_asian_platform_queries(self.cfg["fandoms"])
        print(f"\n{'='*70}")
        print("  NARRATIVE HARVESTER — DRY RUN")
        print(f"{'='*70}")
        print(f"\n  PHASE A — {len(seeds)} curated seeds")
        for t in (1, 2, 3, 4):
            print(f"    Tier {t}: {len(by_tier(t))} seeds")
        print(f"\n  PHASE B — {len(queries)} narrative-arc search queries")
        print(f"  PHASE C — {len(asian_queries)} Asian-platform deep queries")
        from collections import Counter
        by_lang = Counter(l for _, _, l in queries)
        by_fan  = Counter(f for _, f, _ in queries)
        print(f"\n    PHASE B by language:")
        for l, n in by_lang.most_common():
            print(f"      {l:8s} {n}")
        print(f"    PHASE B by fandom:")
        for f, n in by_fan.most_common():
            print(f"      {f:20s} {n}")
        by_lang_a = Counter(l for _, _, l in asian_queries)
        print(f"\n    PHASE C by language:")
        for l, n in by_lang_a.most_common():
            print(f"      {l:8s} {n}")
        print(f"\n  Output → {self.cfg['output']['directory']}/")
        print()


# ── CLI ─────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Narrative Fan-Tourism Harvester")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-seed-crawl", action="store_true")
    parser.add_argument("--skip-search", action="store_true")
    parser.add_argument("--skip-asian", action="store_true")
    parser.add_argument("--tier", type=int, choices=[1, 2, 3, 4])
    parser.add_argument("--fandom")  # any fandom key listed in config.yaml / FANDOM_NAMES
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr), logging.FileHandler("narrative_harvester.log", encoding="utf-8")],
    )
    # Suppress chatty third-party loggers
    for noisy in ("trafilatura", "urllib3", "charset_normalizer", "feedparser"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    h = NarrativeHarvester(config_path=args.config)

    if args.dry_run:
        h.dry_run()
        return

    overall = {"seeds": 0, "queries": 0, "urls_discovered": 0,
               "fetched_ok": 0, "fetched_failed": 0, "accepted": 0, "rejected": 0}

    if not args.skip_seed_crawl:
        s1 = h.run_seed_crawl(tier=args.tier, fandom_filter=args.fandom, resume=args.resume)
        for k, v in s1.items():
            overall[k] = overall.get(k, 0) + v

    if not args.skip_search:
        s2 = h.run_search(fandom_filter=args.fandom, resume=args.resume)
        for k, v in s2.items():
            overall[k] = overall.get(k, 0) + v

    if not args.skip_asian:
        s3 = h.run_asian_discovery(fandom_filter=args.fandom)
        for k, v in s3.items():
            overall[k] = overall.get(k, 0) + v

    print(f"\n{'='*70}")
    print("  HARVEST COMPLETE")
    print(f"{'='*70}")
    for k, v in overall.items():
        print(f"  {k:25s} {v:>7,}")
    print(f"\n  Accepted    → {h.accepted_path}")
    print(f"  Rejected    → {h.rejected_path}")
    print()


if __name__ == "__main__":
    main()
