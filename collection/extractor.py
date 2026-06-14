"""
Article text extraction.

Wrapper around trafilatura with extra handling for:
  - common platforms (Reddit JSON, Medium AMP, Substack RSS-embed)
  - binary URL skipping
  - fallback requests fetch
"""

from __future__ import annotations

import json
import logging
from urllib.parse import urlparse

import requests
import trafilatura

from asian_sources import extract_with_custom_handler, normalise_url

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ja;q=0.8,zh;q=0.7,ko;q=0.7",
}

SKIP_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".mp4", ".mp3", ".zip", ".gz"}
SKIP_DOMAINS = {"youtube.com", "youtu.be", "instagram.com", "tiktok.com", "twitter.com", "x.com"}


def extract_article(url: str, timeout: int = 30) -> dict | None:
    """Fetch a URL and return {url, domain, title, author, date, text}, or None."""
    url = normalise_url(url)
    parsed = urlparse(url)
    if any(parsed.path.lower().endswith(ext) for ext in SKIP_EXTENSIONS):
        return None
    if any(d in parsed.netloc for d in SKIP_DOMAINS):
        return None

    # Reddit JSON path
    if "reddit.com" in parsed.netloc and "/comments/" in parsed.path:
        return _extract_reddit_post(url, timeout)

    # Asian platforms with custom handlers (Naver, Pantip)
    custom = extract_with_custom_handler(url, timeout)
    if custom is not None:
        return custom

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
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=timeout, allow_redirects=True)
        resp.raise_for_status()
        if "text/html" not in resp.headers.get("Content-Type", ""):
            return None
        return resp.text
    except Exception:
        return None


def _extract_reddit_post(url: str, timeout: int) -> dict | None:
    """Use Reddit's public .json endpoint for clean self-post extraction."""
    json_url = url.rstrip("/") + ".json"
    try:
        resp = requests.get(json_url, headers=_HEADERS, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        logger.debug("Reddit JSON fetch failed for %s: %s", url, exc)
        return None

    try:
        post = data[0]["data"]["children"][0]["data"]
    except (KeyError, IndexError, TypeError):
        return None

    text = (post.get("selftext") or "").strip()
    if not text or len(text.split()) < 100:
        return None

    parsed = urlparse(url)
    return {
        "url": url,
        "domain": parsed.netloc.removeprefix("www."),
        "title": (post.get("title") or "").strip(),
        "author": (post.get("author") or "").strip(),
        "date": str(post.get("created_utc") or ""),
        "text": text,
    }
