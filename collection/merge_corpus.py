#!/usr/bin/env python3
"""
Merge the v2.1 refiltered reference set with the v2.3 wide-harvest output
into a single de-duplicated accepted corpus.

Inputs:
  output/accepted/posts.jsonl                       (v2.3 wide harvest)
  output/accepted/posts_refiltered.jsonl            (v2.1 refilter set)
  output/accepted/posts_refiltered_translated.jsonl (v2.1 set, retranslated with 3.3B)
  output/accepted/posts_translated.jsonl            (v2.3 set, translated with 3.3B)

Output:
  output/accepted/posts_merged.jsonl                (union, deduped on canonical URL)
  output/accepted/posts_merged_translated.jsonl    (same union, with text_en)

URL canonicalisation: strip query strings & trailing slash, lowercase scheme/host.
"""
from __future__ import annotations

import json
import re
from collections import OrderedDict
from pathlib import Path
from urllib.parse import urlsplit, parse_qs


def canonical(url: str) -> str:
    s = urlsplit(url)
    host = s.netloc.lower().removeprefix("www.").removeprefix("m.")
    path = re.sub(r"/+$", "", s.path)
    # For YouTube watch URLs the `v=` query parameter is the actual identifier
    # — without it everything collapses to `youtube.com/watch`. Retain it.
    if host == "youtube.com" and path == "/watch":
        vid = (parse_qs(s.query).get("v") or [""])[0]
        if vid:
            return f"https://youtube.com/watch?v={vid}"
    return f"{s.scheme.lower()}://{host}{path}"


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


# URLs manually disqualified post-merge (translation quality / fan-gossip / etc.)
MANUAL_BLOCKLIST = {
    "http://topicstock.pantip.com/chalermthai/topicstock/2012/01/A11538589/A11538589.html",
    # Spot-check showed these loose-mode accepts are essays ABOUT the show, not travel
    "https://medium.com/bingeable/the-breaking-bad-awards-806d7fd7cff6",
    "https://medium.com/@sean_platt/narrative-alchemy-in-breaking-bad-turning-antiheroes-into-television-gold-0959027fb68c",
    "https://voxfeminabooks.substack.com/p/a-reading-guide-to-the-outlander",
    # Loose-mode banjuk2: after chrome-cleaning, the text is only 426w of bullet-point
    # itinerary planning, not a narrative essay. Strict v2.3 (post-expanded-FP) gives
    # us 24 high-quality Korean accepts so this borderline entry is no longer needed.
    "https://m.blog.naver.com/PostView.nhn?isHttpsRedirect=true&blogId=banjuk2&logNo=221375843742&categoryNo=16&proxyReferer=",
    # ── Removed on manual review against the paper's §4.2 inclusion criteria
    #    (i) first-person visitor narrative; (ii) personal narration, not
    #    commercial promotion; (iii) identifiable fan, purposeful post-termination
    #    visit (not incidental tourism). 38 → 34 corpus.
    # Fails (i)+(ii): official destination-marketing page, third-person/promotional.
    "https://www.visitalbuquerque.org/about-abq/film-tourism/breaking-bad/",
    # Fails (iii): author is not a fan ("is it bad to say I haven't seen [GoT]?");
    #              Dark Hedges was an incidental coach-tour photo stop.
    "https://takemetotheworld.com/dark-hedges-northern-ireland/",
    # Fails (iii)+(i): generic London travel-guide vlog; Sherlock museum is one
    #              incidental stop among many, not a purposeful fan pilgrimage.
    "https://www.youtube.com/watch?v=FjGY-hcKYo0",
    # Fails (ii): primary purpose is restaurant/tapas recommendations; the GoT
    #              filming location is only the hook, not personal fan narration.
    "https://m.blog.naver.com/cherry_chaerry/224022859476",
}


