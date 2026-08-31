"""News signals are context, never an order. No execution path imports this to place trades."""

from __future__ import annotations

import time
from typing import Any

from app.news.impact import decay_impact, decay_value, impact_label


def signal_state(event: dict[str, Any], impact_now: float) -> str:
    et = str(event.get("eventType") or "OTHER").upper()
    direction = str(event.get("direction") or "NEUTRAL").upper()
    if impact_now < 25:
        return "NO_SIGNAL"
    if et in ("HACK", "EXPLOIT", "SECURITY_INCIDENT", "SECURITY_BREACH", "EXCHANGE_INCIDENT"):
        return "RISK_WARNING"
    if event.get("marketWide") or et in ("ETF", "MACRO_EVENT", "REGULATION"):
        if impact_now >= 70:
            return "MARKET_WIDE"
    if impact_now >= 80:
        return "HIGH_IMPACT"
    if direction == "BULLISH":
        return "BULLISH"
    if direction == "BEARISH":
        return "BEARISH"
    return "WATCH"


def to_news_signal(event: dict[str, Any], *, now: float | None = None, price_moved: bool = False) -> dict[str, Any]:
    impact0 = event.get("impact") or "LOW"
    value, label = decay_impact(
        str(impact0),
        float(event.get("publishedTs") or event.get("published_at") or 0),
        now=now,
        price_moved=price_moved,
        event_type=str(event.get("eventType") or "OTHER"),
    )
    score0 = float(event.get("impactScore") or (100.0 * value))
    impact_now = decay_value(
        score0,
        float(event.get("publishedTs") or 0),
        str(event.get("eventType") or "OTHER"),
        now=now,
    )
    assets = event.get("assets") or []
    conf_label = str(event.get("confirmation") or "LOW")
    conf01 = {"HIGH": 0.85, "MEDIUM": 0.6, "LOW": 0.35}.get(conf_label, 0.35)
    conf100 = float(event.get("confirmationScore") or conf01 * 100)
    state = signal_state(event, impact_now)
    return {
        "id": f"ns_{event.get('id')}",
        "eventId": event.get("id"),
        "storyId": event.get("storyId"),
        "symbol": assets[0] if assets else None,
        "assets": assets,
        "eventType": event.get("eventType"),
        "direction": event.get("direction"),
        "impact": impact0,
        "impactNow": label,
        "impactValue": value,
        "impactScore": score0,
        "impactScoreNow": impact_now,
        "confirmation": conf_label,
        "confirmationScore": conf100,
        "sourceCount": event.get("sourceCount"),
        "confidence": conf01,
        "confidenceScore": conf100,
        "signal": state,
        "kind": "NEWS_ALERT",
        "summary": event.get("summary"),
        "title": event.get("title"),
        "publishedAt": event.get("publishedTs"),
        "published_at": event.get("publishedTs"),
        "discovered_at": event.get("discovered_at"),
        "asOfTs": event.get("asOfTs") or event.get("discovered_at") or event.get("publishedTs"),
        "marketWide": bool(event.get("marketWide")),
        "executesTrade": False,
    }


def news_as_of(rows: list[dict[str, Any]], as_of_ts: float | None, field: str = "publishedAt") -> list[dict[str, Any]]:
    """Historical clock: prefer discovered_at when present so ingest lag cannot leak."""
    if as_of_ts is None:
        return list(rows)
    cut = float(as_of_ts)
    out = []
    for r in rows:
        ts = r.get("discovered_at")
        if ts is None:
            ts = r.get(field) if r.get(field) is not None else r.get("asOfTs") or r.get("publishedTs") or r.get("published_at")
        if ts is None:
            continue
        if float(ts) <= cut:
            out.append(r)
    return out


def symbol_news(rows: list[dict[str, Any]], symbol: str) -> list[dict[str, Any]]:
    u = symbol.upper()
    base = u.split("_")[0]
    out = []
    for r in rows:
        assets = [str(a).upper() for a in (r.get("assets") or [])]
        if u in assets or r.get("symbol") == u or any(base == str(a).split("_")[0] for a in assets):
            out.append(r)
        elif r.get("marketWide") and u in ("BTC_USDT", "ETH_USDT"):
            out.append(r)
    return out
