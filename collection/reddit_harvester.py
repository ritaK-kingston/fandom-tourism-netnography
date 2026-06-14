"""Reddit fan-pilgrimage harvester (Reddit API → v2.3 filter).

Discovers candidate self-posts with per-subreddit and site-wide searches, pulls
each post's `selftext`, prepends the title (so fandom/place detection sees it),
then runs the same `filters.evaluate` gauntlet used by every other source.
Accepts append to output/accepted/posts_reddit.jsonl.

ACCESS NOTE (important):
  Reddit's anonymous `*.json` endpoints now return HTTP 403 block pages from
  most datacenter/cloud and many residential IPs, so this harvester defaults to
  authenticated access via OAuth2 *application-only* (client_credentials) tokens.
  Register a free "script" app at https://www.reddit.com/prefs/apps (takes ~2
  minutes), then export:

      export REDDIT_CLIENT_ID=your_client_id
      export REDDIT_CLIENT_SECRET=your_client_secret

  With those set we authenticate against oauth.reddit.com (no rate-limit/403
  problems). Without them we fall back to anonymous www.reddit.com/*.json and
  emit a clear warning — that path will likely 403 until credentials are added.

Usage:
    python3 reddit_harvester.py                 # all fandoms
    python3 reddit_harvester.py --fandom sherlock --verbose

Notes:
  * Self-posts only — link posts have no narrative body to evaluate.
  * `--delay` seconds between every request, with exponential backoff on 429/503.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
import yaml

import filters

logger = logging.getLogger("reddit_harvester")

# A unique, honest User-Agent is mandatory — Reddit blocks generic/browser UAs.
_UA = "macos:narrative-pipeline-research:0.1 (academic fan-tourism netnography corpus)"
_HEADERS = {"User-Agent": _UA, "Accept": "application/json"}

# Populated by maybe_authenticate(): when set, requests route through
# oauth.reddit.com with a bearer token instead of anonymous www.reddit.com.
_OAUTH_TOKEN: str | None = None
_API_HOST = "https://www.reddit.com"


def maybe_authenticate(delay: float) -> bool:
    """Obtain an application-only OAuth token if creds are in the environment.

    Returns True if authenticated (subsequent requests use oauth.reddit.com).
    """
    global _OAUTH_TOKEN, _API_HOST
    cid = os.environ.get("REDDIT_CLIENT_ID", "").strip()
    secret = os.environ.get("REDDIT_CLIENT_SECRET", "").strip()
    if not (cid and secret):
        logger.warning("No REDDIT_CLIENT_ID/SECRET in env — falling back to "
                       "anonymous *.json (will likely 403). See module docstring.")
        return False
    try:
        resp = requests.post(
            "https://www.reddit.com/api/v1/access_token",
            auth=(cid, secret),
            data={"grant_type": "client_credentials"},
            headers={"User-Agent": _UA},
            timeout=30,
        )
        resp.raise_for_status()
        _OAUTH_TOKEN = resp.json()["access_token"]
        _API_HOST = "https://oauth.reddit.com"
        _HEADERS["Authorization"] = f"bearer {_OAUTH_TOKEN}"
        logger.info("Authenticated with Reddit OAuth (application-only).")
        time.sleep(delay)
        return True
    except Exception as exc:
        logger.error("Reddit OAuth failed (%s) — falling back to anonymous.", exc)
        return False


# (subreddit | None for site-wide, query, fandom_key)
# Queries lead with the fan-tourism destinations the paper cares about and
# bias toward first-person trip phrasing. Site-wide searches (subreddit=None)
# widen the net beyond the fandom subs into r/travel-style trip reports.
QUERIES: list[tuple[str | None, str, str]] = [
    # ── Sherlock ──────────────────────────────────────────────────────
    ("Sherlock", "filming locations visited", "sherlock"),
    ("Sherlock", "baker street trip london", "sherlock"),
    ("Sherlock", "cardiff filming location visit", "sherlock"),
    ("SherlockHolmes", "london locations pilgrimage", "sherlock"),
    (None, "sherlock bbc filming locations visited london", "sherlock"),
    (None, "speedy's cafe north gower street sherlock visit", "sherlock"),
    # ── Harry Potter ──────────────────────────────────────────────────
    ("harrypotter", "studio tour leavesden trip report", "harry_potter"),
    ("harrypotter", "glenfinnan viaduct hogwarts express visit", "harry_potter"),
    ("harrypotter", "alnwick castle filming location trip", "harry_potter"),
    ("HarryPotter", "filming locations i visited", "harry_potter"),
    (None, "harry potter filming locations trip oxford lacock", "harry_potter"),
    (None, "wizarding world universal trip as a fan", "harry_potter"),
    # ── Breaking Bad ──────────────────────────────────────────────────
    ("breakingbad", "albuquerque filming locations tour", "breaking_bad"),
    ("breakingbad", "visited albuquerque breaking bad trip", "breaking_bad"),
    ("breakingbad", "los pollos hermanos twisters visit", "breaking_bad"),
    (None, "breaking bad filming locations albuquerque i visited", "breaking_bad"),
    # ── Game of Thrones ───────────────────────────────────────────────
    ("gameofthrones", "dubrovnik filming locations trip", "game_of_thrones"),
    ("gameofthrones", "northern ireland filming locations visit", "game_of_thrones"),
    ("gameofthrones", "iceland filming locations trip", "game_of_thrones"),
    ("gameofthrones", "dark hedges ballintoy visited", "game_of_thrones"),
    (None, "game of thrones filming locations trip dubrovnik croatia", "game_of_thrones"),
]


def canonical(url: str) -> str:
    s = urlsplit(url)
    host = s.netloc.lower().removeprefix("www.").removeprefix("m.").removeprefix("old.")
    return f"{s.scheme.lower()}://{host}{s.path.rstrip('/')}"


def _get_json(url: str, params: dict | None, delay: float, max_retries: int = 4) -> dict | list | None:
    """GET a Reddit JSON endpoint with polite pacing + backoff on 429/503."""
    backoff = delay
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, headers=_HEADERS, params=params, timeout=30)
        except Exception as exc:
            logger.debug("request error %s: %s", url, exc)
            time.sleep(backoff)
            backoff *= 2
            continue
        if resp.status_code == 200:
            time.sleep(delay)
            try:
                return resp.json()
            except ValueError:
                return None
        if resp.status_code in (429, 503):
            logger.warning("rate-limited (%d); backing off %.1fs", resp.status_code, backoff)
            time.sleep(backoff)
            backoff *= 2
            continue
        logger.debug("HTTP %d for %s", resp.status_code, url)
        return None
    return None


def search(subreddit: str | None, query: str, limit: int, delay: float) -> list[dict]:
    """Return a list of post 'data' dicts for a search query."""
    # oauth.reddit.com uses path without the .json suffix; anonymous needs it.
    suffix = "" if _OAUTH_TOKEN else ".json"
    if subreddit:
        url = f"{_API_HOST}/r/{subreddit}/search{suffix}"
        params = {"q": query, "restrict_sr": "on", "sort": "relevance",
                  "t": "all", "limit": limit, "raw_json": 1}
    else:
        url = f"{_API_HOST}/search{suffix}"
        params = {"q": query, "sort": "relevance", "t": "all",
                  "limit": limit, "raw_json": 1}
    data = _get_json(url, params, delay)
    if not isinstance(data, dict):
        return []
    children = data.get("data", {}).get("children", [])
    return [c["data"] for c in children if isinstance(c, dict) and "data" in c]


def fetch_post(permalink: str, delay: float) -> dict | None:
    """Fetch a single self-post via the comments endpoint; return article dict."""
    base = f"{_API_HOST}{permalink}".rstrip("/")
    url = base if _OAUTH_TOKEN else base + ".json"
    data = _get_json(url, {"raw_json": 1}, delay)
    if not isinstance(data, list) or not data:
        return None
    try:
        post = data[0]["data"]["children"][0]["data"]
    except (KeyError, IndexError, TypeError):
        return None
    selftext = (post.get("selftext") or "").strip()
    if not selftext:
        return None
    title = (post.get("title") or "").strip()
    # Prepend the title so fandom/place/visit detection sees it as narrative.
    text = f"{title}\n\n{selftext}" if title else selftext
    full_url = f"https://www.reddit.com{post.get('permalink', permalink)}"
    return {
        "url": full_url,
        "domain": "reddit.com",
        "title": title,
        "author": (post.get("author") or "").strip(),
        "date": str(post.get("created_utc") or ""),
        "text": text,
        "subreddit": post.get("subreddit"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--output", default="output/accepted/posts_reddit.jsonl")
    parser.add_argument("--rejected", default="output/rejected/posts_reddit.jsonl")
    parser.add_argument("--fandom", default=None, help="Restrict to one fandom key.")
    parser.add_argument("--search-limit", type=int, default=50,
                        help="Results per search query (Reddit caps at 100).")
    parser.add_argument("--delay", type=float, default=2.5,
                        help="Seconds between Reddit requests (politeness).")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr)],
    )

    cfg = yaml.safe_load(Path(args.config).read_text())
    fcfg = cfg["filtering"]

    maybe_authenticate(args.delay)

    out_path = Path(args.output)
    rej_path = Path(args.rejected)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rej_path.parent.mkdir(parents=True, exist_ok=True)

    # Resume: load already-accepted canonical URLs.
    seen: set[str] = set()
    if out_path.exists():
        for line in out_path.read_text().splitlines():
            if line.strip():
                seen.add(canonical(json.loads(line)["url"]))
    logger.info("Resuming with %d existing Reddit accepts", len(seen))

    queries = [q for q in QUERIES if (args.fandom is None or q[2] == args.fandom)]

    # 1) Discover candidate permalinks (dedupe across queries).
    candidates: dict[str, str] = {}   # permalink -> fandom_hint
    for sub, query, fandom in queries:
        posts = search(sub, query, args.search_limit, args.delay)
        new = 0
        for p in posts:
            if p.get("is_self") is False:
                continue
            permalink = p.get("permalink")
            if not permalink:
                continue
            c = canonical(f"https://www.reddit.com{permalink}")
            if c in seen or permalink in candidates:
                continue
            candidates[permalink] = fandom
            new += 1
        logger.info("[%-14s] %-45s → %d posts (%d new)",
                    sub or "site-wide", query[:45], len(posts), new)

    logger.info("Unique new candidate posts: %d", len(candidates))

    # 2) Fetch + filter each candidate.
    n_acc = n_rej = 0
    with open(out_path, "a", encoding="utf-8") as fa, open(rej_path, "a", encoding="utf-8") as fr:
        for i, (permalink, fandom) in enumerate(candidates.items(), 1):
            art = fetch_post(permalink, args.delay)
            if not art:
                continue
            verdict = filters.evaluate(art, fandom, fcfg)
            if verdict.get("accepted"):
                verdict["provenance"] = "v2.3_reddit"
                verdict["source"] = "reddit"
                verdict["fandom_hint"] = fandom
                fa.write(json.dumps(verdict, ensure_ascii=False) + "\n"); fa.flush()
                n_acc += 1
                logger.info("[%d/%d] ACCEPT r/%s %s [%s] %dw",
                            i, len(candidates), art.get("subreddit"), art["url"][:48],
                            verdict.get("detected_fandom"), verdict.get("word_count") or 0)
            else:
                fr.write(json.dumps({"url": art["url"], "fandom_hint": fandom,
                                     "reject_reason": verdict.get("reject_reason"),
                                     "stage_verdicts": verdict.get("stage_verdicts")},
                                    ensure_ascii=False) + "\n")
                n_rej += 1

    logger.info("Reddit harvest done: +%d accepts, %d rejects", n_acc, n_rej)


if __name__ == "__main__":
    main()
