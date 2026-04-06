# Plan: Code for Netnography Data Collection

This document outlines how to build a data-collection pipeline for publicly available online content (blogs, Reddit, reviews, etc.) to support the film tourism netnography. The goal is to gather first-person, reflective text that can be coded to the three themes (Collective Belonging, Nostalgia and Reconnection, Bridging Fiction and Reality) and the two research questions (motivations; loss accommodation).

---

## 1. Overview of Sources and Technical Approach

| Source | Access method | Notes |
|--------|----------------|--------|
| **Reddit** | Official API (PRAW) or RSS | Rate limits; public subreddits only; search by keyword. |
| **Blogs / general web** | Search API (e.g. Google Custom Search, Bing) → fetch URL → parse HTML | Need search to discover URLs; then scrape full page. |
| **TripAdvisor** | Scrape review pages (respect robots.txt, rate limit) or use TA API if available | Structure: attraction page → review list → review text. |
| **YouTube** | YouTube Data API v3 (search) + optional scrape of description/captions | Search for "Harry Potter Studio Tour" etc.; get video meta + description. |
| **Fan forums** | Discover via search → scrape thread/list pages | Varies by site; need per-site parsers. |

**Pilot focus (Harry Potter):** Reddit (r/harrypotter, r/HarryPotterUK, r/travel), TripAdvisor (Warner Bros. Studio Tour, etc.), and web search → blog scraping are the most tractable for a first version.

---

## 2. Data Model (What the Code Stores)

Each “item” collected should be normalised to a common structure so that coding and export are source-agnostic.

```text
Record:
  id: string (e.g. UUID or source-specific ID)
  source_type: enum (reddit_post | reddit_comment | blog_post | tripadvisor_review | youtube_description | forum_post)
  source_name: string (e.g. "Reddit", "TripAdvisor - WB Studio Tour")
  url: string (canonical URL)
  author_handle: string (username or "Anonymous" if not available)
  date_published: date or null (post/review date if available)
  date_collected: date (when we harvested it)
  title: string (post title, review headline, or video title)
  body: string (full text: post body, review text, description, etc.)
  raw_html_or_json: optional (for reproducibility/quote-in-context)
  search_query_used: string (which keyword/query returned this item)
  language: string (e.g. "en")  # optional, filter non-English if needed
```

Export format for your workflow: **CSV** or **Excel** with one row per record, plus a second sheet or file for your theme/sub-theme/RQ coding (or do coding in the same file with extra columns).

---

## 3. Component Architecture

High-level pipeline:

```text
[Search/Discovery] → [Fetch & Parse] → [Dedupe & Normalise] → [Store] → [Export for coding]
```

### 3.1 Search / discovery

- **Reddit:** Use PRAW `subreddit.search()` or `reddit.subreddit(name).search()` with queries built from the plan’s keywords (e.g. “Harry Potter Studio Tour visit”, “Warner Bros Studio Tour why”, “Hogwarts tour childhood”, “pilgrimage”, “after the films ended”). Iterate over subreddits: r/harrypotter, r/HarryPotterUK, r/travel, r/london, etc.
- **Web/blogs:** Use a search API (Google Custom Search JSON API, or Bing Web Search API) with the same keyword list; collect URLs. No search API: use manual URL list or RSS feeds if blogs provide them.
- **TripAdvisor:** Start from known attraction URLs (e.g. Warner Bros. Studio Tour London); code crawls review listing pages and review detail URLs (respect pagination and rate limits).
- **YouTube:** YouTube Data API v3 `search.list()` with query like “Harry Potter Studio Tour experience”, “Hogwarts Studio Tour why I went”; collect video IDs, then get `snippet.description` (and optionally captions) via `videos.list()`.

Output of this stage: **list of (source_type, url_or_id, search_query)**.

### 3.2 Fetch and parse

- **Reddit:** PRAW `submission` object → extract `title`, `selftext`, `author.name`, `created_utc`, `permalink`; for comments, `comment.body`, `author`, `created_utc`. No need to store raw HTML; Reddit’s API gives clean text.
- **Web/blogs:** HTTP GET → HTML → BeautifulSoup or similar. Extract main content (e.g. `<article>`, or largest text block; remove nav/footer). Strip HTML to plain text. Respect `robots.txt` and use a reasonable User-Agent (e.g. “Academic research bot; contact email”).
- **TripAdvisor:** Request review page HTML; parse review blocks (title + body + date + username). Structure depends on TA’s markup; may need to handle JavaScript-rendered content (e.g. Playwright/Selenium) if content is dynamic.
- **YouTube:** API only: `videos.list(part="snippet")` → `snippet.description`, `snippet.title`, `snippet.publishedAt`, channel title. No scraping of YouTube pages required for descriptions.

