#!/usr/bin/env python3
"""
Build a Word document containing the top-scoring quotes per sub-theme.

Reads the ``quotes_shortlist_top15_per_subtheme.csv`` (or a similar CSV)
and produces a formatted .docx ready for inclusion in the paper appendix.

Usage
-----
    python -m paper_tools.build_quotes_docx \\
        --csv  curated_quotes/quotes_shortlist_top15.csv \\
        --out  output/quote_shortlist.docx
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

from docx import Document

SUBTHEME_LABELS = {
    "theme_bridging_fiction_reality/sensory_immersion": "Bridging Fiction-Reality / Sensory Immersion",
    "theme_bridging_fiction_reality/behind_the_scenes": "Bridging Fiction-Reality / Behind the Scenes",
    "theme_bridging_fiction_reality/reality_verification": "Bridging Fiction-Reality / Reality Verification",
    "theme_bridging_fiction_reality/narrative_completion": "Bridging Fiction-Reality / Narrative Completion",
    "theme_collective_belonging/ongoing_community": "Collective Belonging / Ongoing Community",
    "theme_collective_belonging/instant_community": "Collective Belonging / Instant Community",
    "theme_collective_belonging/shared_grief": "Collective Belonging / Shared Grief",
    "theme_nostalgia_reconnection/childhood_identity": "Nostalgia-Reconnection / Childhood Identity",
    "theme_nostalgia_reconnection/escapism_coping": "Nostalgia-Reconnection / Escapism-Coping",
    "theme_nostalgia_reconnection/intergenerational": "Nostalgia-Reconnection / Intergenerational",
}

SUBTHEME_ORDER = list(SUBTHEME_LABELS.keys())


def build(csv_path: str, out_path: str) -> None:
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    by_sub: dict[str, list] = defaultdict(list)
    for r in rows:
        by_sub[r["subtheme"]].append(r)

    doc = Document()
    doc.add_heading("Quote Shortlist — Top 15 per Subtheme", level=1)
    doc.add_paragraph(
        f"Source: coded_passages.csv | "
        f"Filters: word_count >= 80, subtheme score >= 0.30, "
        f"URL de-duplicated within each subtheme. | "
        f"Total quotes: {len(rows)}"
    )

    for sub_key in SUBTHEME_ORDER:
        group = by_sub.get(sub_key, [])
        if not group:
            continue
        label = SUBTHEME_LABELS.get(sub_key, sub_key)
        doc.add_heading(f"{label} (n={len(group)})", level=2)
        for i, r in enumerate(group, 1):
            doc.add_paragraph(f"{i}. {r['excerpt']}")
            meta = doc.add_paragraph()
            meta_text = (
                f"[score {r['score']} | fandom {r['fandom']} | "
                f"lang {r['language']} | words {r['word_count']} | "
                f"passage {r['passage_index']}]"
            )
            run = meta.add_run(meta_text)
            run.italic = True
            url_para = doc.add_paragraph()
            url_para.add_run(f"URL: {r['post_url']}").italic = True

    doc.save(out_path)
    print(f"Created: {out_path}  ({len(rows)} quotes)")


def main():
    parser = argparse.ArgumentParser(description="Build quote shortlist .docx")
    parser.add_argument("--csv", default="curated_quotes/quotes_shortlist_top15.csv",
                        help="path to quote shortlist CSV")
    parser.add_argument("--out", default="output/quote_shortlist.docx",
                        help="output .docx path")
    args = parser.parse_args()
    build(args.csv, args.out)


if __name__ == "__main__":
    main()
