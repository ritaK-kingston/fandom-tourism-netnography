# Fandom Tourism Netnography — Computational Pipeline

Companion code and data for a research paper on the **emotional motivations behind post-series fan tourism to filming locations**, studying four fandoms: *Harry Potter*, *Game of Thrones*, *Breaking Bad*, and *Sherlock*.

The pipeline implements a three-stage **computational netnography** approach:

1. **Collection** — Automated harvesting of long-form, multilingual blog posts and travel accounts from the public web.
2. **Analysis** — NLP-based thematic coding using BERT embeddings and zero-shot emotion detection.
3. **Paper tools** — Utilities for cross-referencing quotes and generating formatted Word documents.

---

## Results at a Glance

| Metric | Value |
|--------|-------|
| Unique sources harvested | 632 |
| Passages segmented | 19,832 |
| Passages with theme match | 2,921 (14.7%) |
| Languages covered | 8 (en, fr, de, es, it, pt, nl, th) |
| Fandoms | 4 |
| Themes | 3 major, 10 sub-themes |
| Emotions detected | 16 labels |

---

## Repository Structure

```
fandom-tourism-netnography/
├── README.md                 # This file
├── LICENSE                   # MIT License
├── CITATION.cff              # Machine-readable citation metadata
├── requirements.txt          # Python dependencies
├── config.yaml               # Pipeline configuration
├── .env.example              # Template for API keys
├── .gitignore
│
├── collection/               # Stage 1: Data collection
│   ├── harvester.py          #   Main orchestrator (search → fetch → filter → store)
│   ├── queries.py            #   Multilingual query generation (10 languages)
│   ├── search_backends.py    #   Pluggable search APIs (Google CSE / Serper.dev)
│   ├── extractor.py          #   Web content extraction (trafilatura)
│   └── filters.py            #   Quality filtering (length, first-person, location)
│
├── analysis/                 # Stage 2: NLP analysis
│   ├── themes.py             #   Theme / sub-theme taxonomy and emotion labels
│   ├── nlp_pipeline.py       #   BERT embeddings, cosine classification, emotion detection
│   └── reporting.py          #   Aggregation, CSV/JSON export, summary reports
│
├── paper_tools/              # Stage 3: Paper preparation
│   ├── cross_reference.py    #   Verify quotes in paper match appendix table
│   └── build_quotes_docx.py  #   Generate formatted quote shortlist .docx
│
├── curated_quotes/           # Hand-curated quote collections
│   ├── harry_potter_quotes_by_theme.md
│   ├── got_fan_diary_quotes.md
│   └── quotes_shortlist_top15.csv
│
├── docs/                     # Additional documentation
│   └── COLLECTION_PLAN.md    #   Detailed netnography methodology plan
│
└── output/                   # Generated data (large files excluded from repo)
    └── analysis_report.json  #   Summary statistics from the full pipeline run
```

---

## Theoretical Framework

The pipeline classifies fan-authored text into three themes grounded in the paper's qualitative analysis:

### 1. Bridging Fiction with Reality
The desire to collapse the boundary between the screen world and lived experience.
- **Sensory Immersion** — "stepping into" the world, déjà-vu, suspension of reality
- **Reality Verification** — processing character deaths by seeing sets are constructed
- **Behind-the-Scenes Curiosity** — interest in production, craftsmanship, authenticity
- **Narrative Completion** — using visits to resolve or extend unfinished storylines

### 2. Nostalgia and Reconnection
The biographical need to reconnect with formative experiences through place-based encounters.
- **Childhood Identity** — the series as a formative presence shaping who the fan became
- **Escapism and Coping** — the series as an emotional refuge across life phases
- **Intergenerational Transmission** — sharing fandom with children and grandchildren

### 3. Collective Belonging
The profoundly social character of post-series fan tourism.
- **Instant Community** — rapid connections with strangers united by shared devotion
- **Ongoing Communities** — fan groups organising repeated visits
- **Shared Grief** — communal mourning after series termination

---

## Quick Start

### Prerequisites

