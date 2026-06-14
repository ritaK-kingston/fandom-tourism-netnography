"""
Direct discovery against Asian content platforms — bypasses Serper.

Each platform has its own native search / tag / topic surface that often
exposes content Google never indexes. Functions return de-duplicated lists
of (url, fandom, language) tuples that can be fed straight into the
existing ``narrative_harvester._process_url`` pipeline.

Working platforms (server-side rendered, scrapable without JS):
* Naver  — Korean web-search blog tab
* Brunch — Korean long-form (articleList embedded JSON)
* Hatena — Japanese blog ecosystem (search.hatena.ne.jp)
* Pantip — Thai forum (room + tag pages, fandom filter does the work)

Note.com and Ameblo's blogsearch are SPAs (Nuxt / Next.js) — server-side
HTML is just a shell. We'd need a headless browser to scrape them, so they
are intentionally not included here.

Public API
----------
discover_all_asian_direct(fandoms, *, lang_filter=None, max_pages=2)
    Returns a merged, de-duplicated candidate list.
"""

from __future__ import annotations

import json
import logging
import re
import time
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

from asian_sources import FANDOM_NATIVE, normalise_url

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────
# Native pilgrimage / set-jet keywords per language. Combined with each
# fandom's native name to build platform queries.
# ─────────────────────────────────────────────────────────────────────────

PILGRIMAGE_TERMS = {
    "ja":      ["聖地巡礼",  "ロケ地",       "撮影地巡り",   "旅行"],
    "ko":      ["성지순례",  "촬영지",       "방문",         "여행"],
    "th":      ["ตามรอย",   "สถานที่ถ่ายทำ", "ทริป",        "เที่ยว"],
}

_HEADERS_BASE = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def _safe_get(url: str, *, timeout: int = 20, headers: dict | None = None) -> requests.Response | None:
    try:
        resp = requests.get(url, headers=headers or _HEADERS_BASE, timeout=timeout)
        if resp.status_code == 200:
            return resp
        logger.debug("non-200 %d for %s", resp.status_code, url)
    except Exception as exc:
        logger.debug("fetch error %s: %s", url, exc)
    return None


# ─────────────────────────────────────────────────────────────────────────
# Brunch — Korean long-form essay platform
# ─────────────────────────────────────────────────────────────────────────
#
# Keyword pages render the article list as ``var articleList = [...]``
# embedded JSON. Each entry has ``article.no`` + ``article.userId``
# from which we reconstruct ``brunch.co.kr/@<userId>/<no>``.

_BRUNCH_ARTICLELIST_RE = re.compile(r"var\s+articleList\s*=\s*(\[.+?\])\s*;", re.DOTALL)


def discover_brunch(keyword: str, *, max_pages: int = 1, delay: float = 2.0) -> list[str]:
    out: list[str] = []
    for page in range(1, max_pages + 1):
        url = f"https://brunch.co.kr/keyword/{quote(keyword, safe='')}"
        if page > 1:
            url = f"{url}?type=time&start_doc={(page - 1) * 20}"
        resp = _safe_get(url, headers={**_HEADERS_BASE, "Accept-Language": "ko,en;q=0.5"})
        if resp is None:
            break
        m = _BRUNCH_ARTICLELIST_RE.search(resp.text)
        if not m:
            logger.debug("brunch %s: no articleList found", keyword)
            break
        try:
            data = json.loads(m.group(1))
        except json.JSONDecodeError:
            break
        page_urls: list[str] = []
        for entry in data:
            art = entry.get("article", entry) if isinstance(entry, dict) else {}
            no = art.get("no") or art.get("articleNo")
            user = art.get("userId")
            if no and user:
                page_urls.append(f"https://brunch.co.kr/@{user}/{no}")
        if not page_urls:
            break
        out.extend(page_urls)
        logger.debug("brunch %s p%d: %d urls", keyword, page, len(page_urls))
        time.sleep(delay)
    seen, dedup = set(), []
    for u in out:
        if u not in seen:
            seen.add(u)
            dedup.append(u)
    return dedup


