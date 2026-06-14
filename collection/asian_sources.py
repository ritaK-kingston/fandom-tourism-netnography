"""
Asian site-specific adapters.

Three responsibilities:
  1. URL normalisation — many Asian platforms have a desktop-vs-mobile split;
     trafilatura works on the mobile variant for some (Naver) but not others
     (Xiaohongshu blocks both). This module canonicalises URLs.
  2. Extra discovery queries — high-yield Asian-platform searches the
     generic narrative_queries doesn't generate (e.g. seichi junrei +
     specific filming city + bridge phrase).
  3. Custom extraction shims — fall back to BeautifulSoup-based extractors
     for platforms where trafilatura's heuristics miss the body.

Used by narrative_harvester via opt-in helper calls.
"""

from __future__ import annotations

import logging
import re
import time
from urllib.parse import urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

from search_backends import SerperBackend, hl_gl_for

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_5 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) "
        "Version/16.5 Mobile/15E148 Safari/604.1"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ja,ko,zh-CN,zh-TW,th,en;q=0.5",
}

# ──────────────────────────────────────────────────────────────────────
# (1) URL normalisation
# ──────────────────────────────────────────────────────────────────────

def normalise_url(url: str) -> str:
    """Rewrite to the variant we can actually scrape."""
    parsed = urlparse(url)
    host = parsed.netloc.lower()

    # Naver Blog — desktop → mobile (m.) so plain HTML is served
    if host in ("blog.naver.com",):
        return urlunparse(parsed._replace(netloc="m.blog.naver.com"))

    # Xiaohongshu — only the explore page renders text
    if host in ("xiaohongshu.com", "www.xiaohongshu.com"):
        # If it's an /explore/ID path keep as-is; otherwise drop query/fragment
        return urlunparse(parsed._replace(query="", fragment=""))

    # Pantip topic pages — strip query params (referral noise)
    if host == "pantip.com" and parsed.path.startswith("/topic/"):
        return urlunparse(parsed._replace(query="", fragment=""))

    # Note.com — strip ?from=trk style query strings
    if host == "note.com":
        return urlunparse(parsed._replace(query="", fragment=""))

    # Douban Note — keep canonical
    if host in ("douban.com", "www.douban.com"):
        return urlunparse(parsed._replace(query="", fragment=""))

    return url


# ──────────────────────────────────────────────────────────────────────
# (2) Extra discovery queries for Asian platforms
# ──────────────────────────────────────────────────────────────────────
#
# Native vocabulary for filming-location pilgrimage / set-jet tourism:
#   ja  seichi junrei (聖地巡礼)  ・ rokechi (ロケ地)         ・ junrei (巡礼)
#   ko  seongji sunlye (성지순례) ・ chwallyeong-ji (촬영지)
#   zh  cháoshèng (朝圣 / 朝聖)    ・ qǔjǐngdì (取景地)        ・ dǎkǎ (打卡)
#   th  tamroi (ตามรอย)            ・ sathani thai-tham (สถานที่ถ่ายทำ)
#
# We combine these with each fandom's native name and a city/landmark
# anchor where applicable.

ASIAN_PLATFORMS: list[tuple[str, str]] = [
    ("note.com",            "ja"),
    ("hatenablog.com",      "ja"),
    ("ameblo.jp",           "ja"),
    ("blog.goo.ne.jp",      "ja"),
    ("blog.livedoor.jp",    "ja"),
    ("m.blog.naver.com",    "ko"),
    ("blog.naver.com",      "ko"),
    ("brunch.co.kr",        "ko"),
    ("tistory.com",         "ko"),
    ("douban.com",          "zh"),
    ("mafengwo.cn",         "zh"),
    ("xiaohongshu.com",     "zh"),
    ("zhihu.com",           "zh"),
    ("sina.com.cn",         "zh"),
    ("pixnet.net",          "zh-Hant"),
    ("pantip.com",          "th"),
    ("storylog.co",         "th"),
]

# Platform-specific deep-narrative templates: pilgrimage term + fandom native name
DEEP_TEMPLATES = {
    "ja": [
        '"聖地巡礼" "{fandom}"',
        '"ロケ地" "{fandom}" "感動"',
        '"見終わって" "{fandom}" "旅行"',
        '"ロス" "{fandom}" "ロケ地"',
    ],
    "ko": [
        '"성지순례" "{fandom}"',
        '"촬영지" "{fandom}" "다 보고"',
        '"종영 후" "{fandom}" "여행"',
    ],
    "zh": [
        '"朝圣" "{fandom}"',
        '"取景地" "{fandom}" "看完"',
        '"打卡" "{fandom}" "追剧"',
        '"游记" "{fandom}"',
    ],
    "zh-Hant": [
        '"朝聖" "{fandom}"',
        '"取景地" "{fandom}" "看完"',
        '"打卡" "{fandom}" "追劇"',
        '"遊記" "{fandom}"',
    ],
    "th": [
        '"ตามรอย" "{fandom}"',
        '"สถานที่ถ่ายทำ" "{fandom}" "ดูจบ"',
        '"ทริป" "{fandom}"',
    ],
}

