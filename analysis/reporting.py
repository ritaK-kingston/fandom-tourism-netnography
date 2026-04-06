#!/usr/bin/env python3
"""
Reporting — quantitative summaries from NLP-coded passages.

Reads ``coded_passages.jsonl`` and ``post_summaries.jsonl`` produced by the
NLP pipeline and generates cross-fandom/language tables and CSV exports.

Usage
-----
    python -m analysis.reporting                              # full analysis
    python -m analysis.reporting --coded output/coded_passages.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from collections import Counter, defaultdict
from pathlib import Path

from .themes import THEMES, EMOTION_LABELS

logger = logging.getLogger("analysis")


def load_jsonl(path: str | Path) -> list[dict]:
    records = []
    with open(path) as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


# -- Theme prevalence ---------------------------------------------------------

def theme_prevalence(coded: list[dict]) -> dict:
    """Count passages per theme and sub-theme, overall and by fandom."""
    overall_theme = Counter()
    overall_sub = Counter()
    by_fandom_theme = defaultdict(Counter)
    by_fandom_sub = defaultdict(Counter)
    total = len(coded)
    coded_count = 0

    for rec in coded:
        fandom = rec["fandom"]
        themes = rec.get("themes", [])
        if themes:
            coded_count += 1
        for t in themes:
            tk = t["theme"]
            sk = t["subtheme"]
            overall_theme[tk] += 1
            overall_sub[f"{tk}/{sk}"] += 1
            by_fandom_theme[fandom][tk] += 1
            by_fandom_sub[fandom][f"{tk}/{sk}"] += 1

    return {
        "total_passages": total,
        "coded_passages": coded_count,
        "overall_theme": dict(overall_theme.most_common()),
        "overall_subtheme": dict(overall_sub.most_common()),
        "by_fandom_theme": {k: dict(v.most_common()) for k, v in by_fandom_theme.items()},
        "by_fandom_subtheme": {k: dict(v.most_common()) for k, v in by_fandom_sub.items()},
    }


# -- Emotion distribution ----------------------------------------------------

def emotion_distribution(coded: list[dict]) -> dict:
    overall = Counter()
    by_fandom = defaultdict(Counter)

    for rec in coded:
        fandom = rec["fandom"]
        for e in rec.get("emotions", []):
            overall[e["emotion"]] += 1
            by_fandom[fandom][e["emotion"]] += 1

    return {
        "overall": dict(overall.most_common()),
        "by_fandom": {k: dict(v.most_common()) for k, v in by_fandom.items()},
    }


# -- Language breakdown -------------------------------------------------------

def language_breakdown(coded: list[dict]) -> dict:
    by_lang_theme = defaultdict(Counter)
    by_lang_emotion = defaultdict(Counter)
    lang_counts = Counter()

    for rec in coded:
        lang = rec.get("language", "?")
        lang_counts[lang] += 1
        for t in rec.get("themes", []):
            by_lang_theme[lang][t["theme"]] += 1
        for e in rec.get("emotions", []):
            by_lang_emotion[lang][e["emotion"]] += 1

    return {
        "passage_counts": dict(lang_counts.most_common()),
        "themes_by_language": {k: dict(v.most_common()) for k, v in by_lang_theme.items()},
        "emotions_by_language": {k: dict(v.most_common()) for k, v in by_lang_emotion.items()},
    }


# -- CSV export ---------------------------------------------------------------

def export_coded_csv(coded: list[dict], out_path: Path) -> None:
    """Export coded passages to a flat CSV for use in spreadsheets / SPSS."""
    all_themes = sorted({
        f'{t["theme"]}/{t["subtheme"]}'
        for rec in coded for t in rec.get("themes", [])
    })
    all_emotions = sorted({
        e["emotion"]
        for rec in coded for e in rec.get("emotions", [])
    })

    fieldnames = [
        "post_url", "fandom", "language", "passage_index",
        "word_count", "passage_text",
    ] + [f"theme_{t}" for t in all_themes] + [f"emo_{e}" for e in all_emotions]

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for rec in coded:
            row: dict = {
                "post_url": rec["post_url"],
                "fandom": rec["fandom"],
                "language": rec.get("language", "?"),
                "passage_index": rec["passage_index"],
                "word_count": rec["word_count"],
                "passage_text": rec.get("passage_text", "")[:500],
            }
            theme_scores = {
                f'{t["theme"]}/{t["subtheme"]}': t["score"]
                for t in rec.get("themes", [])
            }
            for t in all_themes:
                row[f"theme_{t}"] = theme_scores.get(t, 0)

            emo_scores = {e["emotion"]: e["score"] for e in rec.get("emotions", [])}
            for e in all_emotions:
                row[f"emo_{e}"] = emo_scores.get(e, 0)

            writer.writerow(row)

    logger.info("Exported %d rows to %s", len(coded), out_path)


def export_summary_csv(summaries: list[dict], out_path: Path) -> None:
    """Export post-level summaries to CSV."""
    fieldnames = [
        "url", "domain", "fandom", "language", "title",
        "total_passages", "total_word_count",
        "dominant_theme", "dominant_emotion",
        "theme_counts", "dominant_emotions",
    ]

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for s in summaries:
            tc = s.get("theme_counts", {})
            dominant_theme = max(tc, key=tc.get) if tc else ""
            de = s.get("dominant_emotions", {})
            dominant_emo = max(de, key=de.get) if de else ""

            writer.writerow({
                "url": s["url"],
                "domain": s["domain"],
                "fandom": s["fandom"],
                "language": s.get("language", "?"),
                "title": s.get("title", ""),
                "total_passages": s["total_passages"],
                "total_word_count": s.get("total_word_count", 0),
                "dominant_theme": dominant_theme,
                "dominant_emotion": dominant_emo,
                "theme_counts": json.dumps(tc),
                "dominant_emotions": json.dumps(de),
            })

    logger.info("Exported %d rows to %s", len(summaries), out_path)


# -- Pretty print -------------------------------------------------------------

def print_report(theme_prev: dict, emo_dist: dict, lang_bk: dict) -> None:
    print(f"\n{'='*70}")
    print("  THEMATIC ANALYSIS REPORT")
    print(f"{'='*70}\n")

    print(f"Total passages analysed:  {theme_prev['total_passages']}")
    print(f"Passages with theme(s):   {theme_prev['coded_passages']}"
          f"  ({theme_prev['coded_passages']*100//max(theme_prev['total_passages'],1)}%)\n")

    print("-- Theme prevalence (overall) --")
    for tk, count in theme_prev["overall_theme"].items():
        label = THEMES[tk]["label"]
        print(f"  {label:45s} {count:5d} passages")
    print()

    print("-- Sub-theme prevalence (overall) --")
    for sk, count in theme_prev["overall_subtheme"].items():
        theme_k, sub_k = sk.split("/")
        label = THEMES[theme_k]["subthemes"][sub_k]["label"]
        print(f"  {label:50s} {count:5d}")
    print()

    print("-- Theme prevalence by fandom --")
    for fandom, counts in theme_prev["by_fandom_theme"].items():
        print(f"\n  {fandom}:")
        for tk, count in counts.items():
            label = THEMES[tk]["label"]
            print(f"    {label:43s} {count:5d}")
    print()

    print("-- Emotion distribution (overall, top 10) --")
    for emo, count in list(emo_dist["overall"].items())[:10]:
        print(f"  {emo:25s} {count:5d}")
    print()

    print("-- Passages by language --")
    for lang, count in lang_bk["passage_counts"].items():
        print(f"  {lang:10s} {count:5d}")
    print()


# -- Main ---------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Reporting — summaries from NLP-coded data")
    parser.add_argument("--coded", default="output/coded_passages.jsonl")
    parser.add_argument("--summaries", default="output/post_summaries.jsonl")
    parser.add_argument("--output", default="output")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    out = Path(args.output)
    coded = load_jsonl(args.coded)
    summaries = load_jsonl(args.summaries) if Path(args.summaries).exists() else []

    theme_prev = theme_prevalence(coded)
    emo_dist = emotion_distribution(coded)
    lang_bk = language_breakdown(coded)

    print_report(theme_prev, emo_dist, lang_bk)

    export_coded_csv(coded, out / "coded_passages.csv")
    if summaries:
        export_summary_csv(summaries, out / "post_summaries.csv")

    with open(out / "analysis_report.json", "w") as f:
        json.dump({
            "theme_prevalence": theme_prev,
            "emotion_distribution": emo_dist,
            "language_breakdown": lang_bk,
        }, f, indent=2, ensure_ascii=False)

    print(f"  CSV exports:     {out / 'coded_passages.csv'}")
    print(f"  Summary CSV:     {out / 'post_summaries.csv'}")
    print(f"  Full report:     {out / 'analysis_report.json'}")
    print()


if __name__ == "__main__":
    main()
