#!/usr/bin/env python3
"""
Re-fetch URLs that were rejected for *loosening-relevant* reasons and apply
a relaxed filter. This recovers genuine narratives that just barely missed
the strict v2.3 thresholds without re-doing the search step.

Loosened thresholds (vs the strict canonical filter):
  min_word_count          600 → 400
  min_place_visit_windows 2   → 1
  min_fandom_mentions     5   → 3
  min_first_person_ratio  0.020 → 0.015

Belt-and-suspenders to keep precision:
  - Stage 4 anti-patterns remain UNCHANGED (still excludes travel-guide,
    review-site, blocked domains)
  - We additionally require a first-person pronoun within 200 chars of a
    real-world fan-place mention, ensuring the writer-as-visitor link is
    present even at 1 place-visit-window.

Outputs:
  output/accepted/posts_loose.jsonl        — recovered candidates
  output/loose_reject_log.jsonl            — still-rejected, for transparency
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import yaml
from tqdm import tqdm

import filters
from extractor import extract_article


LOOSEN_REASONS = (
    "no_place_visit_window",
    "low_fandom_density",
    "few_fandom_visit_windows",
    "low_first_person",
    "no_consumption_signal",
    "no_first_person_near_visit",
)


def stage2_loose_belt_and_suspenders(text_low: str, language: str, fandom: str | None) -> bool:
    """
    Extra check that runs ON TOP of the relaxed stage-2: even with just one
    place-visit window, require first-person voice to appear near a fan-place
    name somewhere in the text. Cuts the risk of false positives the place-
    visit-window relaxation would otherwise re-introduce.
    """
    if not fandom or fandom not in filters.FAN_PLACES:
        return False
    fp_pos    = filters._fp_positions(text_low, language)
    place_pos = filters._fan_place_positions(text_low, fandom)
    return filters._close_pair_exists(fp_pos, place_pos, 200)


def evaluate_loose(article: dict, cfg: dict, fandom_hint: str | None) -> dict:
    """A relaxed-threshold evaluate(), reusing strict stage1/3/4 and belt-and-suspenders for stage2."""
    text = article.get("text", "")
    if not text:
        return {**article, "accepted": False, "reject_reason": "empty_text"}

    lang = filters.detect_lang_safe(text)
    article["language"] = lang
    article["word_count"] = len(text.split())
    article["first_person_ratio"] = filters._first_person_ratio(text, lang)

    verdicts: dict[str, str] = {}

    ok, reason = filters.stage1_length_and_form(text, lang, cfg)
    verdicts["stage1"] = reason
    if not ok:
        return {**article, "accepted": False, "reject_reason": reason, "stage_verdicts": verdicts}

    ok, reason, detected = filters.stage2_cooccurrence(text, fandom_hint, lang, cfg)
    verdicts["stage2"] = reason
    article["detected_fandom"] = detected
    if not ok:
        return {**article, "accepted": False, "reject_reason": reason, "stage_verdicts": verdicts}

    # Belt-and-suspenders: extra check after relaxed stage 2
    if not stage2_loose_belt_and_suspenders(text.lower(), lang, detected):
        verdicts["stage2_belt"] = "first_person_not_near_fan_place"
        return {**article, "accepted": False,
                "reject_reason": "first_person_not_near_fan_place",
                "stage_verdicts": verdicts}

    ok, reason = filters.stage3_bridge_phrase(text, lang, cfg)
    verdicts["stage3"] = reason
    if not ok:
        return {**article, "accepted": False, "reject_reason": reason, "stage_verdicts": verdicts}

    ok, reason = filters.stage4_anti_patterns(text, cfg, text_en=article.get("text_en"),
                                               domain=article.get("domain"))
    verdicts["stage4"] = reason
    if not ok:
        return {**article, "accepted": False, "reject_reason": reason, "stage_verdicts": verdicts}

    return {**article, "accepted": True, "reject_reason": None,
            "stage_verdicts": verdicts, "precision_tier": "loose"}


def fandom_hint_from_reject(reject: dict) -> str | None:
    """Best-effort fandom hint from the seed/query source string in the rejection."""
    src = (reject.get("source") or "").lower()
    if "harry_potter" in src or "harry potter" in src: return "harry_potter"
    if "game_of_thrones" in src or "game of thrones" in src or "got" in src: return "game_of_thrones"
    if "breaking_bad" in src or "breaking bad" in src: return "breaking_bad"
    if "sherlock"      in src: return "sherlock"
    if "outlander"     in src: return "outlander"
    if "lord_of_the_rings" in src or "lotr" in src: return "lord_of_the_rings"
    if "bridgerton"    in src: return "bridgerton"
    if "the_crown"     in src or "crown" in src: return "the_crown"
    if "twilight"      in src: return "twilight"
    if "money_heist"   in src or "casa de papel" in src: return "money_heist"
    if "your_name"     in src or "kimi" in src: return "your_name"
    if "slam_dunk"     in src: return "slam_dunk"
    return None


def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s",
                        handlers=[logging.StreamHandler(sys.stderr)])
    for noisy in ("trafilatura", "urllib3", "charset_normalizer"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    with open("config.yaml") as fh:
        cfg = yaml.safe_load(fh)

    # Override the filter thresholds — strict cfg stays intact on disk.
    filt = dict(cfg["filtering"])
    filt["min_word_count"]           = 400
    filt["min_place_visit_windows"]  = 1
    filt["min_fandom_mentions"]      = 3
    filt["min_first_person_ratio"]   = 0.015
    # Keep all anti-pattern thresholds as-is — those are precision-critical.

    # Build candidate URL list
    rejects = [json.loads(l) for l in open("output/rejected/posts.jsonl")]
    candidates = []
    for r in rejects:
        reason = r.get("reject_reason") or ""
        if any(reason.startswith(rel) for rel in LOOSEN_REASONS):
            candidates.append(r)
        elif reason.startswith("too_short") and r.get("word_count", 0) >= 400:
            candidates.append(r)

    # Dedupe by URL
    seen, deduped = set(), []
    for r in candidates:
        u = r["url"]
        if u in seen:
            continue
        seen.add(u)
        deduped.append(r)

    logging.info("Re-fetch candidates: %d (after dedupe)", len(deduped))

    accepted: list[dict] = []
    still_rejected: list[dict] = []
    n_fetch_fail = 0

    import time
    delay = cfg.get("extraction", {}).get("delay_between_fetches", 1.5)

    for r in tqdm(deduped, desc="Re-fetch", unit="url"):
        article = extract_article(r["url"])
        time.sleep(delay)
        if not article or not article.get("text"):
            n_fetch_fail += 1
            still_rejected.append({**r, "loose_status": "fetch_failed"})
            continue

        article["source"] = r.get("source")
        article["title"]  = article.get("title") or r.get("title")
        article["domain"] = article.get("domain") or r.get("domain")

        result = evaluate_loose(article, filt, fandom_hint_from_reject(r))

        if result["accepted"]:
            accepted.append(result)
        else:
            slim = {k: v for k, v in result.items() if k != "text"}
            slim["text_preview"] = (result.get("text") or "")[:300]
            still_rejected.append(slim)

    # Persist
    Path("output/accepted").mkdir(parents=True, exist_ok=True)
    with open("output/accepted/posts_loose.jsonl", "w") as f:
        for p in accepted:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    with open("output/loose_reject_log.jsonl", "w") as f:
        for r in still_rejected:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Report
    from collections import Counter
    print()
    print("="*72)
    print("  LOOSE RE-FILTER RESULTS")
    print("="*72)
    print(f"  Candidates re-fetched: {len(deduped)}")
    print(f"    fetch failures:      {n_fetch_fail}")
    print(f"  Newly accepted:        {len(accepted)}")
    print(f"  Still rejected:        {len(still_rejected)}")
    print()
    print("  New rejection reasons (top 10):")
    for reason, n in Counter((r.get("reject_reason") or r.get("loose_status") or "?").split(":")[0]
                              for r in still_rejected).most_common(10):
        print(f"    {reason:<40s} {n}")
    print()
    print("  Newly accepted posts:")
    for p in accepted:
        print(f"    [{p.get('language')}] [{p.get('detected_fandom','?'):<18}] "
              f"{p.get('word_count'):>5,}w  {p.get('domain')}")
        print(f"        {p.get('url')}")
    print()


if __name__ == "__main__":
    main()
