"""Configurable RSS sources. Trust score is never assumed equal across publishers."""

from __future__ import annotations

import time
import uuid
from typing import Any
from urllib.parse import urlparse

from app.news.schema import TRUST_TIERS

DEFAULT_CATALOG: list[dict[str, Any]] = [
    {
        "source_id": "coindesk",
        "name": "CoinDesk",
        "url": "https://www.coindesk.com/arc/outboundfeeds/rss/",
        "language": "en",
        "category": "CRYPTO_NEWS",
        "publisher": "CoinDesk",
        "enabled": False,
        "priority": 10,
        "poll_interval": 300,
        "trust_score": 85,
        "trust_tier": "major_news",
    },
    {
        "source_id": "cointelegraph",
        "name": "Cointelegraph",
        "url": "https://cointelegraph.com/rss",
        "language": "en",
        "category": "CRYPTO_NEWS",
        "publisher": "Cointelegraph",
        "enabled": False,
        "priority": 20,
        "poll_interval": 300,
        "trust_score": 78,
        "trust_tier": "specialized_crypto_media",
    },
    {
        "source_id": "theblock",
        "name": "The Block",
        "url": "https://www.theblock.co/rss.xml",
        "language": "en",
        "category": "CRYPTO_NEWS",
        "publisher": "The Block",
        "enabled": False,
        "priority": 15,
        "poll_interval": 300,
        "trust_score": 82,
        "trust_tier": "major_news",
    },
    {
        "source_id": "decrypt",
        "name": "Decrypt",
        "url": "https://decrypt.co/feed",
        "language": "en",
        "category": "CRYPTO_NEWS",
        "publisher": "Decrypt",
        "enabled": False,
        "priority": 30,
        "poll_interval": 360,
        "trust_score": 72,
        "trust_tier": "specialized_crypto_media",
    },
]


def _now() -> float:
    return time.time()


def new_source(**kw: Any) -> dict[str, Any]:
    now = _now()
    url = str(kw.get("url") or "")
    host = urlparse(url).netloc.replace("www.", "") or str(kw.get("name") or "source")
    sid = str(kw.get("source_id") or host.replace(".", "_") or uuid.uuid4().hex[:10])
    trust = max(0, min(100, int(kw.get("trust_score") or 50)))
    tier = str(kw.get("trust_tier") or "unknown_source")
    if tier not in TRUST_TIERS:
        tier = "unknown_source"
    return {
        "source_id": sid,
        "name": str(kw.get("name") or host),
        "url": url,
        "language": str(kw.get("language") or "en"),
        "category": str(kw.get("category") or "CRYPTO_NEWS"),
        "publisher": str(kw.get("publisher") or host),
        "enabled": bool(kw.get("enabled", False)),
        "priority": int(kw.get("priority") or 50),
        "poll_interval": float(kw.get("poll_interval") or 300),
        "trust_score": trust,
        "trust_tier": tier,
        "etag": None,
        "last_modified": None,
        "last_success": None,
        "last_error": None,
        "last_status": None,
        "consecutive_failures": 0,
        "circuit_open_until": 0.0,
        "fetch_count": 0,
        "fail_count": 0,
        "article_count": 0,
        "created_at": now,
        "updated_at": now,
    }


def seed_sources(existing: dict[str, dict[str, Any]], rss_urls: list[str] | None = None) -> dict[str, dict[str, Any]]:
    out = dict(existing or {})
    for row in DEFAULT_CATALOG:
        if row["source_id"] not in out:
            out[row["source_id"]] = new_source(**row)
    for i, url in enumerate(rss_urls or []):
        parsed = urlparse(url)
        sid = (parsed.netloc or f"rss_{i}").replace("www.", "").replace(".", "_")
        if sid in out:
            out[sid]["url"] = url
            out[sid]["enabled"] = True
            out[sid]["updated_at"] = _now()
            continue
        out[sid] = new_source(source_id=sid, url=url, name=parsed.netloc or sid, enabled=True, trust_score=60)
    return out


def source_due(src: dict[str, Any], now: float | None = None) -> bool:
    if not src.get("enabled"):
        return False
    now = now if now is not None else _now()
    if float(src.get("circuit_open_until") or 0) > now:
        return False
    last = src.get("last_success")
    if last is None:
        return True
    return (now - float(last)) >= float(src.get("poll_interval") or 300)


def mark_success(src: dict[str, Any], *, etag: str | None = None, last_modified: str | None = None, n: int = 0) -> None:
    now = _now()
    src["last_success"] = now
    src["last_error"] = None
    src["last_status"] = 200
    src["consecutive_failures"] = 0
    src["circuit_open_until"] = 0.0
    src["fetch_count"] = int(src.get("fetch_count") or 0) + 1
    src["article_count"] = int(src.get("article_count") or 0) + n
    src["updated_at"] = now
    if etag:
        src["etag"] = etag
    if last_modified:
        src["last_modified"] = last_modified


def mark_failure(src: dict[str, Any], err: str, status: int | None = None) -> None:
    now = _now()
    fails = int(src.get("consecutive_failures") or 0) + 1
    src["consecutive_failures"] = fails
    src["fail_count"] = int(src.get("fail_count") or 0) + 1
    src["last_error"] = err[:400]
    src["last_status"] = status
    src["updated_at"] = now
    # exponential backoff, cap 30 minutes; circuit after 5 consecutive failures
    wait = min(1800.0, (2 ** min(fails, 8)) * 15.0)
    if fails >= 5:
        wait = max(wait, 300.0)
    src["circuit_open_until"] = now + wait


def quality_label(trust: float) -> str:
    t = float(trust)
    if t >= 85:
        return "PRIMARY_SOURCE"
    if t >= 70:
        return "HIGH_QUALITY_MEDIA"
    if t >= 50:
        return "SECONDARY_MEDIA"
    return "UNKNOWN"