def main():
    out_dir = Path("output/accepted")

    v23_posts        = load(out_dir / "posts.jsonl")
    v23_translated   = load(out_dir / "posts_translated.jsonl")
    v21_posts        = load(out_dir / "posts_refiltered.jsonl")
    v21_translated   = load(out_dir / "posts_refiltered_translated.jsonl")
    loose_posts      = load(out_dir / "posts_loose.jsonl")
    # Option #4: direct Asian-platform harvest, expanded-FP refilter
    asian_direct_posts      = load(out_dir / "posts_asian_refiltered.jsonl")
    asian_direct_translated = load(out_dir / "posts_asian_refiltered_translated.jsonl")
    # Option #5: YouTube transcript harvest
    youtube_posts      = load(out_dir / "posts_youtube.jsonl")
    youtube_translated = load(out_dir / "posts_youtube_translated.jsonl")
    # Follow-up: targeted Sherlock blog re-harvest
    sherlock_posts     = load(out_dir / "posts_sherlock.jsonl")
    sherlock_translated = load(out_dir / "posts_sherlock_translated.jsonl")
    # Follow-up: Reddit trip-report harvest (key-free, English)
    reddit_posts       = load(out_dir / "posts_reddit.jsonl")
    reddit_translated  = load(out_dir / "posts_reddit_translated.jsonl")
    # Follow-up: targeted multi-fandom destination-led blog harvest
    targeted_posts     = load(out_dir / "posts_targeted.jsonl")
    targeted_translated = load(out_dir / "posts_targeted_translated.jsonl")

    blocked_canon = {canonical(u) for u in MANUAL_BLOCKLIST}
    v23_posts            = [p for p in v23_posts            if canonical(p["url"]) not in blocked_canon]
    v23_translated       = [p for p in v23_translated       if canonical(p["url"]) not in blocked_canon]
    loose_posts          = [p for p in loose_posts          if canonical(p["url"]) not in blocked_canon]
    asian_direct_posts   = [p for p in asian_direct_posts   if canonical(p["url"]) not in blocked_canon]
    youtube_posts        = [p for p in youtube_posts        if canonical(p["url"]) not in blocked_canon]
    sherlock_posts       = [p for p in sherlock_posts       if canonical(p["url"]) not in blocked_canon]
    reddit_posts         = [p for p in reddit_posts         if canonical(p["url"]) not in blocked_canon]
    targeted_posts       = [p for p in targeted_posts       if canonical(p["url"]) not in blocked_canon]

    # Loose-mode accepts have no `text_en` yet — mark them so the next merge
    # iteration knows they need a translation pass before NLP coding.
    for p in loose_posts:
        p.setdefault("text_en", p.get("text", ""))
        p.setdefault("translated", False)
        p["provenance"] = "v2.3_loose_refilter"
    for p in asian_direct_posts:
        p.setdefault("text_en", p.get("text", ""))
        p.setdefault("translated", False)
        p["provenance"] = "v2.3_asian_direct_expanded_fp"
    for p in youtube_posts:
        p.setdefault("text_en", p.get("text", ""))
        p.setdefault("translated", False)
        # Mark whether the transcript came from captions or Whisper for analysis.
        cap = p.get("caption_source", "?")
        p["provenance"] = f"v2.3_youtube_{cap}"
    for p in sherlock_posts:
        p.setdefault("text_en", p.get("text", ""))
        p.setdefault("translated", False)
        p["provenance"] = "v2.3_sherlock_targeted"
    for p in reddit_posts:
        p.setdefault("text_en", p.get("text", ""))
        p.setdefault("translated", False)
        p["provenance"] = "v2.3_reddit"
    for p in targeted_posts:
        p.setdefault("text_en", p.get("text", ""))
        p.setdefault("translated", False)
        p["provenance"] = "v2.3_targeted"

    print(f"Inputs:")
    print(f"  v2.3 accepted   : {len(v23_posts):>3}  ({out_dir / 'posts.jsonl'})")
    print(f"  v2.3 translated : {len(v23_translated):>3}  ({out_dir / 'posts_translated.jsonl'})")
    print(f"  v2.1 refilter   : {len(v21_posts):>3}  ({out_dir / 'posts_refiltered.jsonl'})")
    print(f"  v2.1 translated : {len(v21_translated):>3}  ({out_dir / 'posts_refiltered_translated.jsonl'})")
    print(f"  youtube         : {len(youtube_posts):>3}  ({out_dir / 'posts_youtube.jsonl'})")
    print(f"  youtube tr      : {len(youtube_translated):>3}  ({out_dir / 'posts_youtube_translated.jsonl'})")

    # Build translation lookups
    v23_tr_by_url = {canonical(p["url"]): p for p in v23_translated}
    v21_tr_by_url = {canonical(p["url"]): p for p in v21_translated}
    asian_tr_by_url = {canonical(p["url"]): p for p in asian_direct_translated}
    youtube_tr_by_url = {canonical(p["url"]): p for p in youtube_translated}
    sherlock_tr_by_url = {canonical(p["url"]): p for p in sherlock_translated}
    reddit_tr_by_url = {canonical(p["url"]): p for p in reddit_translated}
    targeted_tr_by_url = {canonical(p["url"]): p for p in targeted_translated}

    # Merge with v2.3 first, then v2.1; track provenance
    merged: OrderedDict[str, dict] = OrderedDict()

    for p in v23_posts:
        c = canonical(p["url"])
        if c not in merged:
            tr = v23_tr_by_url.get(c)
            p_out = {**p}
            if tr is not None:
                p_out["text_en"]    = tr.get("text_en") or p_out.get("text_en") or p_out.get("text", "")
                p_out["translated"] = tr.get("translated", p_out.get("translated", False))
            else:
                p_out.setdefault("text_en", p_out.get("text", ""))
                p_out.setdefault("translated", False)
            p_out["provenance"] = "v2.3_wide_harvest"
            merged[c] = p_out

    for p in v21_posts:
        c = canonical(p["url"])
        if c not in merged:
            tr = v21_tr_by_url.get(c) or v23_tr_by_url.get(c)
            p_out = {**p}
            if tr is not None:
                p_out["text_en"]    = tr.get("text_en") or p_out.get("text_en") or p_out.get("text", "")
                p_out["translated"] = tr.get("translated", p_out.get("translated", False))
            else:
                p_out.setdefault("text_en", p_out.get("text", ""))
                p_out.setdefault("translated", False)
            p_out["provenance"] = "v2.1_refilter"
            merged[c] = p_out

    # Loose-mode accepts (lowest precision tier, but already manually screened)
    for p in loose_posts:
        c = canonical(p["url"])
        if c not in merged:
            merged[c] = p

    # Option #4: Asian-direct + expanded-FP refilter accepts
    for p in asian_direct_posts:
        c = canonical(p["url"])
        if c in merged:
            continue
        tr = asian_tr_by_url.get(c)
        p_out = {**p}
        if tr is not None:
            p_out["text_en"]    = tr.get("text_en") or p_out.get("text_en") or p_out.get("text", "")
            p_out["translated"] = tr.get("translated", p_out.get("translated", False))
        else:
            p_out.setdefault("text_en", p_out.get("text", ""))
            p_out.setdefault("translated", False)
        merged[c] = p_out

    # Option #5: YouTube transcript accepts
    for p in youtube_posts:
        c = canonical(p["url"])
        if c in merged:
            continue
        tr = youtube_tr_by_url.get(c)
        p_out = {**p}
        if tr is not None:
            p_out["text_en"]    = tr.get("text_en") or p_out.get("text_en") or p_out.get("text", "")
            p_out["translated"] = tr.get("translated", p_out.get("translated", False))
        else:
            p_out.setdefault("text_en", p_out.get("text", ""))
            p_out.setdefault("translated", False)
        merged[c] = p_out

    # Follow-up: targeted Sherlock blog re-harvest accepts
    for p in sherlock_posts:
        c = canonical(p["url"])
        if c in merged:
            continue
        tr = sherlock_tr_by_url.get(c)
        p_out = {**p}
        if tr is not None:
            p_out["text_en"]    = tr.get("text_en") or p_out.get("text_en") or p_out.get("text", "")
            p_out["translated"] = tr.get("translated", p_out.get("translated", False))
        else:
            p_out.setdefault("text_en", p_out.get("text", ""))
            p_out.setdefault("translated", False)
        merged[c] = p_out

    # Follow-up: Reddit trip-report accepts (English, key-free)
    for p in reddit_posts:
        c = canonical(p["url"])
        if c in merged:
            continue
        tr = reddit_tr_by_url.get(c)
        p_out = {**p}
        if tr is not None:
            p_out["text_en"]    = tr.get("text_en") or p_out.get("text_en") or p_out.get("text", "")
            p_out["translated"] = tr.get("translated", p_out.get("translated", False))
        else:
            p_out.setdefault("text_en", p_out.get("text", ""))
            p_out.setdefault("translated", False)
        merged[c] = p_out

    # Follow-up: targeted destination-led blog accepts
    for p in targeted_posts:
        c = canonical(p["url"])
        if c in merged:
            continue
        tr = targeted_tr_by_url.get(c)
        p_out = {**p}
        if tr is not None:
            p_out["text_en"]    = tr.get("text_en") or p_out.get("text_en") or p_out.get("text", "")
            p_out["translated"] = tr.get("translated", p_out.get("translated", False))
        else:
            p_out.setdefault("text_en", p_out.get("text", ""))
            p_out.setdefault("translated", False)
        merged[c] = p_out

    # ── Re-translation override (highest priority) ──────────────────────
    # retranslate_flagged.py writes better text_en for posts whose MT was
    # degenerate/hallucinated. Apply last so it wins over per-source files.
    override = load(out_dir / "posts_retranslated_override.jsonl")
    n_override = 0
    ov_by_url = {canonical(p["url"]): p for p in override}
    for c, ov in ov_by_url.items():
        if c in merged and ov.get("text_en"):
            merged[c]["text_en"] = ov["text_en"]
            merged[c]["translated"] = True
            merged[c]["retranslated_with"] = ov.get("retranslated_with", "override")
            n_override += 1
    if n_override:
        print(f"  applied {n_override} re-translation overrides")

    PAPER_FANDOMS = {
        "sherlock", "harry_potter", "breaking_bad", "game_of_thrones",
    }
    all_posts = list(merged.values())
    posts_out = [p for p in all_posts
                 if (p.get("detected_fandom") or p.get("fandom_hint") or "?") in PAPER_FANDOMS]
    n_dropped = len(all_posts) - len(posts_out)
    if n_dropped:
        print(f"  filtered to paper fandoms: kept {len(posts_out)}, dropped {n_dropped}")
    print(f"\nMerged unique posts: {len(posts_out)}")
    for p in posts_out:
        flag = "v2.3+v2.1" if any(canonical(q["url"]) == canonical(p["url"]) for q in v21_posts) and \
                              any(canonical(q["url"]) == canonical(p["url"]) for q in v23_posts) else p["provenance"]
        print(f"  [{p.get('language')}] [{p.get('detected_fandom') or '?':<18}] {p.get('word_count'):>5,}w  "
              f"{p.get('domain'):<32}  [{flag}]")

    merged_path     = out_dir / "posts_merged.jsonl"
    merged_tr_path  = out_dir / "posts_merged_translated.jsonl"
    with open(merged_path, "w") as f:
        for p in posts_out:
            f.write(json.dumps({k: v for k, v in p.items() if k != "text_en"}, ensure_ascii=False) + "\n")
    with open(merged_tr_path, "w") as f:
        for p in posts_out:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"\n  ✓ wrote {merged_path}")
    print(f"  ✓ wrote {merged_tr_path}")


if __name__ == "__main__":
    main()
