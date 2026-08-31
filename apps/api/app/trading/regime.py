"""Deterministic multi-tag market regime. Complements analytics.engine.classify_regime."""

from __future__ import annotations

from typing import Any


def ema_trend(values: dict[str, Any]) -> str:
    e9, e21, e50 = values.get("EMA9", 0), values.get("EMA21", 0), values.get("EMA50", 0)
    slope = values.get("EMA_slope", 0)
    if e9 > e21 > e50 and slope > 0:
        return "TREND_UP"
    if e9 < e21 < e50 and slope < 0:
        return "TREND_DOWN"
    return "RANGE"


def regime_tags(values: dict[str, Any], intel_tags: list[str] | None = None) -> list[str]:
    tags: list[str] = []
    trend = ema_trend(values)
    tags.append(trend)
    vc = str(values.get("volatility_class") or "NORMAL")
    if vc == "HIGH" or vc == "EXTREME":
        tags.append("HIGH_VOLATILITY")
    elif vc == "LOW":
        tags.append("LOW_VOLATILITY")
    if values.get("breakout_up", 0) >= 1:
        tags.append("BREAKOUT")
    if values.get("breakdown", 0) >= 1:
        tags.append("BREAKDOWN")
    rsi_v = float(values.get("RSI") or 50)
    if trend == "TREND_UP" and rsi_v >= 55:
        tags.append("MOMENTUM_UP")
    if trend == "TREND_DOWN" and rsi_v <= 45:
        tags.append("MOMENTUM_DOWN")
    if str(values.get("volume_class")) in ("HIGH", "EXTREME"):
        tags.append("VOLUME_ANOMALY")
    extra = {t for t in (intel_tags or []) if t in {"REVERSAL", "RANGING", "HIGH_VOLATILITY", "LOW_VOLATILITY"}}
    for t in extra:
        if t not in tags:
            tags.append(t)
    if not tags:
        tags.append("UNKNOWN")
    return tags


def primary_regime(tags: list[str]) -> str:
    for t in ("BREAKOUT", "BREAKDOWN", "TREND_UP", "TREND_DOWN", "RANGE"):
        if t in tags:
            return t
    return tags[0] if tags else "UNKNOWN"