Each fetcher returns a **normalised record** (or list of records for one page) matching the data model above.

### 3.3 Dedupe and normalise

- **Dedupe:** Key by `(source_type, url)` or by `(source_type, author_handle, date_published, title_normalised)`. Drop exact duplicate `body` text.
- **Normalise:** Trim whitespace; optional: normalise unicode, fix common encoding issues. Optionally detect language and flag or drop non-English if required.
- **Filter by length:** Discard very short items (e.g. &lt; 50 characters) so you focus on substantive posts/reviews.

### 3.4 Store

- **Simple option:** Append each record to a **CSV** (with a header). One file per source_type or one combined file.
- **Structured option:** SQLite table with columns matching the data model; allows querying and updating (e.g. add “theme_code” column when you code).
- **Reproducibility:** Log `date_collected`, `search_query_used`, and optionally store `raw_html_or_json` in a separate folder by `id` if you need to re-extract or verify quotes later.

### 3.5 Export for coding

- Export a **single CSV or Excel** with: `id`, `source_type`, `source_name`, `url`, `author_handle`, `date_published`, `title`, `body`, `search_query_used`.
- Leave empty columns: `theme`, `sub_theme`, `rq_motivation`, `rq_loss_accommodation`, `quality_gold_supporting`, `notes`. You fill these manually (or later with a simple coding UI).
- Optional: export a “quote-ready” view (e.g. truncated `body` + URL) for quick screening.

---

## 4. Keyword and Query Strategy (In Code)

Define a config (e.g. JSON or Python list) so queries are easy to adjust without changing logic.

**Harry Potter – motivation / loss (pilot):**

- **Collective:** “Harry Potter Studio Tour meet fans”, “Harry Potter tour with friends”, “Harry Potter family visit”, “WB Studio Tour group”, “Harry Potter pilgrimage community”.
- **Nostalgia:** “Harry Potter Studio Tour childhood”, “Harry Potter childhood dream”, “grew up with Harry Potter visit”, “Harry Potter shaped my childhood visit”, “Hogwarts tour since I was a kid”.
- **Bridging fiction/reality:** “Harry Potter Studio Tour stepping into”, “Harry Potter locations real”, “Harry Potter behind the scenes tour”, “Warner Bros Studio Tour experience”, “Harry Potter pilgrimage”, “come to terms with Harry Potter ending”.
- **General:** “Harry Potter Studio Tour why”, “Harry Potter location visit experience”, “Hogwarts Studio Tour emotional”.

**Reddit subreddits:** `["harrypotter", "HarryPotterUK", "travel", "london", "books"]`.

**TripAdvisor:** Start with one or two attraction IDs/URLs for Warner Bros. Studio Tour and optionally other HP locations.

The code should loop over these keywords (and subreddits for Reddit), call search/fetch, and tag each record with `search_query_used`.

---

## 5. Technology Stack (Suggested)

- **Language:** Python 3.10+.
- **Libraries:**
  - **Reddit:** `praw` (Reddit API). Requires Reddit app credentials (script type).
  - **HTTP + parsing:** `requests`, `beautifulsoup4`, `lxml`. Optional: `playwright` or `selenium` for JS-heavy sites (e.g. some review pages).
  - **Search:** `google-api-python-client` (Google Custom Search) or `requests` to Bing Web Search API; API keys required.
  - **YouTube:** `google-api-python-client` (YouTube Data API v3); API key.
  - **Storage:** `csv` (stdlib) or `pandas` for CSV/Excel export; optional `sqlite3` for SQLite.
  - **Config:** `json` or `yaml` for keywords and source list.
- **Environment:** Use a virtual environment; store API keys in environment variables or a local `.env` (not committed). No keys in the plan document.

---

## 6. Workflow and Script Layout

Suggested script layout:

1. **`config.py` or `config.json`**  
   Keywords, subreddit list, TripAdvisor base URLs, API keys (from env), output paths.