- Python 3.10+
- A search API key ([Serper.dev](https://serper.dev/) offers 2,500 free queries)

### Installation

```bash
git clone https://github.com/OWNER/fandom-tourism-netnography.git
cd fandom-tourism-netnography

python -m venv venv
source venv/bin/activate        # macOS / Linux
# venv\Scripts\activate         # Windows

pip install -r requirements.txt
```

### Configuration

1. Copy `.env.example` to `.env` and add your API key(s).
2. Edit `config.yaml` and paste your key under `search.serper.api_key` (or `search.google_cse`).
3. Adjust `languages`, `fandoms`, and `filtering` thresholds as needed.

---

## Usage

All commands are run from the project root directory.

### Stage 1 — Data Collection

```bash
# Preview the queries that will be generated (no API calls)
python -m collection.harvester --dry-run

# Run the full harvest
python -m collection.harvester

# Harvest a single fandom
python -m collection.harvester --fandom harry_potter

# Resume an interrupted run (skips completed queries)
python -m collection.harvester --resume

# Verbose logging
python -m collection.harvester --resume -v
```

Output: `output/harvested_posts.jsonl` — one JSON record per accepted post.

### Stage 2 — NLP Analysis

```bash
# Run the full NLP pipeline (embedding + themes + emotions)
python -m analysis.nlp_pipeline

# Process a random sample of 50 posts (useful for testing)
python -m analysis.nlp_pipeline --sample 50

# Skip emotion detection for a faster run
python -m analysis.nlp_pipeline --skip-emotions

# Single fandom
python -m analysis.nlp_pipeline --fandom game_of_thrones
```

Output:
- `output/coded_passages.jsonl` — one record per passage with theme scores and emotions
- `output/post_summaries.jsonl` — one record per post with aggregated themes and emotions

### Stage 3 — Reporting

```bash
# Generate summary statistics, CSV exports, and a JSON report
python -m analysis.reporting
```

Output:
- `output/coded_passages.csv` — flat CSV for spreadsheets / SPSS
- `output/post_summaries.csv` — post-level summaries
- `output/analysis_report.json` — full statistical report

### Paper Tools (optional)

```bash
# Cross-reference quotes between paper and appendix
python -m paper_tools.cross_reference \
    --paper  "path/to/paper.docx" \
    --appendix "path/to/appendix.docx"

# Generate a formatted Word document from the quote shortlist
python -m paper_tools.build_quotes_docx \
    --csv  curated_quotes/quotes_shortlist_top15.csv \
    --out  output/quote_shortlist.docx
```

---

## How It Works

### Data Collection Pipeline

```
config.yaml
    │
    ▼
queries.generate_queries()          Expands fandoms × languages × locations
    │                                into search query strings
    ▼
search_backends.search()            Calls Serper.dev or Google CSE API
    │                                returns candidate URLs
    ▼
extractor.extract_article()         Fetches page, extracts clean text
    │                                via trafilatura with fallback
    ▼
filters.passes_quality_filter()     Enforces word count, paragraph count,
    │                                first-person markers, location references,
    │                                and language detection
    ▼
output/harvested_posts.jsonl        Accepted posts stored as JSONL
```

### NLP Analysis Pipeline

```
output/harvested_posts.jsonl
    │
    ▼
segment_post()                      Splits posts into paragraph-level passages
    │                                (merges short fragments)
    ▼
embed_passages()                    Generates 384-dim embeddings using
    │                                all-MiniLM-L6-v2 (sentence-transformers)
    ▼
classify_themes_embedding()         Cosine similarity against theme descriptions
    │                                (threshold: 0.30) + keyword_boost()
    ▼
detect_emotions()                   Zero-shot classification using
    │                                facebook/bart-large-mnli across
    │                                16 emotion labels
    ▼
output/coded_passages.jsonl         Per-passage theme and emotion scores
output/post_summaries.jsonl         Per-post aggregated summaries
```

---

## Hardware Notes

- **Apple Silicon (M1/M2/M3):** The pipeline automatically uses MPS acceleration for the zero-shot emotion classifier when available.
- **CUDA GPUs:** Automatically detected and used.
- **CPU only:** Works without a GPU; emotion detection will be slower (~30-60 min for 632 posts vs ~10 min on GPU).

For long-running harvests on macOS, consider using `caffeinate` to prevent sleep:

```bash
caffeinate -i -s python -m collection.harvester --resume -v
```

---

## Reproducing the Full Dataset

The large output files (`harvested_posts.jsonl`, `coded_passages.jsonl`, etc.) are excluded from the repository due to size. To reproduce:

1. Obtain a Serper.dev API key and configure `config.yaml`
2. Run the harvester: `python -m collection.harvester`
3. Run the NLP pipeline: `python -m analysis.nlp_pipeline`
4. Generate reports: `python -m analysis.reporting`

The `output/analysis_report.json` file included in this repository contains the summary statistics from our complete pipeline run.

---

## Ethics

- Only publicly available content is collected (no login-gated or private content)
- Rate limiting is enforced between API calls and page fetches
- Domains known to disallow scraping (YouTube, Instagram, TikTok, X/Twitter) are skipped
- The User-Agent identifies the bot as academic research
- Author handles in the dataset are those publicly displayed on blogs and websites

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.

## Citation

If you use this code or data in your research, please cite the accompanying paper. See [CITATION.cff](CITATION.cff) for machine-readable metadata.
