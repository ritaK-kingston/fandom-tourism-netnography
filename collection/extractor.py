"""
Article text extraction from arbitrary web pages.

Uses *trafilatura* for boilerplate removal and metadata extraction,
with a fallback to raw requests + basic HTML stripping.
"""

from __future__ import annotations

import json
import logging
from urllib.parse import urlparse

import requests
import trafilatura

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; AcademicResearchBot/1.0; "
        "purpose: film tourism netnography)"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

SKIP_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".mp4", ".mp3", ".zip", ".gz"}
SKIP_DOMAINS = {"youtube.com", "youtu.be", "instagram.com", "tiktok.com", "twitter.com", "x.com"}


def extract_article(url: str, timeout: int = 30) -> dict | None:
    """
    Fetch *url* and return a dict with extracted text and metadata,
    or ``None`` if the page cannot be processed.

    Returned keys: url, domain, title, author, date, text.
    """
    parsed = urlparse(url)

    if any(parsed.path.lower().endswith(ext) for ext in SKIP_EXTENSIONS):
        logger.debug("Skipping binary URL: %s", url)
        return None

    if any(d in parsed.netloc for d in SKIP_DOMAINS):
        logger.debug("Skipping unsupported domain: %s", url)
        return None

    try:
        downloaded = trafilatura.fetch_url(url)
        if downloaded is None:
            downloaded = _fallback_fetch(url, timeout)
        if downloaded is None:
            return None
    except Exception as exc:
        logger.warning("Fetch failed for %s: %s", url, exc)
        return None

    try:
        result_json = trafilatura.extract(
            downloaded,
            output_format="json",
            include_comments=False,
            include_tables=False,
            include_links=False,
            favor_recall=True,
        )
        if result_json is None:
            return None
        data = json.loads(result_json)
    except Exception as exc:
        logger.warning("Extraction failed for %s: %s", url, exc)
        return None

    text = (data.get("text") or "").strip()
    if not text:
        return None

    return {
        "url": url,
        "domain": parsed.netloc.removeprefix("www."),
        "title": (data.get("title") or "").strip(),
        "author": (data.get("author") or "").strip(),
        "date": (data.get("date") or "").strip(),
        "text": text,
    }


def _fallback_fetch(url: str, timeout: int) -> str | None:
    """Plain requests fallback when trafilatura's fetcher fails."""
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=timeout, allow_redirects=True)
        resp.raise_for_status()
        if "text/html" not in resp.headers.get("Content-Type", ""):
            return None
        return resp.text
    except Exception as exc:
        logger.debug("Fallback fetch failed for %s: %s", url, exc)
        return None
