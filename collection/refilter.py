#!/usr/bin/env python3
"""
Re-evaluate an existing accepted corpus against the (tightened) filter.

Reads:   output/accepted/posts_translated.jsonl
Writes:  output/accepted/posts_refiltered.jsonl     (those that still pass)
         output/rejected/posts_refiltered.jsonl     (those that now fail, with verdicts)

Use after the spot-check audit revealed false positives we want to cull.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import yaml

from filters import evaluate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--input",  default="output/accepted/posts_translated.jsonl")
    parser.add_argument("--accepted-out", default="output/accepted/posts_refiltered.jsonl")
    parser.add_argument("--rejected-out", default="output/rejected/posts_refiltered.jsonl")
    args = parser.parse_args()

    with open(args.config) as fh:
        cfg = yaml.safe_load(fh)
    filt_cfg = cfg["filtering"]

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"ERROR: {in_path} not found", file=sys.stderr)
        sys.exit(1)

    posts = [json.loads(line) for line in in_path.read_text().splitlines() if line.strip()]
    print(f"Loaded {len(posts)} previously-accepted posts")

    accepted_records = []
    rejected_records = []
    reason_counts: Counter = Counter()

    for p in posts:
        # We always evaluate against the ORIGINAL text in its native language.
        # `evaluate` will re-derive language and word_count from `text`.
        article = {
            "url":     p["url"],
            "domain":  p.get("domain"),
            "title":   p.get("title"),
            "author":  p.get("author"),
            "date":    p.get("date"),
            "text":    p.get("text", ""),
            "text_en": p.get("text_en"),
        }
        result = evaluate(article, p.get("detected_fandom") or p.get("fandom_hint"), filt_cfg)

        # Preserve fields useful downstream
        result["text_en"]     = p.get("text_en")
        result["translated"]  = p.get("translated", False)
        result["source"]      = p.get("source")
        result["fandom_hint"] = p.get("fandom_hint")

        if result["accepted"]:
            accepted_records.append(result)
        else:
            rejected_records.append(result)
            short = result.get("reject_reason", "unknown")
            if ":" in short:
                short = short.split(":")[0]
            reason_counts[short] += 1

    Path(args.accepted_out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.rejected_out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.accepted_out, "w") as f:
        for r in accepted_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(args.rejected_out, "w") as f:
        for r in rejected_records:
            slim = {k: v for k, v in r.items() if k not in ("text", "text_en")}
            slim["text_preview"] = (r.get("text") or "")[:300]
            f.write(json.dumps(slim, ensure_ascii=False) + "\n")

    # Report
    print()
    print("="*70)
    print("  REFILTER RESULTS")
    print("="*70)
    print(f"  Accepted (tighter filter):  {len(accepted_records):>4} / {len(posts)}")
    print(f"  Rejected by tighter filter: {len(rejected_records):>4} / {len(posts)}")
    print()
    print("  Rejection reasons:")
    for reason, n in reason_counts.most_common():
        print(f"    {reason:35s} {n}")
    print()
    print("  Surviving posts:")
    by_fan = Counter(r.get("detected_fandom") or "?" for r in accepted_records)
    by_lang = Counter(r.get("language") or "?" for r in accepted_records)
    for f, n in by_fan.most_common():
        print(f"    {f:20s} {n}")
    print()
    for l, n in by_lang.most_common():
        print(f"    {l:8s} {n}")
    print()
    for r in accepted_records:
        print(f"    [{r.get('language')}] [{r.get('detected_fandom'):<16}] {r.get('word_count'):>6,}w  {r.get('domain')}")


if __name__ == "__main__":
    main()
