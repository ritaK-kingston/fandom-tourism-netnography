# Fandom Tourism Netnography — Data-Collection Pipeline

Companion **data-collection** code and corpus for a research paper on the emotional motivations behind **post-series fan tourism** to filming locations, across four fandoms: *Harry Potter*, *Game of Thrones*, *Breaking Bad*, and *Sherlock*.

This repository covers the work to **collect the blogs and posts**: discovering candidate sources, extracting their text, filtering for genuine first-person fan-visit narratives, translating non-English material, and merging everything into a clean, deduplicated corpus. For transparency it also includes a [`validation/`](validation) directory documenting how the corpus was thematically coded and the (honest) inter-coder reliability of that coding.

---

## The corpus

The finalised corpus (`corpus/`) is **34 long-form fan-visit narratives**, distilled from several thousand raw items by the multi-stage filters below.

| | Posts | Passages |
|---|---|---|
| Harry Potter | 14 | 805 |
| Breaking Bad | 9 | 530 |
| Game of Thrones | 7 | 301 |
| Sherlock | 4 | 175 |
| **Total** | **34** | **1,811** |

- **Languages:** English (21), Korean (11), Thai (2) — non-English posts are translated, with the original text retained.
- **Platforms:** personal travel blogs (WordPress / Substack / independent, 11), Naver blogs (10), YouTube vlog transcripts (12), and one Thai discussion-forum (Pantip) post.

Files:
- `corpus/posts_merged.jsonl` — original-language posts (one JSON object per line).
- `corpus/posts_merged_translated.jsonl` — same posts with an English-equivalent `text_en` field.
- `corpus/posts_merged_translated.pdf` — human-readable rendering of the corpus for review.

---

## How collection works

1. **Discover** candidate URLs from a curated seed list and targeted, destination-led, first-person web queries (Serper.dev), plus direct scraping of Asian blog platforms and YouTube vlog discovery.
2. **Extract** the main article text (trafilatura) and detect language.
3. **Filter** with a four-stage gate (`filters.py`): length & form → place-visit co-occurrence → tourism "bridge" phrase near first-person voice → anti-patterns (travel-guide / review-site language).
4. **Translate** non-English posts (Google Translate via `deep-translator`; an optional NLLB translator is also included).
5. **Merge** into a deduplicated corpus restricted to the four study fandoms (`merge_corpus.py`).

---

## Repository structure

```
fandom-tourism-netnography/
├── README.md
├── LICENSE
├── CITATION.cff
├── requirements.txt
├── config.yaml                  # thresholds, languages, fandoms (no secrets)
├── .env.example                 # API-key template (SERPER_API_KEY, REDDIT_*)
│
├── collection/                  # the data-collection pipeline
│   ├── search_backends.py       #   Serper.dev search backend
│   ├── narrative_queries.py     #   query generation
│   ├── seed_sources.py          #   curated seed sites
│   ├── seed_crawler.py          #   per-seed URL discovery (RSS / crawl)
│   ├── extractor.py             #   main-content extraction (trafilatura)
│   ├── filters.py               #   four-stage quality filter
│   ├── narrative_harvester.py   #   main orchestrator (seeds + search → corpus)
│   ├── sherlock_harvest.py      #   destination-led Sherlock harvest
│   ├── targeted_harvest.py      #   destination-led harvest, all four fandoms
│   ├── reddit_harvester.py      #   Reddit self-posts (OAuth-capable)
│   ├── asian_sources.py         #   Naver / Pantip etc. helpers
│   ├── asian_direct_discovery.py#   direct discovery on Asian platforms
│   ├── asian_direct_harvester.py#   direct harvest on Asian platforms
│   ├── youtube_discovery.py     #   YouTube vlog discovery (yt-dlp)
│   ├── youtube_transcripts.py   #   transcript fetch (captions / ASR)
│   ├── youtube_harvester.py     #   YouTube transcript harvest + filter
│   ├── translate_corpus.py      #   optional NLLB translator
│   ├── retranslate_google.py    #   Google-Translate re-translation
│   ├── retranslate_flagged.py   #   re-translate flagged posts
│   ├── refilter.py              #   re-run filters on harvested posts
│   ├── refilter_asian.py        #   re-filter Asian-platform posts
│   ├── reharvest_rejected.py    #   re-fetch + re-check previous rejects
│   ├── merge_corpus.py          #   dedup + merge → final corpus
│   └── build_corpus_pdf.py      #   render corpus to review PDF
│
├── corpus/                      # the collected posts (final corpus)
├── validation/                  # thematic coding + inter-coder reliability
└── docs/
    └── COLLECTION_PLAN.md
```

---

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env        # then add your keys
export SERPER_API_KEY=...   # or set it in .env / config.yaml
```

Run the harvesters from inside `collection/` (they read `../config.yaml` or a local `config.yaml` and write to `output/`):

```bash
cd collection
python narrative_harvester.py        # main seed + search harvest
python targeted_harvest.py           # destination-led queries, all fandoms
python youtube_harvester.py          # YouTube vlog transcripts
python retranslate_google.py         # translate non-English posts
python merge_corpus.py               # build the merged corpus
python build_corpus_pdf.py           # render the review PDF
```

The intermediate working files (raw crawl, rejects, logs) are written to `output/` and are git-ignored; the finalised corpus is committed under `corpus/`.

---

## Ethics & data

Only publicly available material was collected, respecting site terms of use and `robots.txt`. No private communications or personally identifiable information were gathered; publicly visible usernames are not used for identification. The corpus is provided for academic reproducibility; copyright in the original posts remains with their authors.

## License

Code is released under the MIT License (see `LICENSE`).