# Fandom native names — duplicated minimally so this module is self-contained
FANDOM_NATIVE = {
    "harry_potter": {
        "ja": "ハリーポッター", "ko": "해리포터", "zh": "哈利波特",
        "zh-Hant": "哈利波特", "th": "แฮร์รี่ พอตเตอร์",
    },
    "game_of_thrones": {
        "ja": "ゲームオブスローンズ", "ko": "왕좌의 게임", "zh": "权力的游戏",
        "zh-Hant": "權力的遊戲", "th": "เกมออฟโธรนส์",
    },
    "breaking_bad": {
        "ja": "ブレイキングバッド", "ko": "브레이킹 배드", "zh": "绝命毒师",
        "zh-Hant": "絕命毒師", "th": "เบรคกิ้งแบด",
    },
    "sherlock": {
        "ja": "シャーロック", "ko": "셜록", "zh": "神探夏洛克",
        "zh-Hant": "新世紀福爾摩斯", "th": "เชอร์ล็อค",
    },
    "outlander": {
        "ja": "アウトランダー", "ko": "아웃랜더", "zh": "外乡人",
        "zh-Hant": "古戰場傳奇", "th": "เอาท์แลนเดอร์",
    },
    "lord_of_the_rings": {
        "ja": "ロードオブザリング", "ko": "반지의 제왕", "zh": "指环王",
        "zh-Hant": "魔戒", "th": "เดอะลอร์ดออฟเดอะริงส์",
    },
    "bridgerton": {
        "ja": "ブリジャートン", "ko": "브리저튼", "zh": "布里奇顿",
        "zh-Hant": "柏捷頓家族", "th": "บริดเจอร์ตัน",
    },
    "the_crown": {
        "ja": "ザ・クラウン", "ko": "더 크라운", "zh": "王冠",
        "zh-Hant": "王冠", "th": "เดอะคราวน์",
    },
    "twilight": {
        "ja": "トワイライト", "ko": "트와일라잇", "zh": "暮光之城",
        "zh-Hant": "暮光之城", "th": "ทไวไลท์",
    },
    "money_heist": {
        "ja": "ペーパーハウス", "ko": "종이의 집", "zh": "纸钞屋",
        "zh-Hant": "紙房子", "th": "ทรชนคนปล้นโลก",
    },
    "your_name": {
        "ja": "君の名は", "ko": "너의 이름은", "zh": "你的名字",
        "zh-Hant": "你的名字", "th": "หลับตาฝัน ถึงชื่อเธอ",
    },
    "slam_dunk": {
        "ja": "スラムダンク", "ko": "슬램덩크", "zh": "灌篮高手",
        "zh-Hant": "灌籃高手", "th": "สแลมดังก์",
    },
}


def generate_asian_platform_queries(fandoms: list[str]) -> list[tuple[str, str, str]]:
    """
    Cross product:
        Asian platform × fandom × deep-narrative template
    Returns list of (query, fandom, language) tuples.
    """
    out: list[tuple[str, str, str]] = []
    for domain, lang in ASIAN_PLATFORMS:
        templates = DEEP_TEMPLATES.get(lang, [])
        for fandom in fandoms:
            term = FANDOM_NATIVE.get(fandom, {}).get(lang)
            if not term:
                continue
            for tpl in templates:
                q = f"site:{domain} {tpl.format(fandom=term)}"
                out.append((q, fandom, lang))
    return out


def discover_asian_platform_urls(backend: SerperBackend, fandoms: list[str], max_per_query: int = 10) -> list[tuple[str, str, str]]:
    """Run the Asian-platform queries and return (url, fandom, language) tuples."""
    queries = generate_asian_platform_queries(fandoms)
    results: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for q, fandom, lang in queries:
        hl, gl = hl_gl_for(lang)
        urls = backend.search(q, num_results=max_per_query, hl=hl, gl=gl)
        for u in urls:
            u_norm = normalise_url(u)
            if u_norm not in seen:
                seen.add(u_norm)
                results.append((u_norm, fandom, lang))
        time.sleep(2.0)
    return results


# ──────────────────────────────────────────────────────────────────────
# (3) Custom extractors for platforms where trafilatura misses content
# ──────────────────────────────────────────────────────────────────────

