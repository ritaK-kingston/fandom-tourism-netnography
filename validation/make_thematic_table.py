"""Compute the real thematic-distribution table (paper Table 7) on the merged
coded corpus, under the 7-sub-theme frame. Emits primary-assignment counts and
multi-label counts (passages exceeding 0.30 on each sub-theme), plus refreshed
theme_prevalence.csv / subtheme_prevalence.csv.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from themes import THEMES, THEME_KEYS, SUBTHEME_KEYS

CODED = Path("output/coded_passages_merged.jsonl")
REPORTS = Path("output/reports")
THRESH = 0.30
FANDS = ["harry_potter", "game_of_thrones", "sherlock", "breaking_bad"]
FLAB = {"harry_potter": "HP", "game_of_thrones": "GoT", "sherlock": "Sher", "breaking_bad": "BB"}


def slabel(tkey, skey):
    return THEMES[tkey]["subthemes"][skey]["label"]


def main():
    rows = [json.loads(l) for l in CODED.read_text().splitlines() if l.strip()]

    primary = defaultdict(lambda: defaultdict(int))   # (t,s) -> fandom -> n
    multi = defaultdict(lambda: defaultdict(int))
    posts = set()
    for r in rows:
        fz = r.get("fandom_hint")
        posts.add(r["url"])
        if r.get("theme"):
            primary[(r["theme"], r["subtheme"])][fz] += 1
        sims = r.get("all_sims", {})
        for (t, s) in SUBTHEME_KEYS:
            if sims.get(f"{t}/{s}", 0) >= THRESH:
                multi[(t, s)][fz] += 1

    def render(counts, title):
        print(f"\n=== {title} ===")
        hdr = ["Theme / sub-theme"] + [FLAB[f] for f in FANDS] + ["Total"]
        print(" | ".join(hdr))
        grand = defaultdict(int)
        for tkey in THEME_KEYS:
            tname = THEMES[tkey]["label"]
            trow = defaultdict(int)
            sub_lines = []
            for (t, s) in SUBTHEME_KEYS:
                if t != tkey:
                    continue
                row = [counts[(t, s)][f] for f in FANDS]
                tot = sum(row)
                for f in FANDS:
                    trow[f] += counts[(t, s)][f]
                sub_lines.append("  " + slabel(t, s) + " | " +
                                 " | ".join(str(x) for x in row) + f" | {tot}")
            tline_vals = [trow[f] for f in FANDS]
            print(f"Theme: {tname} | " + " | ".join(str(x) for x in tline_vals) +
                  f" | {sum(tline_vals)}")
            for sl in sub_lines:
                print(sl)
            for f in FANDS:
                grand[f] += trow[f]
        print("GRAND TOTAL | " + " | ".join(str(grand[f]) for f in FANDS) +
              f" | {sum(grand.values())}")

    print(f"Posts: {len(posts)} | passages: {len(rows)} | "
          f"coded(primary >= {THRESH}): {sum(sum(v.values()) for v in primary.values())}")
    render(primary, "TABLE 7 — primary assignment (unique passages)")
    render(multi, "TABLE 7 — multi-label (passages >= 0.30 on the sub-theme; row totals exceed unique)")

    # Refresh report CSVs.
    REPORTS.mkdir(parents=True, exist_ok=True)
    with open(REPORTS / "subtheme_prevalence.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["theme", "subtheme", "label"] + FANDS + ["total_primary", "total_multilabel"])
        for (t, s) in SUBTHEME_KEYS:
            prow = [primary[(t, s)][fz] for fz in FANDS]
            mrow = [multi[(t, s)][fz] for fz in FANDS]
            w.writerow([t, s, slabel(t, s)] + prow + [sum(prow), sum(mrow)])
    with open(REPORTS / "theme_prevalence.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["theme", "label"] + FANDS + ["total_primary"])
        for tkey in THEME_KEYS:
            prow = [sum(primary[(t, s)][fz] for (t, s) in SUBTHEME_KEYS if t == tkey)
                    for fz in FANDS]
            w.writerow([tkey, THEMES[tkey]["label"]] + prow + [sum(prow)])
    print(f"\nWrote {REPORTS}/subtheme_prevalence.csv and theme_prevalence.csv")


if __name__ == "__main__":
    main()
