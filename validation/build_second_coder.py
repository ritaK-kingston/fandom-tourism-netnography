"""Build a blinded second-coder workbook for inter-coder reliability.

Draws a stratified sample from the 274 passages already coded by Coder 1
(Human_coding_coderA.xlsx), strips all existing labels, and writes a workbook
for an independent second coder. When it comes back, score_second_coder.py
computes Cohen's kappa (Coder 1 vs Coder 2) at sub-theme and theme level.

Stratified by Coder 1's sub-theme label (so every category is represented),
capped per category. Blinded: neither Coder 1's nor BERT's label is shown.
"""

from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment
from openpyxl.worksheet.datavalidation import DataValidation

from build_validation_sample import (DROPDOWN_OPTIONS, CONF_OPTIONS,
                                     build_instructions, HEADER_FILL, HEADER_FONT, WRAP)

CODE_TO_KEY = {
    "1a": "bridging_fiction_reality/sensory_immersion",
    "1b": "bridging_fiction_reality/authenticity_production",
    "1c": "bridging_fiction_reality/narrative_verification",
    "2a": "collective_belonging/sustained_community",
    "2b": "collective_belonging/communitas_companionship",
    "3a": "nostalgia_reconnection/identity_reconnection",
    "3b": "nostalgia_reconnection/escapism_coping",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coded", default="../Human_coding_coderA.xlsx")
    ap.add_argument("--key", default="output/validation/human_coding_key.csv")
    ap.add_argument("--out", default="../second_coder_reliability.xlsx")
    ap.add_argument("--keyout", default="output/validation/second_coder_key.csv")
    ap.add_argument("--cap", type=int, default=12, help="Max passages per Coder-1 sub-theme.")
    ap.add_argument("--seed", type=int, default=20260718)
    args = ap.parse_args()

    keymeta = {row["hc_id"]: row for row in csv.DictReader(open(args.key))}
    wb1 = load_workbook(args.coded, data_only=True)
    ws1 = wb1["Coding"]
    rows = []
    for r in range(2, ws1.max_row + 1):
        hid = ws1.cell(r, 1).value
        if not hid:
            continue
        code = str(ws1.cell(r, 5).value).strip()
        rows.append({
            "hc_id": hid,
            "fandom": ws1.cell(r, 2).value,
            "source": ws1.cell(r, 3).value,
            "passage": ws1.cell(r, 4).value or "",
            "coder1_key": CODE_TO_KEY.get(code, "none"),
            "bert_key": keymeta.get(hid, {}).get("bert_key", ""),
        })

    rng = random.Random(args.seed)
    by_cat = defaultdict(list)
    for r in rows:
        by_cat[r["coder1_key"]].append(r)
    sample = []
    for cat, items in by_cat.items():
        rng.shuffle(items)
        sample.extend(items[: args.cap])
    rng.shuffle(sample)
    for i, r in enumerate(sample, start=1):
        r["rid"] = f"R{i:03d}"
    print(f"Sample: {len(sample)} passages")
    dist = defaultdict(int)
    for r in sample:
        dist[r["coder1_key"]] += 1
    for k in sorted(dist):
        print(f"  {k:48s} {dist[k]}")

    # Build blinded workbook.
    wb = Workbook()
    build_instructions(wb.active)
    lists = wb.create_sheet("Lists")
    for i, opt in enumerate(DROPDOWN_OPTIONS, start=1):
        lists.cell(row=i, column=1, value=opt)
    for i, opt in enumerate(CONF_OPTIONS, start=1):
        lists.cell(row=i, column=2, value=opt)
    lists.sheet_state = "hidden"

    ws = wb.create_sheet("Coding")
    headers = ["ID", "Fandom", "Passage (English)",
               "Your sub-theme (pick one)", "Confidence", "Notes"]
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for i, r in enumerate(sample, start=2):
        ws.cell(row=i, column=1, value=r["rid"])
        ws.cell(row=i, column=2, value=r["fandom"])
        ws.cell(row=i, column=3, value=r["passage"]).alignment = WRAP
        ws.cell(row=i, column=4, value="")
        ws.cell(row=i, column=5, value="")
        ws.cell(row=i, column=6, value="").alignment = WRAP

    n = len(sample)
    dv = DataValidation(type="list", formula1=f"=Lists!$A$1:$A${len(DROPDOWN_OPTIONS)}",
                        allow_blank=True, showDropDown=False)
    dv.prompt = "Select the ONE best-fitting sub-theme, or None / Other."
    ws.add_data_validation(dv)
    dv.add(f"D2:D{n+1}")
    dv2 = DataValidation(type="list", formula1=f"=Lists!$B$1:$B${len(CONF_OPTIONS)}", allow_blank=True)
    ws.add_data_validation(dv2)
    dv2.add(f"E2:E{n+1}")
    for col, w in zip("ABCDEF", [7, 16, 95, 52, 12, 28]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    for r in range(2, n + 2):
        ws.row_dimensions[r].height = 90
    wb.save(args.out)

    with open(args.keyout, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rid", "hc_id", "fandom", "coder1_key", "bert_key", "passage_en"])
        for r in sample:
            w.writerow([r["rid"], r["hc_id"], r["fandom"], r["coder1_key"],
                        r["bert_key"], r["passage"]])
    print(f"\nWrote coder workbook : {args.out}")
    print(f"Wrote retained key   : {args.keyout}")


if __name__ == "__main__":
    main()
