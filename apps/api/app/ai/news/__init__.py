"""News ingest. RSS in MVP; StubProvider for tests. Optional NewsAPI later behind the same ABC."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.news.fetch import parse_feed as parse_rss
from app.news.normalize import _hash as article_hash

__all__ = ["article_hash", "parse_rss", "NewsProvider", "StubNewsProvider", "RssProvider"]


class NewsProvider(ABC):
    @abstractmethod
    async def fetch(self) -> list[dict[str, Any]]:
        ...


class StubNewsProvider(NewsProvider):
    def __init__(self, articles: list[dict[str, Any]] | None = None) -> None:
        self.articles = articles or []

    async def fetch(self) -> list[dict[str, Any]]:
        return list(self.articles)


class RssProvider(NewsProvider):
    def __init__(self, urls: list[str], timeout: float = 15.0) -> None:
        self.urls = urls
        self.timeout = timeout

    async def fetch(self) -> list[dict[str, Any]]:
        if not self.urls:
            return []
        from app.news.fetch import fetch_source
        from app.news.sources import new_source

        out: list[dict[str, Any]] = []
        for url in self.urls:
            src = new_source(url=url, enabled=True, name=url)
            result = await fetch_source(src, timeout=self.timeout)
            if result.get("ok"):
                out.extend(result.get("items") or [])
        return out
