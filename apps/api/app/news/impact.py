"""Impact 0-100 vs confidence 0-100. Recency decay is event-type specific."""

from __future__ import annotations

import math
import time
from typing import Any

from app.news.schema import EVENT_WEIGHT, HALF_LIFE_S

IMPACT_N = {"LOW": 0.33, "MEDIUM": 0.66, "HIGH": 1.0}


def impact_label(score: float) -> str:
    if score >= 70:
        return "HIGH"
    if score >= 40:
        return "MEDIUM"
    return "LOW"


def impact_score(
    *,
    event_type: str,
    trust_score: float,
    severity: float,
    entity_importance: float,
    market_relevance: float = 1.0,
) -> float:
    base = EVENT_WEIGHT.get(str(event_type).upper(), EVENT_WEIGHT["OTHER"])
    trust = max(0.0, min(1.0, float(trust_score) / 100.0))
    sev = max(0.0, min(1.0, float(severity)))
    ent = max(0.0, min(1.0, float(entity_importance)))
    rel = max(0.0, min(1.0, float(market_relevance)))
    raw = 100.0 * (0.32 * base + 0.22 * trust + 0.22 * sev + 0.16 * ent + 0.08 * rel)
    return round(max(0.0, min(100.0, raw)), 2)


def entity_importance(assets: list[str], entities: list[dict[str, Any]]) -> float:
    kinds = {e.get("type") for e in entities}
    if any(a in ("BTC_USDT", "ETH_USDT") for a in assets):
        return 1.0
    if "ETF" in kinds or "REGULATOR" in kinds:
        return 0.9
    if "EXCHANGE" in kinds:
        return 0.75
    if assets:
        return 0.55
    return 0.35


def decay_value(score: float, published_ts: float, event_type: str, *, now: float | None = None) -> float:
    age = max(0.0, (now if now is not None else time.time()) - float(published_ts or 0))
    half = HALF_LIFE_S.get(str(event_type).upper(), HALF_LIFE_S["OTHER"])
    return round(float(score) * math.exp(-math.log(2) * age / half), 2)


def decay_impact(
    impact: str,
    published_ts: float,
    *,
    now: float | None = None,
    price_moved: bool = False,
    event_type: str = "OTHER",
) -> tuple[float, str]:
    """Backward-compatible HIGH/MEDIUM/LOW decay used by the AI sidecar."""
    age = max(0.0, (now if now is not None else time.time()) - float(published_ts or 0))
    base = IMPACT_N.get(str(impact).upper(), 0.33)
    half = HALF_LIFE_S.get(str(event_type).upper(), HALF_LIFE_S["OTHER"])
    value = base * math.exp(-math.log(2) * age / half)
    if price_moved:
        value *= 0.5
    if value >= 0.66:
        label = "HIGH"
    elif value >= 0.33:
        label = "MEDIUM"
    else:
        label = "LOW"
    return round(value, 4), label
