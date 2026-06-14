"""Targeted multi-fandom blog harvester (Serper → extract → v2.3 filter).

Generalises `sherlock_harvest.py` to all four paper fandoms. The generic
harvester's 1,480 narrative-bridge queries are already exhausted (logged in
output/search_log.jsonl) and yielded few accepts, so this script issues a small
set of *new*, destination-led queries — explicit real-world filming locations
(matching filters.FAN_PLACES) plus first-person trip phrasing — to surface the
rare long-form pilgrimage essays the generic set missed.

Accepts append to output/accepted/posts_targeted.jsonl with provenance
`v2.3_targeted`. English-only by design (keeps the corpus translation-free);
the merge step handles dedup against every other source.

Usage:
    python3 targeted_harvest.py --verbose
    python3 targeted_harvest.py --fandom breaking_bad --results-per-query 20
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import yaml

import filters
from extractor import extract_article
from search_backends import get_search_backend, hl_gl_for

logger = logging.getLogger("targeted_harvest")


# (fandom_key, query) — destination-led, first-person-biased English queries.
QUERIES: list[tuple[str, str]] = [
    # ── Harry Potter ─────────────────────────────────────────────────
    ("harry_potter", "Warner Bros studio tour London Harry Potter my visit blog"),
    ("harry_potter", "Glenfinnan viaduct Hogwarts express my trip fan"),
    ("harry_potter", "Alnwick castle Harry Potter filming location I visited"),
    ("harry_potter", "Lacock abbey Harry Potter filming location visit blog"),
    ("harry_potter", "Oxford Christ Church Harry Potter filming my trip"),
    ("harry_potter", "Goathland Hogsmeade station Harry Potter my visit"),
    ("harry_potter", "Harry Potter filming locations Scotland my pilgrimage"),
    ("harry_potter", "Edinburgh Elephant House Harry Potter cafe my visit"),
    ("harry_potter", "Wizarding World Universal as a Harry Potter fan my trip"),
    # ── Breaking Bad ─────────────────────────────────────────────────
    ("breaking_bad", "Breaking Bad filming locations Albuquerque my trip blog"),
    ("breaking_bad", "Walter White's house Albuquerque I visited"),
    ("breaking_bad", "Los Pollos Hermanos Twisters Albuquerque my visit"),
    ("breaking_bad", "Breaking Bad RV tour Albuquerque my experience"),
    ("breaking_bad", "Breaking Bad locations Albuquerque fan pilgrimage blog"),
    ("breaking_bad", "Albuquerque Breaking Bad self drive tour my trip"),
    # ── Game of Thrones ──────────────────────────────────────────────
    ("game_of_thrones", "Game of Thrones filming locations Dubrovnik my trip blog"),
    ("game_of_thrones", "Dubrovnik King's Landing walking tour I visited"),
    ("game_of_thrones", "Game of Thrones Northern Ireland filming locations my trip"),
    ("game_of_thrones", "Dark Hedges Ballintoy Game of Thrones my visit"),
    ("game_of_thrones", "Game of Thrones Iceland filming locations trip blog"),
    ("game_of_thrones", "Game of Thrones Girona Seville filming locations my visit"),
    ("game_of_thrones", "Game of Thrones Croatia fan pilgrimage my trip"),
    # ── Sherlock (new angles beyond sherlock_harvest.py) ─────────────
    ("sherlock", "Sherlock Holmes museum Baker Street my visit blog"),
    ("sherlock", "Sherlock filming locations London travel diary fan"),
    ("sherlock", "Sherlock Speedy's cafe London breakfast my visit"),
]


def canonical(url: str) -> str:
    s = urlsplit(url)
    host = s.netloc.lower().removeprefix("www.").removeprefix("m.")
    return f"{s.scheme.lower()}://{host}{s.path.rstrip('/')}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--output", default="output/accepted/posts_targeted.jsonl")
    parser.add_argument("--rejected", default="output/rejected/posts_targeted.jsonl")
    parser.add_argument("--fandom", default=None, help="Restrict to one fandom key.")
    parser.add_argument("--results-per-query", type=int, default=15)
    parser.add_argument("--delay", type=float, default=1.5)
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr)],
    )
    for noisy in ("trafilatura", "urllib3", "charset_normalizer", "feedparser"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    cfg = yaml.safe_load(Path(args.config).read_text())
    backend = get_search_backend(cfg["search"])
    fcfg = cfg["filtering"]

    out_path = Path(args.output)
    rej_path = Path(args.rejected)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rej_path.parent.mkdir(parents=True, exist_ok=True)

    seen: set[str] = set()
    accepts: list[dict] = []
    if out_path.exists():
        for r in (json.loads(l) for l in out_path.read_text().splitlines() if l.strip()):
            seen.add(canonical(r["url"])); accepts.append(r)
    logger.info("Resuming with %d existing targeted accepts", len(accepts))

    queries = [(fk, q) for fk, q in QUERIES if (args.fandom is None or fk == args.fandom)]

    # 1) discover URLs (track which fandom each came from for the filter hint)
    url_fandom: dict[str, str] = {}
    for fk, q in queries:
        hl, gl = hl_gl_for("en")
        found = backend.search(q, num_results=args.results_per_query, hl=hl, gl=gl)
        logger.info("[%-16s] %-50s → %d urls", fk, q[:50], len(found))
        for u in found:
            c = canonical(u)
            if c in seen or c in url_fandom:
                continue
            url_fandom[u] = fk
        time.sleep(args.delay)
    logger.info("Unique new URLs to evaluate: %d", len(url_fandom))

    # 2) fetch + filter
    n_acc = n_rej = 0
    with open(out_path, "a", encoding="utf-8") as fa, open(rej_path, "a", encoding="utf-8") as fr:
        for i, (url, fk) in enumerate(url_fandom.items(), 1):
            try:
                art = extract_article(url, timeout=cfg["extraction"]["timeout"])
            except Exception as exc:
                logger.debug("extract error %s: %s", url, exc)
                art = None
            if not art:
                continue
            verdict = filters.evaluate(art, fk, fcfg)
            if verdict.get("accepted"):
                verdict["provenance"] = "v2.3_targeted"
                verdict["source"] = "targeted_blog_harvest"
                verdict["fandom_hint"] = fk
                fa.write(json.dumps(verdict, ensure_ascii=False) + "\n"); fa.flush()
                accepts.append(verdict); n_acc += 1
                logger.info("[%d/%d] ACCEPT %s [%s] %s %dw", i, len(url_fandom), url[:55],
                            verdict.get("detected_fandom"), verdict.get("language"),
                            verdict.get("word_count") or 0)
            else:
                fr.write(json.dumps({"url": url, "fandom_hint": fk,
                                     "reject_reason": verdict.get("reject_reason"),
                                     "stage_verdicts": verdict.get("stage_verdicts")},
                                    ensure_ascii=False) + "\n")
                n_rej += 1
            time.sleep(args.delay)

    logger.info("Targeted harvest done: +%d accepts, %d rejects (total accepts now %d)",
                n_acc, n_rej, len(accepts))


if __name__ == "__main__":
    main()
