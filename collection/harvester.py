#!/usr/bin/env python3
"""
Blog Harvester — main orchestrator.

Discovers, fetches, filters, and stores long-form fan-tourism accounts
from publicly available web pages.

Usage
-----
    python -m collection.harvester                        # full run
    python -m collection.harvester --dry-run              # preview queries only
    python -m collection.harvester --resume               # pick up where you left off
    python -m collection.harvester --fandom harry_potter  # single fandom
    python -m collection.harvester -v                     # verbose logging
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

from .queries import generate_queries
from .search_backends import get_search_backend, SearchBackend
from .extractor import extract_article
from .filters import passes_quality_filter

logger = logging.getLogger("harvester")


class BlogHarvester:
    """End-to-end pipeline: query -> search -> fetch -> filter -> store."""

    def __init__(self, config_path: str = "config.yaml"):
        with open(config_path) as fh:
            self.cfg = yaml.safe_load(fh)

        self.out_dir = Path(self.cfg["output"]["directory"])
        self.out_dir.mkdir(parents=True, exist_ok=True)

        self.results_path = self.out_dir / "harvested_posts.jsonl"
        self.urls_seen_path = self.out_dir / "urls_seen.txt"
        self.search_log_path = self.out_dir / "search_log.jsonl"
        self.reject_log_path = self.out_dir / "rejected_urls.txt"

        self.urls_seen = self._load_seen_urls()
        self.backend: SearchBackend | None = None

    # -- Persistence helpers --------------------------------------------------

    def _load_seen_urls(self) -> set[str]:
        if self.urls_seen_path.exists():
            return set(self.urls_seen_path.read_text().strip().splitlines())
        return set()

    def _mark_url_seen(self, url: str) -> None:
        self.urls_seen.add(url)
        with open(self.urls_seen_path, "a") as fh:
            fh.write(url + "\n")

    def _save_result(self, record: dict) -> None:
        with open(self.results_path, "a") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _log_search(self, query: str, fandom: str, lang: str, n_urls: int) -> None:
        with open(self.search_log_path, "a") as fh:
            fh.write(json.dumps({
                "query": query,
                "fandom": fandom,
                "language": lang,
                "urls_found": n_urls,
                "ts": datetime.now(timezone.utc).isoformat(),
            }) + "\n")

    def _log_reject(self, url: str, reason: str) -> None:
        with open(self.reject_log_path, "a") as fh:
            fh.write(f"{url}\t{reason}\n")

    # -- Completed-query tracking for --resume --------------------------------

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

    # -- Main run loop --------------------------------------------------------

    def _ensure_backend(self) -> None:
        if self.backend is None:
            self.backend = get_search_backend(self.cfg["search"])

    def run(
        self,
        dry_run: bool = False,
        fandom_filter: str | None = None,
        resume: bool = False,
    ) -> None:
        queries = generate_queries(self.cfg)

        if fandom_filter:
            queries = [(q, f, l) for q, f, l in queries if f == fandom_filter]

        if resume:
            done = self._completed_queries()
            queries = [(q, f, l) for q, f, l in queries if q not in done]
            logger.info("Resuming — %d queries remaining", len(queries))

        if dry_run:
            self._print_dry_run(queries)
            return

        self._ensure_backend()

        search_delay = self.cfg["search"].get("delay_between_requests", 2.0)
        fetch_delay = self.cfg["extraction"].get("delay_between_fetches", 1.5)
        fetch_timeout = self.cfg["extraction"].get("timeout", 30)
        num_results = self.cfg["search"].get("results_per_query", 10)
        filter_cfg = self.cfg["filtering"]

        stats = {"queries": 0, "urls_found": 0, "fetched": 0, "accepted": 0}

        logger.info(
            "Starting harvest: %d queries, backend=%s",
            len(queries), self.cfg["search"]["backend"],
        )

        for query, fandom, lang in tqdm(queries, desc="Harvesting", unit="query"):
            try:
                urls = self.backend.search(query, num_results=num_results)
            except Exception as exc:
                logger.error("Search error for %r: %s", query, exc)
                time.sleep(search_delay)
                continue

            stats["queries"] += 1
            stats["urls_found"] += len(urls)
            self._log_search(query, fandom, lang, len(urls))

            for url in urls:
                if url in self.urls_seen:
                    continue
                self._mark_url_seen(url)

                article = self._process_url(url, fandom, query, lang,
                                            fetch_timeout, filter_cfg, stats)
                if article:
                    self._save_result(article)

                time.sleep(fetch_delay)

            time.sleep(search_delay)

        self._print_summary(stats)

    def _process_url(
        self,
        url: str,
        fandom: str,
        query: str,
        lang: str,
        timeout: int,
        filter_cfg: dict,
        stats: dict,
    ) -> dict | None:
        try:
            article = extract_article(url, timeout=timeout)
        except Exception as exc:
            logger.debug("Extraction error %s: %s", url, exc)
            self._log_reject(url, f"extract_error: {exc}")
            return None

        if article is None:
            self._log_reject(url, "extraction_returned_none")
            return None

        stats["fetched"] += 1

        if not passes_quality_filter(article, filter_cfg):
            self._log_reject(url, "failed_quality_filter")
            return None

        stats["accepted"] += 1
        article.update({
            "fandom": fandom,
            "search_query": query,
            "query_language": lang,
            "harvested_at": datetime.now(timezone.utc).isoformat(),
        })
        logger.info(
            "Accepted %s  [%s, %s, %d words]",
            article["domain"], fandom, article.get("language", "?"), article.get("word_count", 0),
        )
        return article

    # -- Output helpers -------------------------------------------------------

    @staticmethod
    def _print_dry_run(queries: list[tuple[str, str, str]]) -> None:
        print(f"\n{'='*60}")
        print(f"  DRY RUN — {len(queries)} queries would be executed")
        print(f"{'='*60}\n")
        current_fandom = None
        for query, fandom, lang in queries:
            if fandom != current_fandom:
                current_fandom = fandom
                print(f"\n-- {fandom} --")
            print(f"  [{lang}] {query}")
        print()

    def _print_summary(self, stats: dict) -> None:
        print(f"\n{'='*60}")
        print("  Harvest complete")
        print(f"{'='*60}")
        print(f"  Queries executed:   {stats['queries']}")
        print(f"  URLs discovered:    {stats['urls_found']}")
        print(f"  Pages fetched:      {stats['fetched']}")
        print(f"  Posts accepted:     {stats['accepted']}")
        print(f"  Output file:        {self.results_path}")
        print(f"  Rejection log:      {self.reject_log_path}")
        print()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Blog Harvester — collects long-form fan-tourism accounts",
    )
    parser.add_argument("--config", default="config.yaml", help="path to config YAML")
    parser.add_argument("--dry-run", action="store_true", help="show queries without running them")
    parser.add_argument("--resume", action="store_true", help="skip already-completed queries")
    parser.add_argument(
        "--fandom",
        choices=["harry_potter", "game_of_thrones", "sherlock", "breaking_bad"],
        help="harvest a single fandom only",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="debug-level logging")
    args = parser.parse_args()

    log_path = Path(args.config).parent / "output" / "harvester.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stderr),
            logging.FileHandler(str(log_path), encoding="utf-8"),
        ],
    )

    harvester = BlogHarvester(config_path=args.config)
    harvester.run(dry_run=args.dry_run, fandom_filter=args.fandom, resume=args.resume)


if __name__ == "__main__":
    main()