# ─────────────────────────────────────────────────────────────────────────
# Naver — Korean web-search blog tab
# ─────────────────────────────────────────────────────────────────────────

_NAVER_BLOG_URL_RE = re.compile(
    r"https?://(?:m\.)?blog\.naver\.com/[A-Za-z0-9_\-]+/[0-9]{6,}",
    re.IGNORECASE,
)


def discover_naver(keyword: str, *, max_pages: int = 2, delay: float = 2.5) -> list[str]:
    out: list[str] = []
    for page in range(max_pages):
        start = page * 10 + 1
        url = (
            "https://search.naver.com/search.naver"
            f"?ssc=tab.blog.all&query={quote(keyword, safe='')}&start={start}"
        )
        resp = _safe_get(url, headers={**_HEADERS_BASE, "Accept-Language": "ko,en;q=0.5"})
        if resp is None:
            break
        page_urls = sorted(set(_NAVER_BLOG_URL_RE.findall(resp.text)))
        if not page_urls:
            break
        out.extend(page_urls)
        logger.debug("naver %s p%d: %d urls", keyword, page, len(page_urls))
        time.sleep(delay)
    seen, dedup = set(), []
    for u in out:
        n = normalise_url(u)
        if n not in seen:
            seen.add(n)
            dedup.append(n)
    return dedup


# ─────────────────────────────────────────────────────────────────────────
# Hatena — Japanese blog hosting + bookmark service
# ─────────────────────────────────────────────────────────────────────────
#
# https://search.hatena.ne.jp/keyword?q=<term>  is server-side rendered
# and returns hatenablog.com / hatenablog.jp entry URLs. We filter out the
# Hatena-official houseblogs (staff.hatenablog.com, blog.hatenablog.com).

_HATENA_BLOG_URL_RE = re.compile(
    r"https?://([\w\-]+)\.hatenablog\.(?:com|jp)/entry/[^\s\"'<>]+",
    re.IGNORECASE,
)
_HATENA_HOUSE_BLOGS = {"staff", "blog", "developer", "design", "support", "marketing"}


def discover_hatena(keyword: str, *, max_pages: int = 2, delay: float = 2.0) -> list[str]:
    out: list[str] = []
    for page in range(1, max_pages + 1):
        url = f"https://search.hatena.ne.jp/keyword?q={quote(keyword, safe='')}&page={page}"
        resp = _safe_get(url, headers={**_HEADERS_BASE, "Accept-Language": "ja,en;q=0.5"})
        if resp is None:
            break
        page_urls: list[str] = []
        for m in _HATENA_BLOG_URL_RE.finditer(resp.text):
            sub = m.group(1).lower()
            if sub in _HATENA_HOUSE_BLOGS:
                continue
            page_urls.append(m.group(0))
        page_urls = sorted(set(page_urls))
        if not page_urls:
            break
        out.extend(page_urls)
        logger.debug("hatena %s p%d: %d urls", keyword, page, len(page_urls))
        time.sleep(delay)
    seen, dedup = set(), []
    for u in out:
        if u not in seen:
            seen.add(u)
            dedup.append(u)
    return dedup


# ─────────────────────────────────────────────────────────────────────────
# Pantip — Thai forum (room + tag pages)
# ─────────────────────────────────────────────────────────────────────────
#
# Pantip's search API is now SPA-only, but the **room** and **tag** pages
# still server-render topic links (/topic/<id>). We broad-net the travel
# and movie rooms plus fandom-specific tags; the v2.3 filter takes care
# of relevance.

_PANTIP_TOPIC_RE = re.compile(r"/topic/(\d{6,})")

# Travel- and entertainment-heavy rooms most likely to contain set-jetting threads.
_PANTIP_TRAVEL_ROOMS = ["blueplanet"]  # only one that 200s reliably


