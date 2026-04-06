"""
Quality filters that decide whether an extracted article is a usable
first-person fan-tourism account of sufficient depth.
"""

from __future__ import annotations

import logging
import re

from langdetect import detect as detect_language, LangDetectException

logger = logging.getLogger(__name__)

# First-person markers by language (lowercase, word-boundary-aware)

FIRST_PERSON = {
    "en": [r"\bi\b", r"\bmy\b", r"\bwe\b", r"\bour\b", r"\bi'm\b", r"\bi've\b", r"\bme\b"],
    "fr": [r"\bje\b", r"\bj'", r"\bnous\b", r"\bmon\b", r"\bma\b", r"\bmes\b"],
    "de": [r"\bich\b", r"\bwir\b", r"\bmein", r"\bunser"],
    "es": [r"\byo\b", r"\bnosotros\b", r"\bmi\b", r"\bnuestro"],
    "it": [r"\bio\b", r"\bnoi\b", r"\bmio\b", r"\bnostro"],
    "pt": [r"\beu\b", r"\bnós\b", r"\bmeu\b", r"\bnosso"],
    "nl": [r"\bik\b", r"\bwij\b", r"\bmijn\b", r"\bons\b"],
    "th": ["ฉัน", "ผม", "เรา", "ดิฉัน"],
    "ja": ["私", "僕", "俺"],
    "ko": ["나는", "저는", "우리"],
}

# Fandom / location markers (case-insensitive substring match)

LOCATION_MARKERS = [
    "filming location", "studio tour", "filming site", "fan tour",
    "pilgrimage", "location tour",
    # Harry Potter
    "warner bros", "leavesden", "platform 9", "hogwarts", "diagon alley",
    "wizarding world", "alnwick castle", "glenfinnan", "shell cottage",
    # Game of Thrones
    "dubrovnik", "king's landing", "winterfell", "dark hedges",
    "belfast", "castle ward", "tollymore",
    # Breaking Bad
    "albuquerque", "walter white", "los pollos hermanos", "heisenberg",
    "breaking bad tour",
    # Sherlock
    "baker street", "221b", "north gower street", "speedy's cafe",
    "st bartholomew", "sherlock museum",
]

_LOCATION_RE = re.compile(
    "|".join(re.escape(m) for m in LOCATION_MARKERS),
    re.IGNORECASE,
)


def passes_quality_filter(article: dict, filter_config: dict) -> bool:
    """
    Return True if *article* (from ``extractor.extract_article``) meets all
    quality thresholds defined in *filter_config*.
    """
    text = article.get("text", "")

    word_count = len(text.split())
    if word_count < filter_config.get("min_word_count", 300):
        return False

    paragraphs = [p.strip() for p in text.split("\n") if len(p.strip()) > 40]
    if len(paragraphs) < filter_config.get("min_paragraphs", 3):
        return False

    try:
        lang = detect_language(text[:2000])
    except LangDetectException:
        lang = "en"
    article["language"] = lang
    article["word_count"] = word_count
    article["paragraph_count"] = len(paragraphs)

    if filter_config.get("require_first_person", True):
        markers = FIRST_PERSON.get(lang, FIRST_PERSON["en"])
        lower_text = text[:3000].lower()
        if not any(re.search(pat, lower_text) for pat in markers):
            return False

    if filter_config.get("require_location_reference", True):
        if not _LOCATION_RE.search(text):
            return False

    return True
