"""Score inter-coder reliability: Coder 1 vs Coder 2 on the reliability sample.

Reads the completed second-coder workbook + the retained key (which holds
Coder 1's label). Reports sub-theme and theme-level Cohen's kappa and exact
agreement, and (for context) how often BERT matched each coder.

Usage:
    python3 score_second_coder.py --coder2 ../second_coder_reliability_DONE.xlsx
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from build_validation_sample import CODE_TO_KEY  # full-label -> key
from build_second_coder import CODE_TO_KEY as SHORT_TO_KEY  # short code -> key


def cohen_kappa(a, b):
    cats = sorted(set(a) | set(b))
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum((ca[c] / n) * (cb[c] / n) for c in cats)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def load_coder2(path):
    """Accept either the full dropdown label or a short code in column D."""
    wb = load_workbook(path, data_only=True)
    ws = wb["Coding"]
    out = {}
    for r in range(2, ws.max_row + 1):
        rid = ws.cell(r, 1).value
        if not rid:
            continue
        raw = (str(ws.cell(r, 4).value).strip() if ws.cell(r, 4).value else "")
        key = CODE_TO_KEY.get(raw) or SHORT_TO_KEY.get(raw)
        if key is None:
            key = "none" if raw.lower().startswith("none") or raw == "" else raw
        out[str(rid)] = key
    return out


def theme(k):
    return k.split("/")[0] if "/" in k else k


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coder2", required=True)
    ap.add_argument("--key", default="output/validation/second_coder_key.csv")
    args = ap.parse_args()

    c2 = load_coder2(Path(args.coder2))
    key = {row["rid"]: row for row in csv.DictReader(open(args.key))}
    rids = [r for r in key if r in c2]
    c1 = {r: key[r]["coder1_key"] for r in rids}
    bert = {r: key[r]["bert_key"] for r in rids}

    blanks = [r for r in c2 if not c2[r]]
    if blanks:
        print(f"WARNING: {len(blanks)} blank/unrecognised labels in coder 2")

    a = [c1[r] for r in rids]
    b = [c2[r] for r in rids]
    exact = sum(1 for x, y in zip(a, b) if x == y)
    print(f"Passages: {len(rids)}")
    print("\n--- SUB-THEME level (7 categories) ---")
    print(f"Coder1 vs Coder2 agreement: {exact}/{len(rids)} = {exact/len(rids)*100:.1f}%")
    print(f"Coder1 vs Coder2 Cohen's kappa: {cohen_kappa(a, b):.3f}")

    ta = [theme(x) for x in a]
    tb = [theme(x) for x in b]
    texact = sum(1 for x, y in zip(ta, tb) if x == y)
    print("\n--- THEME level (3 categories) ---")
    print(f"Coder1 vs Coder2 agreement: {texact}/{len(rids)} = {texact/len(rids)*100:.1f}%")
    print(f"Coder1 vs Coder2 Cohen's kappa: {cohen_kappa(ta, tb):.3f}")

    b1 = sum(1 for r in rids if bert[r] == c1[r])
    b2 = sum(1 for r in rids if bert[r] == c2[r])
    print("\n--- BERT vs each coder (context) ---")
    print(f"BERT vs Coder1: {b1}/{len(rids)} = {b1/len(rids)*100:.0f}%")
    print(f"BERT vs Coder2: {b2}/{len(rids)} = {b2/len(rids)*100:.0f}%")

    none2 = sum(1 for r in rids if c2[r] == "none")
    print(f"\nCoder 2 used None/Other on {none2}/{len(rids)} passages.")


if __name__ == "__main__":
    main()
