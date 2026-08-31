"""Normalize RSS items into the common article model. UTC timestamps only."""

from __future__ import annotations

import hashlib
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse, urlunparse

from app.news.language import language_of
from app.news.sources import quality_label


def canonical_url(url: str) -> str:
    try:
        p = urlparse((url or "").strip())
    except Exception:
        return (url or "").strip().lower()
    host = (p.hostname or "").lower().removeprefix("www.")
    path = (p.path or "/").rstrip("/") or "/"
    return urlunparse(("https" if p.scheme == "https" else "http", host, path, "", "", ""))


def parse_published(raw: str | None, fallback: float) -> float:
    if not raw:
        return float(fallback)
    text = str(raw).strip()
    try:
        dt = parsedate_to_datetime(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        pass
    try:
        iso = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return float(fallback)


def _hash(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8", "replace")).hexdigest()[:20]


def normalize_item(raw: dict[str, Any], src: dict[str, Any], *, now: float | None = None) -> dict[str, Any]:
    now = now if now is not None else time.time()
    title = str(raw.get("title") or "").strip()
    url = str(raw.get("url") or "")
    canon = canonical_url(url)
    guid = str(raw.get("guid") or url)
    desc = str(raw.get("description") or "")
    content = str(raw.get("content") or desc)
    blob = f"{title}\n{desc}\n{content}"
    lang = str(src.get("language") or "") or language_of(blob)
    published = parse_published(raw.get("published_raw"), now)
    trust = float(src.get("trust_score") or 50)
    article_id = _hash(guid, canon, title)
    return {
        "id": article_id,
        "source_id": src.get("source_id"),
        "source_name": src.get("name"),
        "source": src.get("publisher") or src.get("name"),
        "title": title[:500],
        "description": desc[:2000],
        "content": content[:8000],
        "excerpt": desc[:800] or title[:400],
        "url": url[:800],
        "canonical_url": canon,
        "author": str(raw.get("author") or "")[:200],
        "published_at": published,
        "publishedAt": published,
        "publishedTs": published,
        "discovered_at": now,
        "retrievedAt": now,
        "processed_at": now,
        "language": lang,
        "category": src.get("category"),
        "image_url": str(raw.get("image_url") or "")[:800],
        "guid": guid[:800],
        "raw_hash": _hash(guid or canon),
        "content_hash": _hash(title.lower(), canon),
        "hash": article_id,
        "trust_score": trust,
        "sourceQuality": quality_label(trust),
        "trust_tier": src.get("trust_tier"),
        "analyzer": "rules",
    }