# Naver-mobile chrome lines that confuse downstream NLLB translation when
# they recur dozens of times. Regex-style fragments stripped from extracted text.
_NAVER_CHROME_PATTERNS = [
    r"이웃추가",                  # "add neighbour"
    r"본문\s*기타\s*기능",         # "main / other functions"
    r"본문\s*폰트\s*크기",         # "main font size"
    r"URL\s*복사",                # "copy URL"
    r"신고하기",                  # "report"
    r"공유하기",                  # "share"
    r"네이버\s*클라우드\s*저장",    # "save to Naver cloud"
    r"내\s*컴퓨터\s*저장",         # "save to my computer"
    r"카카오스토리",                # "kakao story"
    r"카카오톡",                   # "kakao talk"
    r"인스타그램",                  # "instagram"
    r"페이스북",                   # "facebook"
    r"트위터",                    # "twitter"
    r"폰트\s*크기\s*(작게|크게)\s*보기",
    r"^\s*\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.\s*\d{1,2}:\d{2}\s*$",  # date stamp
]


def clean_naver_chrome(text: str) -> str:
    """
    Strip Naver mobile-blog navigation chrome and deduplicate adjacent
    identical lines. Idempotent. Cheap enough to run on every Naver extract.
    """
    # Drop chrome on a per-line basis
    cleaned_lines: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        is_chrome = False
        for pat in _NAVER_CHROME_PATTERNS:
            if re.search(pat, line):
                # If the line is essentially chrome (mostly nav fragments),
                # drop it. Heuristic: chrome match covers ≥40% of the line.
                m = re.search(pat, line)
                if m and (len(line) < 80 or len(m.group(0)) / max(1, len(line)) > 0.2):
                    is_chrome = True
                    break
        if is_chrome:
            continue
        # Strip inline chrome words but keep the line if it has substantial body
        for pat in _NAVER_CHROME_PATTERNS:
            line = re.sub(pat, " ", line)
        line = re.sub(r"\s{2,}", " ", line).strip()
        if line:
            cleaned_lines.append(line)

    # Deduplicate consecutive identical / near-identical lines (a Naver quirk)
    deduped: list[str] = []
    prev: str = ""
    for line in cleaned_lines:
        if line == prev:
            continue
        # Catch the "title repeated 4 times" pattern: drop if it matches the
        # immediately preceding line at >= 90% of its length.
        if prev and (line in prev or prev in line) and min(len(line), len(prev)) > 20:
            continue
        deduped.append(line)
        prev = line

    return "\n\n".join(deduped)


def extract_naver_blog(url: str, timeout: int = 30) -> dict | None:
    """Naver Blog mobile-page extractor (m.blog.naver.com)."""
    try:
        url = normalise_url(url)
        resp = requests.get(url, headers=_HEADERS, timeout=timeout)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
    except Exception as exc:
        logger.debug("Naver fetch %s: %s", url, exc)
        return None

    title = ""
    title_el = soup.select_one("h3.se_textarea, .se_title_text, .htitle, .pcol1") or soup.find("title")
    if title_el:
        title = title_el.get_text(strip=True)

    body_el = soup.select_one("div.se-main-container, div#postViewArea, div.post_ct, div.post-view")
    if body_el is None:
        return None
    paragraphs = [p.get_text(" ", strip=True) for p in body_el.select("p, div, span") if p.get_text(strip=True)]
    text = "\n\n".join(p for p in paragraphs if len(p) > 15)
    text = clean_naver_chrome(text)
    if not text or len(text.split()) < 100:
        return None

    parsed = urlparse(url)
    return {
        "url": url,
        "domain": parsed.netloc.removeprefix("www."),
        "title": title,
        "author": "",
        "date": "",
        "text": text,
    }


def extract_pantip(url: str, timeout: int = 30) -> dict | None:
    """Pantip topic-page extractor."""
    try:
        url = normalise_url(url)
        resp = requests.get(url, headers=_HEADERS, timeout=timeout)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
    except Exception as exc:
        logger.debug("Pantip fetch %s: %s", url, exc)
        return None

    title_el = soup.select_one("h2.display-post-title, .display-post-title") or soup.find("title")
    title = title_el.get_text(strip=True) if title_el else ""

    body_el = soup.select_one("div.display-post-story, .display-post-message")
    if body_el is None:
        return None
    text = body_el.get_text("\n", strip=True)
    if not text or len(text.split()) < 100:
        return None

    parsed = urlparse(url)
    return {
        "url": url,
        "domain": parsed.netloc.removeprefix("www."),
        "title": title,
        "author": "",
        "date": "",
        "text": text,
    }


def extract_with_custom_handler(url: str, timeout: int = 30) -> dict | None:
    """Dispatch table — returns None if no custom handler matches."""
    host = urlparse(url).netloc.lower()
    if "naver.com" in host:
        return extract_naver_blog(url, timeout)
    if "pantip.com" in host:
        return extract_pantip(url, timeout)
    return None
