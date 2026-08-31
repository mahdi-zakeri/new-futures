"""Read-only research helpers. No private write paths, no arbitrary SQL, no open web."""

from __future__ import annotations

from typing import Any

from app.ai.news.pipeline import news_as_of
from app.storage.memory import STORE

ALLOW_INTEL = (
    "symbol",
    "last",
    "change24h",
    "volume24h",
    "fundingRate",
    "openInterest",
    "flags",
    "scores",
    "tags",
    "marketRegime",
    "regime",
)


def intel_snapshot(symbol: str) -> dict[str, Any]:
    row = STORE.symbol(symbol.upper()) or {}
    return {k: row.get(k) for k in ALLOW_INTEL if row.get(k) is not None}


def news_for(symbol: str | None, as_of_ts: float | None = None, limit: int = 8) -> list[dict[str, Any]]:
    rows = news_as_of(STORE.ai_news_signals, as_of_ts)
    if symbol:
        u = symbol.upper()
        rows = [r for r in rows if u in [a.upper() for a in (r.get("assets") or [])] or r.get("symbol") == u]
    return rows[:limit]


def analyses_for(symbol: str, as_of_ts: float | None = None) -> list[dict[str, Any]]:
    rows = [a for a in STORE.ai_analyses if a.get("symbol") == symbol.upper()]
    if as_of_ts is not None:
        rows = [a for a in rows if float(a.get("asOfTs") or 0) <= float(as_of_ts)]
    return rows[-5:]