2. **`sources/reddit_collector.py`**  
   Functions: `search_subreddit(subreddit_name, query)` → list of submissions; `submission_to_record(submission)` → normalised record; optional: fetch top-level comments and turn into records.

3. **`sources/blog_collector.py`**  
   Function: `search_web(query)` → list of URLs; `fetch_and_parse(url)` → single record or None. Use a small delay between requests (e.g. 1–2 s).

4. **`sources/tripadvisor_collector.py`**  
   Functions: `get_review_list_page(attraction_url, page)` → list of review snippet URLs or IDs; `fetch_review(url)` → record. Include backoff and rate limiting.

5. **`sources/youtube_collector.py`**  
   Functions: `search_videos(query)` → list of video IDs; `get_video_details(video_id)` → record (title, description, date, channel).

6. **`pipeline.py` or `main.py`**  
   Load config; run each collector with the keyword set; collect lists of records; run dedupe/normalise; write to CSV/SQLite; then export “for_coding.csv” (or .xlsx) with empty theme columns.

7. **`export_for_coding.py`**  
   Optional: read stored data; add theme columns; output Excel/CSV for manual coding.

You can run the pipeline once for the pilot (Harry Potter only), then extend keywords and sources for Game of Thrones, Breaking Bad, Sherlock.

---

## 7. Ethics and Compliance (Built into the Code)

- **Public only:** Do not request or store content from private/closed communities or logged-in-only areas. For Reddit, use only public subreddits and public posts/comments.
- **Rate limiting:** Reddit (PRAW): follow API rules. For direct HTTP: e.g. 1 request per 1–2 seconds per domain; exponential backoff on 429.
- **User-Agent:** Identify the crawler (e.g. “AcademicResearchBot/1.0; purpose: film tourism netnography; contact: [email]”). Check each site’s `robots.txt` (e.g. with `urllib.robotparser`).
- **Storage:** Store only what’s needed (text, date, handle, URL). No passwords or private data. In the export for coding, you can use pseudonymised author IDs if your ethics protocol requires it; keep a separate mapping if you need to cite “Reddit user X” in the paper.
- **Reproducibility:** Log date collected and query; do not alter original text (aside from normalisation). Keep a copy of the raw response or normalised record so quotes can be verified.

---

## 8. Success Criteria for the Pilot (Harry Potter)

- **Volume:** Several hundred raw items (posts, reviews, descriptions) before dedupe/filter; after filters, aim for 50–150 substantive items.
- **Richness:** A subset of items (target 8–12 per theme) should be “meaningful” (first-person, motivation or loss clear, specific to HP/location). The code does not assess richness; you do that in coding. The code’s job is to give you a manageable, well-structured dataset to code.
- **Coverage:** At least two source types (e.g. Reddit + TripAdvisor, or Reddit + blogs) so the method is clearly multi-source.

---

## 9. Possible Extensions (Later)

- **Sentiment or keyword pre-filter:** Simple keyword-in-text check (e.g. “childhood”, “pilgrimage”, “community”) to rank or filter items before export (optional; can create bias if over-relied on).
- **Comment threads:** For Reddit, fetch top-level comments on highly relevant posts; treat each comment as a separate record if it’s first-person and substantive.
- **Other series:** Same pipeline with different config: keywords and subreddits for Game of Thrones, Breaking Bad, Sherlock.
- **Simple coding UI:** Local web form or spreadsheet script to assign theme/sub-theme/RQ and quality, writing back to the same CSV or SQLite.

---

## 10. Summary

| Step | Implementation |
|------|----------------|
| **Discover** | Reddit (PRAW search); web (search API → URLs); TripAdvisor (known URLs + pagination); YouTube (search API). |
| **Fetch** | Reddit: PRAW. Web: requests + BeautifulSoup (or Playwright if needed). TripAdvisor: requests + parser (or Playwright). YouTube: API only. |
| **Normalise** | One record format; dedupe by url/author+date+title; length filter. |
| **Store** | CSV or SQLite; optional raw copy for reproducibility. |
| **Export** | One CSV/Excel with body + metadata + empty theme columns for manual coding. |

The code is designed to be **transparent, reproducible, and ethics-aware**, and to produce a dataset that you can confidently code and then present in an integrated, triangulated findings section for a top journal.