def discover_pantip_room(room: str, *, max_pages: int = 1, delay: float = 2.0) -> list[str]:
    out: list[str] = []
    for page in range(1, max_pages + 1):
        path = f"/forum/{room}" if page == 1 else f"/forum/{room}/{page}"
        url = f"https://pantip.com{path}"
        resp = _safe_get(url, headers={**_HEADERS_BASE, "Accept-Language": "th,en;q=0.5"})
        if resp is None:
            break
        page_ids = sorted(set(_PANTIP_TOPIC_RE.findall(resp.text)))
        if not page_ids:
            break
        out.extend(f"https://pantip.com/topic/{tid}" for tid in page_ids)
        logger.debug("pantip room %s p%d: %d urls", room, page, len(page_ids))
        time.sleep(delay)
    seen, dedup = set(), []
    for u in out:
        if u not in seen:
            seen.add(u)
            dedup.append(u)
    return dedup


def discover_pantip_tag(tag: str, *, max_pages: int = 1, delay: float = 2.0) -> list[str]:
    out: list[str] = []
    for page in range(1, max_pages + 1):
        path = f"/tag/{quote(tag, safe='')}"
        if page > 1:
            path = f"{path}/{page}"
        url = f"https://pantip.com{path}"
        resp = _safe_get(url, headers={**_HEADERS_BASE, "Accept-Language": "th,en;q=0.5"})
        if resp is None:
            break
        page_ids = sorted(set(_PANTIP_TOPIC_RE.findall(resp.text)))
        if not page_ids:
            break
        out.extend(f"https://pantip.com/topic/{tid}" for tid in page_ids)
        logger.debug("pantip tag %s p%d: %d urls", tag, page, len(page_ids))
        time.sleep(delay)
    seen, dedup = set(), []
    for u in out:
        if u not in seen:
            seen.add(u)
            dedup.append(u)
    return dedup


# ─────────────────────────────────────────────────────────────────────────
# Orchestrator
# ─────────────────────────────────────────────────────────────────────────
#
# Two discovery modes:
#   (A) keyword-driven — search engines that accept compound queries
#       (Naver, Hatena). Combined ``fandom_native + pilgrimage_term``.
#   (B) tag-driven     — tag listing pages where each URL is a single
#       keyword (Brunch /keyword/X, Pantip /tag/X, Pantip /forum/X).
#       Compound queries return nothing; we scan one tag at a time and
#       rely on the v2.3 filter to enforce fandom relevance.

# (A) Compound-keyword search
_SEARCH_PLATFORMS_FOR_LANG: dict[str, list[tuple[str, callable]]] = {
    "ja": [("hatena", discover_hatena)],
    "ko": [("naver",  discover_naver)],
}

# (B) Tag-driven discovery — single-keyword tags per language
_BRUNCH_TRAVEL_TAGS = [
    "성지순례", "촬영지", "영국여행", "여행에세이",
    "해외여행", "런던여행", "스코틀랜드", "뉴질랜드여행",
    "더블린", "북아일랜드", "여행기", "유럽여행",
]
_PANTIP_TRAVEL_ROOMS = ["blueplanet"]
_PANTIP_GENERAL_TAGS = [
    "เที่ยวต่างประเทศ", "ตามรอย", "สถานที่ถ่ายทำ", "ทริปต่างประเทศ",
]


