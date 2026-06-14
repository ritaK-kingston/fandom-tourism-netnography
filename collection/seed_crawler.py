"""
Seed-crawl utilities — discover URLs from each curated seed source.

Per-source strategies:
  - rss          : try common feed URLs, parse with feedparser
  - sitemap      : try common sitemap locations and extract URLs
  - site_search  : use Serper with site:DOMAIN <queries> from narrative_queries
  - platform_search : same, but with native-language vocab for big platforms
  - single_url   : just return that one URL
  - subreddit    : use Reddit's .json API to pull recent/top self-posts
"""

from __future__ import annotations

import logging
import time
from urllib.parse import urlparse, urljoin

import feedparser
import requests

from narrative_queries import generate_seed_search_queries
from search_backends import SerperBackend, hl_gl_for

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.9, */*;q=0.5",
}

COMMON_FEED_PATHS = ["/feed/", "/feed", "/rss/", "/rss", "/atom.xml", "/index.xml", "/feed.xml"]
COMMON_SITEMAP_PATHS = ["/sitemap.xml", "/sitemap_index.xml", "/sitemap-index.xml", "/post-sitemap.xml"]


def discover_urls_for_seed(seed: dict, backend: SerperBackend, fandoms: list[str], max_per_seed: int = 80) -> list[str]:
    """Dispatch on seed["strategy"] and return up to max_per_seed candidate URLs."""
    strategy = seed.get("strategy")
    try:
        if strategy == "rss":
            return _from_rss(seed["url"], max_per_seed)
        if strategy == "sitemap":
            return _from_sitemap(seed["url"], max_per_seed)
        if strategy == "site_search":
            return _from_site_search(seed, backend, fandoms, max_per_seed)
        if strategy == "platform_search":
            return _from_platform_search(seed, backend, fandoms, max_per_seed)
        if strategy == "single_url":
            return [seed["url"]]
        if strategy == "subreddit":
            return _from_subreddit(seed["url"], max_per_seed)
    except Exception as exc:
        logger.warning("Discovery failed for %s (%s): %s", seed.get("id"), strategy, exc)
    return []


# ──────────────────────────────────────────────────────────────────────
# RSS / Atom feeds
# ──────────────────────────────────────────────────────────────────────

def _from_rss(root_url: str, limit: int) -> list[str]:
    urls: list[str] = []
    for path in COMMON_FEED_PATHS:
        feed_url = urljoin(root_url.rstrip("/") + "/", path.lstrip("/"))
        try:
            feed = feedparser.parse(feed_url)
            entries = feed.get("entries", [])
            if entries:
                for entry in entries:
                    link = entry.get("link") or entry.get("id")
                    if link and link not in urls:
                        urls.append(link)
                    if len(urls) >= limit:
                        break
                if urls:
                    logger.info("RSS %s → %d URLs", feed_url, len(urls))
                    return urls[:limit]
        except Exception as exc:
            logger.debug("RSS attempt failed at %s: %s", feed_url, exc)
            continue
    # Try the root URL itself as a feed
    try:
        feed = feedparser.parse(root_url)
        for entry in feed.get("entries", []):
            link = entry.get("link") or entry.get("id")
            if link and link not in urls:
                urls.append(link)
    except Exception:
        pass
    return urls[:limit]


# ──────────────────────────────────────────────────────────────────────
# Sitemap
# ──────────────────────────────────────────────────────────────────────

def _from_sitemap(root_url: str, limit: int) -> list[str]:
    import re
    urls: list[str] = []
    for path in COMMON_SITEMAP_PATHS:
        sm_url = urljoin(root_url.rstrip("/") + "/", path.lstrip("/"))
        try:
            resp = requests.get(sm_url, headers=_HEADERS, timeout=10)
            if resp.status_code != 200:
                continue
            found = re.findall(r"<loc>(.*?)</loc>", resp.text)
            for u in found:
                if u not in urls:
                    urls.append(u)
                if len(urls) >= limit:
                    break
            if urls:
                logger.info("Sitemap %s → %d URLs", sm_url, len(urls))
                return urls[:limit]
        except Exception as exc:
            logger.debug("Sitemap attempt failed at %s: %s", sm_url, exc)
    return urls[:limit]


# ──────────────────────────────────────────────────────────────────────
# Site-scoped Serper search
# ──────────────────────────────────────────────────────────────────────

def _from_site_search(seed: dict, backend: SerperBackend, fandoms: list[str], limit: int) -> list[str]:
    urls: list[str] = []
    queries = generate_seed_search_queries(seed, fandoms)
    hl, gl = hl_gl_for(seed["language"])
    for q, _fandom, _lang in queries:
        results = backend.search(q, num_results=10, hl=hl, gl=gl)
        for u in results:
            if u not in urls:
                urls.append(u)
        time.sleep(2.0)
        if len(urls) >= limit:
            break
    logger.info("Site-search %s → %d URLs (%d queries)", seed["id"], len(urls), len(queries))
    return urls[:limit]


# ──────────────────────────────────────────────────────────────────────
# Platform search (multilingual)
# ──────────────────────────────────────────────────────────────────────

def _from_platform_search(seed: dict, backend: SerperBackend, fandoms: list[str], limit: int) -> list[str]:
    # Same as site_search but signals broader scope; the query templates
    # already include both bridge phrases and fandom in the seed's language.
    return _from_site_search(seed, backend, fandoms, limit)


# ──────────────────────────────────────────────────────────────────────
# Subreddit
# ──────────────────────────────────────────────────────────────────────

def _from_subreddit(subreddit_url: str, limit: int) -> list[str]:
    """
    Use Reddit's JSON listing endpoints to find long self-posts.
    Limits to text submissions ≥600 selftext words.
    """
    base = subreddit_url.rstrip("/")
    listing_paths = ["/top.json?t=all&limit=100", "/top.json?t=year&limit=100", "/hot.json?limit=100"]
    urls: list[str] = []

    for lp in listing_paths:
        try:
            resp = requests.get(base + lp, headers=_HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            for child in data.get("data", {}).get("children", []):
                d = child.get("data", {})
                if not d.get("is_self"):
                    continue
                selftext = d.get("selftext", "") or ""
                if len(selftext.split()) < 200:  # cheap pre-filter
                    continue
                permalink = d.get("permalink")
                if permalink:
                    full = "https://www.reddit.com" + permalink
                    if full not in urls:
                        urls.append(full)
                if len(urls) >= limit:
                    break
            time.sleep(2.0)
            if len(urls) >= limit:
                break
        except Exception as exc:
            logger.debug("Subreddit %s %s failed: %s", base, lp, exc)
            continue

    logger.info("Subreddit %s → %d candidate self-posts", base, len(urls))
    return urls[:limit]
