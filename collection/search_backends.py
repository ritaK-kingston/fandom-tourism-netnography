"""
Search-engine backend (Serper.dev only — Google CSE removed for simplicity).
"""

from __future__ import annotations

import logging
import os

import requests

logger = logging.getLogger(__name__)


class SerperBackend:
    """https://serper.dev/ — 2,500 free queries on sign-up."""

    API_URL = "https://google.serper.dev/search"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("Serper requires 'api_key' in config.yaml → search.serper")
        self.api_key = api_key

    def search(self, query: str, num_results: int = 10, hl: str | None = None, gl: str | None = None) -> list[str]:
        headers = {"X-API-KEY": self.api_key, "Content-Type": "application/json"}
        payload: dict = {"q": query, "num": num_results}
        if hl:
            payload["hl"] = hl   # interface language
        if gl:
            payload["gl"] = gl   # country bias
        try:
            resp = requests.post(self.API_URL, json=payload, headers=headers, timeout=15)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.warning("Serper error for %r: %s", query, exc)
            return []
        return [item["link"] for item in data.get("organic", []) if "link" in item]


# Map ISO language codes to Serper's hl/gl values for better localisation
LANG_TO_HL_GL = {
    "en":      ("en", "us"),
    "es":      ("es", "es"),
    "fr":      ("fr", "fr"),
    "de":      ("de", "de"),
    "it":      ("it", "it"),
    "pt":      ("pt", "pt"),
    "nl":      ("nl", "nl"),
    "ru":      ("ru", "ru"),
    "ja":      ("ja", "jp"),
    "ko":      ("ko", "kr"),
    "zh":      ("zh-CN", "cn"),
    "zh-Hant": ("zh-TW", "tw"),
    "th":      ("th", "th"),
    "id":      ("id", "id"),
    "vi":      ("vi", "vn"),
    "ar":      ("ar", "sa"),
}


def hl_gl_for(language: str) -> tuple[str | None, str | None]:
    return LANG_TO_HL_GL.get(language, (None, None))


def get_search_backend(search_config: dict) -> SerperBackend:
    cfg = search_config.get("serper", {})
    # Prefer the SERPER_API_KEY environment variable; fall back to config.yaml.
    api_key = os.environ.get("SERPER_API_KEY") or cfg.get("api_key", "")
    return SerperBackend(api_key=api_key)
