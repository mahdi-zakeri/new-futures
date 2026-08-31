"""Attach as-of news to a market snapshot. Look-ahead uses discovered_at."""

from __future__ import annotations

import time
from typing import Any

from app.news.signals import news_as_of, symbol_news


def snapshot_news(
    store: Any,
    symbol: str,
    *,
    as_of_ts: float | None,
    enabled: bool = True,
) -> dict[str, Any]:
    empty = {
        "enabled": enabled,
        "signal": "NO_SIGNAL",
        "impactScoreNow": 0.0,
        "confidenceScore": 0.0,
        "direction": "NEUTRAL",
        "eventType": None,
        "sourceCount": 0,
        "ageS": None,
        "items": [],
    }
    if not enabled:
        return empty
    rows = list(getattr(store, "ai_news_signals", None) or getattr(store, "news_signals", None) or [])
    seen = news_as_of(rows, as_of_ts)
    matched = symbol_news(seen, symbol)
    matched += [r for r in seen if r.get("marketWide") and r not in matched]
    if not matched:
        return empty
    matched.sort(key=lambda r: float(r.get("impactScoreNow") or r.get("impactScore") or 0), reverse=True)
    top = matched[0]
    published = float(top.get("publishedAt") or top.get("published_at") or 0)
    now = float(as_of_ts if as_of_ts is not None else time.time())
    age = max(0.0, now - published) if published else None
    return {
        "enabled": True,
        "signal": top.get("signal") or "WATCH",
        "impactScoreNow": float(top.get("impactScoreNow") or top.get("impactScore") or 0),
        "confidenceScore": float(top.get("confidenceScore") or 0),
        "direction": top.get("direction") or "NEUTRAL",
        "eventType": top.get("eventType"),
        "sourceCount": int(top.get("sourceCount") or 0),
        "ageS": age,
        "title": top.get("title") or top.get("summary"),
        "eventId": top.get("eventId"),
        "items": matched[:8],
    }
