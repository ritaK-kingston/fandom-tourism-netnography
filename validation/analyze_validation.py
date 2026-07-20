"""Diagnostic analysis of the completed human validation sample.

Beyond headline kappa/accuracy, reports:
  * human A vs B confusion (which sub-theme pairs are confused),
  * label frequency per source (BERT primary vs human A vs human B vs consensus),
  * BERT-vs-consensus where they disagree (what BERT picked vs humans),
  * robustness cuts: BERT matches EITHER coder; BERT accuracy on high-confidence
    (score >= 0.45) passages; collapsed-to-theme (3-way) agreement & accuracy.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

from build_validation_sample import CODE_TO_KEY
from score_validation import cohen_kappa

VDIR = Path("output/validation")
SHORT = {
    "bridging_fiction_reality/sensory_immersion": "1a sensory",
    "bridging_fiction_reality/authenticity_production": "1b authenticity",
    "bridging_fiction_reality/narrative_verification": "1c verification",
    "collective_belonging/sustained_community": "2a sustained",
    "collective_belonging/communitas_companionship": "2b communitas",
    "nostalgia_reconnection/identity_reconnection": "3a identity",
    "nostalgia_reconnection/escapism_coping": "3b escapism",
    "none": "none/other",
}


def load_coder(path):
    wb = load_workbook(path, data_only=True)
    ws = wb["Coding"]
    out = {}
    for r in range(2, ws.max_row + 1):
        vid = ws.cell(r, 1).value
        if not vid:
            continue
        out[str(vid)] = CODE_TO_KEY.get((ws.cell(r, 4).value or "").strip(), "none")
    return out


def theme_of(key):
    return key.split("/")[0] if key != "none" else "none"


def main():
    a = load_coder(VDIR / "validation_coder_A-reviewed.xlsx")
    b = load_coder(VDIR / "validation_coder_B-reviewed.xlsx")
    key = {}
    with open(VDIR / "validation_key.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key[row["vid"]] = row
    vids = [v for v in key if v in a and v in b]
    bert = {v: key[v]["bert_key"] for v in vids}
    score = {v: float(key[v]["score"]) for v in vids}

    # Label frequency per source.
    print("=== Label frequency (sub-theme level) ===")
    print(f"{'sub-theme':18s} BERT  A   B   consensus")
    for k in list(SHORT)[:-1]:
        ca = sum(1 for v in vids if a[v] == k)
        cb = sum(1 for v in vids if b[v] == k)
        cbert = sum(1 for v in vids if bert[v] == k)
        ccon = sum(1 for v in vids if a[v] == b[v] == k)
        print(f"{SHORT[k]:18s} {cbert:4d} {ca:3d} {cb:3d} {ccon:6d}")
    none_a = sum(1 for v in vids if a[v] == "none")
    none_b = sum(1 for v in vids if b[v] == "none")
    print(f"{'none/other':18s} {0:4d} {none_a:3d} {none_b:3d}")

    # Human A vs B confusion (top disagreements).
    print("\n=== Human A vs B disagreements (A -> B), top pairs ===")
    conf = Counter()
    for v in vids:
        if a[v] != b[v]:
            conf[(a[v], b[v])] += 1
    for (x, y), n in conf.most_common(12):
        print(f"  {SHORT[x]:18s} -> {SHORT[y]:18s} {n}")

    # BERT vs consensus mismatches.
    agreed = [v for v in vids if a[v] == b[v]]
    print(f"\n=== BERT mismatches on {len(agreed)} consensus passages (BERT -> human consensus) ===")
    mism = Counter()
    for v in agreed:
        if bert[v] != a[v]:
            mism[(bert[v], a[v])] += 1
    for (x, y), n in mism.most_common(12):
        print(f"  BERT {SHORT[x]:18s} -> humans {SHORT[y]:18s} {n}")

    # Robustness cuts.
    print("\n=== Robustness cuts ===")
    either = sum(1 for v in vids if bert[v] in (a[v], b[v]))
    print(f"BERT matches EITHER coder: {either}/{len(vids)} = {either/len(vids)*100:.1f}%")

    hi = [v for v in vids if score[v] >= 0.45]
    hi_agree = [v for v in hi if a[v] == b[v]]
    hi_hit = sum(1 for v in hi_agree if bert[v] == a[v])
    print(f"High-confidence BERT (score>=0.45): {len(hi)} passages; "
          f"of {len(hi_agree)} consensus, BERT correct {hi_hit}"
          + (f" = {hi_hit/len(hi_agree)*100:.0f}%" if hi_agree else ""))

    # Theme-level (collapse 7 -> 3).
    ta = {v: theme_of(a[v]) for v in vids}
    tb = {v: theme_of(b[v]) for v in vids}
    tbert = {v: theme_of(bert[v]) for v in vids}
    t_exact = sum(1 for v in vids if ta[v] == tb[v])
    t_kappa = cohen_kappa([ta[v] for v in vids], [tb[v] for v in vids])
    t_agreed = [v for v in vids if ta[v] == tb[v]]
    t_hit = sum(1 for v in t_agreed if tbert[v] == ta[v])
    print(f"\nTHEME-level (3 categories):")
    print(f"  human-human agreement {t_exact}/{len(vids)} = {t_exact/len(vids)*100:.1f}%, kappa = {t_kappa:.3f}")
    print(f"  BERT vs consensus {t_hit}/{len(t_agreed)} = {t_hit/len(t_agreed)*100:.1f}%")


if __name__ == "__main__":
    main()
