#!/usr/bin/env python3
"""
Re-evaluate the rejected pile from the Asian-direct harvest with the
*expanded* CJK first-person marker list now in ``filters.FIRST_PERSON``.

The original v2.3 filter was throwing out genuine Korean / Japanese
fan-tourism narratives because the FP marker list missed common inflected
forms (Korean ``나를/저도/내가/우리는`` etc., Japanese ``うち/自分``). With the
expanded list, the same 2% threshold now reflects actual narrative
density rather than a side-effect of pro-drop morphology.

Strategy
--------
The harvester's ``rejected.jsonl`` stores only a 300-char ``text_preview``.
So we:

1. Scan every ``low_first_person`` reject.
2. Compute the FP ratio in the *preview* using the expanded markers — this
   is a cheap heuristic for "is this likely worth re-fetching?"
3. Re-fetch the URLs that look promising (>= a small ratio in preview),
   and run them through the *full* v2.3 ``filters.evaluate`` (which now uses
   the expanded markers) using the actual extracted body.
4. Anything that finally accepts goes into ``posts_asian_refiltered.jsonl``.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml
from tqdm import tqdm

from extractor import extract_article
from filters import evaluate, FIRST_PERSON

logger = logging.getLogger("refilter_asian")


def fp_ratio_in_text(text: str, language: str) -> tuple[float, int, int]:
    markers = FIRST_PERSON.get(language, FIRST_PERSON["en"])
    text_low = text.lower()
    tokens = max(len(text.split()), 1)
    hits = 0
    for m in markers:
        if m.startswith("\\b"):
            hits += len(re.findall(m, text_low))
        else:
            hits += text_low.count(m.lower())
    return hits / tokens, hits, tokens


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument(
        "--rejects",
        default="output/rejected/posts_asian.jsonl",
        help="Rejected-records jsonl to re-evaluate",
    )
    parser.add_argument(
        "--out",
        default="output/accepted/posts_asian_refiltered.jsonl",
        help="Where to write newly accepted records",
    )
    parser.add_argument(
        "--preview-fp-threshold",
        type=float,
        default=0.010,
        help="Min FP ratio in the 300-char preview to bother re-fetching",
    )
    parser.add_argument("--limit", type=int, default=None,
                        help="Optional cap on re-fetched URLs (debugging)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr),
                  logging.FileHandler("refilter_asian.log", encoding="utf-8")],
    )
    for noisy in ("trafilatura", "urllib3", "charset_normalizer"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    cfg = yaml.safe_load(open(args.config))
    filt_cfg = cfg["filtering"]
    fetch_delay = cfg["extraction"].get("delay_between_fetches", 1.5)

    rejects_path = Path(args.rejects)
    if not rejects_path.exists():
        logger.error("Missing %s", rejects_path)
        sys.exit(1)

    # ── pass 1: cheap preview-based shortlist ───────────────────────────
    candidates: list[dict] = []
    skipped_no_low_fp = 0
    for line in rejects_path.read_text().splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        reason = r.get("reject_reason") or ""
        if not reason.startswith("low_first_person"):
            skipped_no_low_fp += 1
            continue
        text_preview = r.get("text_preview") or ""
        lang = r.get("language") or "en"
        if not text_preview or len(text_preview) < 60:
            continue
        ratio, hits, tokens = fp_ratio_in_text(text_preview, lang)
        if ratio >= args.preview_fp_threshold:
            r["_preview_fp_ratio"] = ratio
            candidates.append(r)

    # Sort highest-FP first so the most promising are tried before
    # any hard cap kicks in.
    candidates.sort(key=lambda r: r.get("_preview_fp_ratio", 0), reverse=True)
    if args.limit:
        candidates = candidates[: args.limit]

    logger.info("Promotion candidates (preview FP ≥ %.3f): %d / %d non-low-FP-rejects skipped",
                args.preview_fp_threshold, len(candidates), skipped_no_low_fp)

    # ── pass 2: re-fetch + full evaluate ────────────────────────────────
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    n_accepted = 0
    n_extract_failed = 0
    n_still_rejected = 0
    second_pass_reasons: dict[str, int] = {}

    with open(args.out, "w") as f_out:
        for r in tqdm(candidates, desc="Refilter", unit="url"):
            url = r["url"]
            try:
                article = extract_article(url, timeout=cfg["extraction"].get("timeout", 30))
            except Exception as exc:
                logger.debug("extract error %s: %s", url, exc)
                article = None
            if article is None:
                n_extract_failed += 1
                continue

            evaluated = evaluate(article, r.get("fandom_hint"), filt_cfg)
            evaluated["source"] = "asian_direct_refilter"
            evaluated["fandom_hint"] = r.get("fandom_hint")
            evaluated["preview_fp_ratio"] = r["_preview_fp_ratio"]
            evaluated["refiltered_at"] = datetime.now(timezone.utc).isoformat()
            evaluated["precision_tier"] = "expanded_fp"

            if evaluated["accepted"]:
                f_out.write(json.dumps(evaluated, ensure_ascii=False) + "\n")
                f_out.flush()
                n_accepted += 1
                logger.info("✓ %s [%s, %s, %dw, fp=%.4f]",
                            evaluated["domain"],
                            evaluated.get("detected_fandom") or r.get("fandom_hint") or "?",
                            evaluated["language"],
                            evaluated.get("word_count", 0),
                            evaluated.get("first_person_ratio", -1))
            else:
                n_still_rejected += 1
                rj = (evaluated.get("reject_reason") or "?").split(":")[0]
                second_pass_reasons[rj] = second_pass_reasons.get(rj, 0) + 1
            time.sleep(fetch_delay)

    print(f"\n{'='*70}\n  ASIAN REFILTER (expanded CJK FP)\n{'='*70}")
    print(f"  Preview FP ≥ {args.preview_fp_threshold}: {len(candidates)} candidates")
    print(f"  Newly accepted:   {n_accepted}")
    print(f"  Still rejected:   {n_still_rejected}")
    print(f"  Extract failed:   {n_extract_failed}")
    if second_pass_reasons:
        print("  Top second-pass reasons:")
        for k, v in sorted(second_pass_reasons.items(), key=lambda kv: -kv[1])[:8]:
            print(f"    {v:5d}  {k}")
    print(f"\n  Output → {args.out}\n")


if __name__ == "__main__":
    main()
