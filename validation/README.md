# Thematic coding & reliability

This directory documents how the collected corpus was thematically coded and how
the reliability of that coding was checked. It is provided for **reproducibility
and transparency**; the collection pipeline itself lives in [`../collection`](../collection).

## The coding frame

Three themes, seven sub-themes, derived from the interview analysis (see
`themes.py`):

- **Bridging Fiction with Reality** — Sensory Immersion; Authenticity and the
  Production World; Narrative Verification and Re-Framing
- **Collective Belonging** — Sustained Fan Communities and Performed Fandom; Fan
  Communitas and Companionship
- **Nostalgia and Reconnection** — Identity Formation and Biographical
  Reconnection; Escapism and Coping

Passages were read and coded by the researchers. Sentence-embedding similarity
was used only as a **retrieval aid** to surface candidate passages for reading;
it was **not** used as an automatic classifier.

## Reliability check (honest result)

One researcher coded the full set of screened passages. A stratified subset of
**68 passages** was then coded independently by a second researcher, blind to the
first coder's labels. Inter-coder agreement was **fair, not strong**:

| Level | Agreement | Cohen's κ |
|---|---|---|
| Sub-theme (7 categories) | 38.2% | **0.28** |
| Aggregate theme (3 categories) | 50.0% | **0.27** |

Because the fine-grained sub-themes were not independently reproducible, the
accompanying paper treats the thematic framework as an **interpretive reading**
of the corpus rather than a validated classification, and reports the netnography
qualitatively. The embedding similarity model matched the human coding on only
about a third of passages, so it is described purely as a screening aid.

## Files

```
validation/
├── themes.py                    # 3-theme / 7-sub-theme definitions + keywords
├── recode_passages.py           # score passages against themes.py (retrieval aid)
├── make_thematic_table.py       # prevalence summaries
├── build_validation_sample.py   # build a blinded coder workbook (label map)
├── build_second_coder.py        # build the blinded second-coder reliability sample
├── score_second_coder.py        # compute Cohen's kappa (coder 1 vs coder 2)
├── analyze_validation.py        # confusion / disagreement diagnostics
└── data/
    ├── coded_passages_merged.jsonl   # 1,811 passages with retrieval scores
    ├── Human_coding_coderA.xlsx      # full human coding (coder 1, gold standard)
    ├── second_coder_reliability.xlsx # blinded 68-passage subset (coder 2)
    ├── second_coder_key.csv          # coder-1 + retrieval labels for the subset
    └── human_coding_key.csv          # passage metadata for the full coding
```

## Reproduce the κ

Run from inside `validation/`:

```bash
pip install openpyxl
python score_second_coder.py \
    --coder2 data/second_coder_reliability.xlsx \
    --key    data/second_coder_key.csv
```

This prints the sub-theme and theme-level agreement and Cohen's κ reported above.
