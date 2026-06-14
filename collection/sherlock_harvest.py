"""Targeted Sherlock blog harvester (Serper → extract → v2.3 filter).

The generic harvester's query generator doesn't target the specific Sherlock
locations the reviewer named, so this script issues explicit location queries
in English (plus a little ja/ko), fetches each result, and runs the same
filters.evaluate gauntlet. Accepts append to output/accepted/posts_sherlock.jsonl.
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

logger = logging.getLogger("sherlock_harvest")


# Explicit location-led queries — the reviewer's named sites plus general
# Sherlock-pilgrimage phrasing biased toward first-person narrative.
QUERIES: list[tuple[str, str]] = [
    # (query, language)
    ("Sherlock BBC filming locations London my visit", "en"),
    ("visiting 221B Baker Street Sherlock filming location", "en"),
    ("Speedy's cafe North Gower Street Sherlock pilgrimage", "en"),
    ("North Gower Street Sherlock filming location visit blog", "en"),
    ("Sherlock filming locations Cardiff trip", "en"),
    ("Reichenbach Falls Sherlock Meiringen Switzerland visit", "en"),
    ("Sherlock Holmes London walking tour filming locations blog", "en"),
    ("St Bartholomew's hospital Sherlock the fall visit", "en"),
    ("Sherlock locations London I visited fan", "en"),
    ("following Sherlock around London filming spots", "en"),
    ("Sherlock set jetting London Cardiff my trip", "en"),
    ("Leinster Gardens Sherlock filming location", "en"),
    ("Sherlock 촬영지 런던 다녀왔어요", "ko"),
    ("シャーロック ロケ地 ロンドン 聖地巡礼", "ja"),
]


def canonical(url: str) -> str:
    s = urlsplit(url)
    host = s.netloc.lower().removeprefix("www.").removeprefix("m.")
    return f"{s.scheme.lower()}://{host}{s.path.rstrip('/')}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--output", default="output/accepted/posts_sherlock.jsonl")
    parser.add_argument("--rejected", default="output/rejected/posts_sherlock.jsonl")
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
    logger.info("Resuming with %d existing Sherlock accepts", len(accepts))

    # 1) discover URLs
    urls: list[str] = []
    for q, lang in QUERIES:
        hl, gl = hl_gl_for(lang)
        found = backend.search(q, num_results=args.results_per_query, hl=hl, gl=gl)
        logger.info("query %-55s → %d urls", q[:55], len(found))
        urls.extend(found)
        time.sleep(args.delay)
    # dedupe
    uniq: list[str] = []
    seen_url: set[str] = set()
    for u in urls:
        c = canonical(u)
        if c in seen_url or c in seen:
            continue
        seen_url.add(c); uniq.append(u)
    logger.info("Unique new URLs to evaluate: %d", len(uniq))

    # 2) fetch + filter
    n_acc = n_rej = 0
    with open(out_path, "a", encoding="utf-8") as fa, open(rej_path, "a", encoding="utf-8") as fr:
        for i, url in enumerate(uniq, 1):
            try:
                art = extract_article(url, timeout=cfg["extraction"]["timeout"])
            except Exception as exc:
                logger.debug("extract error %s: %s", url, exc)
                art = None
            if not art:
                continue
            verdict = filters.evaluate(art, "sherlock", fcfg)
            if verdict.get("accepted"):
                verdict["provenance"] = "v2.3_sherlock_targeted"
                verdict["source"] = "sherlock_blog_reharvest"
                fa.write(json.dumps(verdict, ensure_ascii=False) + "\n"); fa.flush()
                accepts.append(verdict); n_acc += 1
                logger.info("[%d/%d] ACCEPT %s [%s] %dw", i, len(uniq), url[:60],
                            verdict.get("language"), verdict.get("word_count") or 0)
            else:
                fr.write(json.dumps({"url": url, "reject_reason": verdict.get("reject_reason"),
                                     "stage_verdicts": verdict.get("stage_verdicts")},
                                    ensure_ascii=False) + "\n")
                n_rej += 1
            time.sleep(args.delay)

    logger.info("Sherlock harvest done: +%d accepts, %d rejects (total accepts now %d)",
                n_acc, n_rej, len(accepts))


if __name__ == "__main__":
    main()
