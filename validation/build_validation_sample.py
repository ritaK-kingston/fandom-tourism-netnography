"""Build a blinded, stratified human-validation sample for the coding frame.

Draws a stratified random sample of coded passages (primary cosine >= 0.30),
capped per sub-theme, shuffles them, strips the BERT label, and writes two
independent coder workbooks (Excel) plus a retained answer key.

Each coder independently assigns the best-fitting sub-theme to every passage
WITHOUT seeing BERT's label. When both files come back, score_validation.py
computes human-human Cohen's kappa and BERT-vs-consensus accuracy — the real
numbers for the paper's Table 6.

Usage:
    python3 build_validation_sample.py --per-subtheme 8 --seed 20260614
Outputs (output/validation/):
    validation_coder_A.xlsx
    validation_coder_B.xlsx
    validation_key.csv        (retained — do NOT give to coders)
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

import themes
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation


# Short coder-facing labels (with codes) ↔ canonical theme/subtheme keys.
# Mirrors the paper's frame: 3 themes / 7 sub-themes.
CODE_TO_KEY = {
    "1a — Sensory Immersion": "bridging_fiction_reality/sensory_immersion",
    "1b — Authenticity and the Production World": "bridging_fiction_reality/authenticity_production",
    "1c — Narrative Verification and Re-Framing": "bridging_fiction_reality/narrative_verification",
    "2a — Sustained Fan Communities and Performed Fandom": "collective_belonging/sustained_community",
    "2b — Fan Communitas and Companionship": "collective_belonging/communitas_companionship",
    "3a — Identity Formation and Biographical Reconnection": "nostalgia_reconnection/identity_reconnection",
    "3b — Escapism and Coping": "nostalgia_reconnection/escapism_coping",
    "None / Other (does not fit any sub-theme)": "none",
}
KEY_TO_CODE = {v: k for k, v in CODE_TO_KEY.items()}
DROPDOWN_OPTIONS = list(CODE_TO_KEY.keys())
CONF_OPTIONS = ["High", "Medium", "Low"]

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(color="FFFFFF", bold=True)
WRAP = Alignment(wrap_text=True, vertical="top")


def definitions_rows() -> list[tuple[str, str, str]]:
    """(code-label, theme, full definition) for the instructions sheet."""
    rows = []
    for tkey in themes.THEME_KEYS:
        t = themes.THEMES[tkey]
        for skey, s in t["subthemes"].items():
            code = KEY_TO_CODE[f"{tkey}/{skey}"]
            rows.append((code, t["label"], s["description"]))
    return rows


def build_instructions(ws) -> None:
    ws.title = "Instructions"
    ws["A1"] = "Coding task — fan-tourism sub-theme validation"
    ws["A1"].font = Font(bold=True, size=14)
    intro = [
        "",
        "You will read short passages from fan travel narratives. For EACH passage, decide which ONE",
        "sub-theme best describes what the passage is expressing, and select it from the dropdown in the",
        "'Coding' sheet (column D). If none fits, choose 'None / Other'.",
        "",
        "Please code independently — do not confer with the other coder until both of you are finished.",
        "Optionally record how confident you are (column E) and any notes (column F).",
        "",
        "The three themes and ten sub-themes are defined below.",
    ]
    r = 2
    for line in intro:
        ws.cell(row=r, column=1, value=line)
        r += 1
    # Definitions table
    hdr = r + 1
    for c, title in enumerate(["Sub-theme (select this in column D)", "Theme", "Definition"], start=1):
        cell = ws.cell(row=hdr, column=c, value=title)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    for i, (code, theme, desc) in enumerate(definitions_rows(), start=hdr + 1):
        ws.cell(row=i, column=1, value=code).alignment = WRAP
        ws.cell(row=i, column=2, value=theme).alignment = WRAP
        ws.cell(row=i, column=3, value=desc).alignment = WRAP
    ws.column_dimensions["A"].width = 52
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 95


def build_coder_workbook(path: Path, sample: list[dict]) -> None:
    wb = Workbook()
    build_instructions(wb.active)

    # Hidden sheet holding dropdown option lists (avoids the 255-char inline limit).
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
    for r, item in enumerate(sample, start=2):
        ws.cell(row=r, column=1, value=item["vid"])
        ws.cell(row=r, column=2, value=item["fandom"])
        ws.cell(row=r, column=3, value=item["passage"]).alignment = WRAP
        ws.cell(row=r, column=4, value="")
        ws.cell(row=r, column=5, value="")
        ws.cell(row=r, column=6, value="").alignment = WRAP

    n = len(sample)
    dv_sub = DataValidation(
        type="list",
        formula1=f"=Lists!$A$1:$A${len(DROPDOWN_OPTIONS)}",
        allow_blank=True, showDropDown=False,
    )
    dv_sub.error = "Please pick a sub-theme from the dropdown."
    dv_sub.prompt = "Select the ONE best-fitting sub-theme."
    ws.add_data_validation(dv_sub)
    dv_sub.add(f"D2:D{n+1}")

    dv_conf = DataValidation(
        type="list",
        formula1=f"=Lists!$B$1:$B${len(CONF_OPTIONS)}",
        allow_blank=True, showDropDown=False,
    )
    ws.add_data_validation(dv_conf)
    dv_conf.add(f"E2:E{n+1}")

    ws.column_dimensions["A"].width = 7
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 95
    ws.column_dimensions["D"].width = 52
    ws.column_dimensions["E"].width = 12
    ws.column_dimensions["F"].width = 30
    ws.freeze_panes = "A2"
    for r in range(2, n + 2):
        ws.row_dimensions[r].height = 90
    wb.save(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passages", default="output/coded_passages_merged.jsonl")
    ap.add_argument("--outdir", default="output/validation")
    ap.add_argument("--per-subtheme", type=int, default=11,
                    help="Max passages sampled per sub-theme (7 sub-themes -> ~77).")
    ap.add_argument("--seed", type=int, default=20260614)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    rows = [json.loads(l) for l in Path(args.passages).read_text().splitlines() if l.strip()]
    coded = [r for r in rows if r.get("theme")]

    fmap = {"harry_potter": "Harry Potter", "game_of_thrones": "Game of Thrones",
            "sherlock": "Sherlock", "breaking_bad": "Breaking Bad"}

    by_sub: dict[str, list[dict]] = defaultdict(list)
    for r in coded:
        by_sub[f"{r['theme']}/{r['subtheme']}"].append(r)

    sample: list[dict] = []
    for skey, items in by_sub.items():
        rng.shuffle(items)
        for r in items[: args.per_subtheme]:
            sample.append({
                "url": r["url"], "passage_idx": r.get("passage_idx"),
                "fandom": fmap.get(r.get("fandom_hint"), r.get("fandom_hint")),
                "passage": (r.get("passage_en") or r.get("passage_original") or "").strip(),
                "bert_key": skey, "score": round(r.get("score", 0), 4),
            })
    rng.shuffle(sample)
    for i, item in enumerate(sample, start=1):
        item["vid"] = f"V{i:03d}"

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    build_coder_workbook(outdir / "validation_coder_A.xlsx", sample)
    build_coder_workbook(outdir / "validation_coder_B.xlsx", sample)

    # Retained key (NOT for coders).
    with open(outdir / "validation_key.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["vid", "url", "passage_idx", "fandom", "bert_key",
                    "bert_label", "score", "passage_en"])
        for item in sample:
            w.writerow([item["vid"], item["url"], item["passage_idx"], item["fandom"],
                        item["bert_key"], KEY_TO_CODE.get(item["bert_key"], item["bert_key"]),
                        item["score"], item["passage"]])

    # Report distribution.
    dist = defaultdict(int)
    for item in sample:
        dist[item["bert_key"]] += 1
    print(f"Validation sample: {len(sample)} passages")
    for k in sorted(dist):
        print(f"  {k:48s} {dist[k]}")
    print(f"\nWrote: {outdir}/validation_coder_A.xlsx")
    print(f"       {outdir}/validation_coder_B.xlsx")
    print(f"       {outdir}/validation_key.csv  (retained)")


if __name__ == "__main__":
    main()