def discover_all_asian_direct(
    fandoms: list[str],
    *,
    lang_filter: list[str] | None = None,
    max_pages: int = 2,
    per_keyword_cap: int = 40,
) -> list[tuple[str, str, str]]:
    """
    Run every (platform × fandom × pilgrimage-term) combination and merge
    discovered URLs.

    Returns: [(url, fandom, language_iso), ...]
    """
    results: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    # ── (A) Compound-keyword search platforms (Naver, Hatena) ──────────
    languages = list(_SEARCH_PLATFORMS_FOR_LANG.keys())
    if lang_filter:
        languages = [l for l in languages if l in lang_filter]
    for lang in languages:
        terms = PILGRIMAGE_TERMS.get(lang, [])
        platforms = _SEARCH_PLATFORMS_FOR_LANG.get(lang, [])
        for fandom in fandoms:
            fandom_native = FANDOM_NATIVE.get(fandom, {}).get(lang)
            if not fandom_native:
                continue
            for term in terms:
                keyword = f"{fandom_native} {term}"
                for plat_name, discover_fn in platforms:
                    try:
                        urls = discover_fn(keyword, max_pages=max_pages)
                    except Exception as exc:
                        logger.warning("%s discovery failed for %r: %s",
                                       plat_name, keyword, exc)
                        urls = []
                    urls = urls[:per_keyword_cap]
                    added = 0
                    for u in urls:
                        if u not in seen:
                            seen.add(u)
                            results.append((u, fandom, lang))
                            added += 1
                    logger.info("  %-7s %-18s %-7s %r → %d new (%d total)",
                                plat_name, fandom, lang, keyword, added, len(urls))

    # ── (B) Tag-driven: Brunch ─────────────────────────────────────────
    if not lang_filter or "ko" in lang_filter:
        # Per-fandom name tags
        for fandom in fandoms:
            fandom_native = FANDOM_NATIVE.get(fandom, {}).get("ko")
            if not fandom_native:
                continue
            urls = discover_brunch(fandom_native, max_pages=max_pages)[:per_keyword_cap]
            added = 0
            for u in urls:
                if u not in seen:
                    seen.add(u)
                    results.append((u, fandom, "ko"))
                    added += 1
            logger.info("  brunch  %-18s ko      %r → %d new (%d total)",
                        fandom, fandom_native, added, len(urls))
        # Generic travel tags (no a priori fandom)
        for tag in _BRUNCH_TRAVEL_TAGS:
            urls = discover_brunch(tag, max_pages=max_pages)[:per_keyword_cap]
            added = 0
            for u in urls:
                if u not in seen:
                    seen.add(u)
                    results.append((u, None, "ko"))
                    added += 1
            logger.info("  brunch  tag                ko      %r → %d new (%d total)",
                        tag, added, len(urls))

    # ── (B) Tag-driven: Pantip ─────────────────────────────────────────
    if not lang_filter or "th" in lang_filter:
        for room in _PANTIP_TRAVEL_ROOMS:
            urls = discover_pantip_room(room, max_pages=max_pages)
            added = 0
            for u in urls:
                if u not in seen:
                    seen.add(u)
                    results.append((u, None, "th"))
                    added += 1
            logger.info("  pantip  room               th      %r → %d new (%d total)",
                        room, added, len(urls))
        for tag in _PANTIP_GENERAL_TAGS:
            urls = discover_pantip_tag(tag, max_pages=max_pages)
            added = 0
            for u in urls:
                if u not in seen:
                    seen.add(u)
                    results.append((u, None, "th"))
                    added += 1
            logger.info("  pantip  tag                th      %r → %d new (%d total)",
                        tag, added, len(urls))

    return results


if __name__ == "__main__":
    import sys
    from collections import Counter
    from urllib.parse import urlparse as _up

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    fandoms = sys.argv[1:] if len(sys.argv) > 1 else [
        "harry_potter", "sherlock", "game_of_thrones", "breaking_bad",
    ]
    cands = discover_all_asian_direct(fandoms, max_pages=1)
    print(f"\nTotal candidate URLs: {len(cands)}\n")
    print("By language:")
    for l, n in Counter(l for _, _, l in cands).most_common():
        print(f"  {l:8s} {n}")
    print("\nBy domain:")
    for d, n in Counter(_up(u).netloc.removeprefix("www.") for u, _, _ in cands).most_common():
        print(f"  {d:30s} {n}")
