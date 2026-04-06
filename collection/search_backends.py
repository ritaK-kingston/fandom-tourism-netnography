"""
Search-engine backends for the Blog Harvester.

Each backend wraps a web-search API and returns a list of URLs for a query.
Supported: Google Custom Search Engine (CSE) and Serper.dev.
"""

from __future__ import annotations

import logging

import requests

logger = logging.getLogger(__name__)


class SearchBackend:
    """Abstract interface shared by all backends."""

    def search(self, query: str, num_results: int = 10) -> list[str]:
        raise NotImplementedError


class GoogleCSEBackend(SearchBackend):
    """
    Google Custom Search JSON API.
    https://developers.google.com/custom-search/v1/overview
    Free tier: 100 queries / day.
    """

    API_URL = "https://www.googleapis.com/customsearch/v1"

    def __init__(self, api_key: str, cx_id: str):
        if not api_key or not cx_id:
            raise ValueError(
                "Google CSE requires both 'api_key' and 'cx_id' in "
                "config.yaml -> search.google_cse"
            )
        self.api_key = api_key
        self.cx_id = cx_id

    def search(self, query: str, num_results: int = 10) -> list[str]:
        params = {
            "key": self.api_key,
            "cx": self.cx_id,
            "q": query,
            "num": min(num_results, 10),
        }
        resp = requests.get(self.API_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        if "error" in data:
            logger.error("Google CSE error: %s", data["error"].get("message", data["error"]))
            return []

        return [item["link"] for item in data.get("items", [])]


class SerperBackend(SearchBackend):
    """
    Serper.dev search API.
    https://serper.dev/
    Free tier: 2 500 queries on sign-up.
    """

    API_URL = "https://google.serper.dev/search"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError(
                "Serper requires 'api_key' in config.yaml -> search.serper"
            )
        self.api_key = api_key

    def search(self, query: str, num_results: int = 10) -> list[str]:
        headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json",
        }
        payload = {"q": query, "num": num_results}
        resp = requests.post(self.API_URL, json=payload, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        return [item["link"] for item in data.get("organic", [])]


def get_search_backend(search_config: dict) -> SearchBackend:
    """Instantiate the backend specified in config.yaml -> search.backend."""

    backend = search_config.get("backend", "serper")

    if backend == "google_cse":
        cfg = search_config.get("google_cse", {})
        return GoogleCSEBackend(api_key=cfg.get("api_key", ""), cx_id=cfg.get("cx_id", ""))

    if backend == "serper":
        cfg = search_config.get("serper", {})
        return SerperBackend(api_key=cfg.get("api_key", ""))

    raise ValueError(f"Unknown search backend: {backend!r}  (choose 'google_cse' or 'serper')")
