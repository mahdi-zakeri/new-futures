"""Volatility Expansion analytical contracts. Regime change ≠ raw price change ≠ BUY/SELL."""

from __future__ import annotations

from typing import Any, Literal

AVAILABLE = "AVAILABLE"
UNAVAILABLE = "UNAVAILABLE"
NOT_SUPPORTED = "NOT_SUPPORTED"
Status = Literal["AVAILABLE", "UNAVAILABLE", "NOT_SUPPORTED"]

# Primary analytical timeframes. 12h is derived from Min60 when native Hour12 is absent.
PRIMARY_TFS = ("5m", "15m", "1h", "4h", "12h", "24h")
NATIVE_TFS = ("5m", "15m", "1h", "4h", "1d")  # Ourbit ingest
# 24h uses Day1 candle move + ticker riseFallRate when Day1 present

# Historical comparison windows (minutes) for baseline / acceleration ladders
WINDOWS_MIN = {
    "1h": 60,
    "6h": 360,
    "12h": 720,
    "24h": 1440,
    "3D": 4320,
    "7D": 10080,
    "30D": 43200,
}

SCORE_MAX = {
    "volatility_expansion": 25,
    "volatility_acceleration": 15,
    "mtf_direction": 20,
    "directional_efficiency": 15,
    "volume_expansion": 10,
    "oi_confirmation": 10,
    "liquidity_squeeze": 5,
}

STATES = (
    "NORMAL",
    "EARLY_EXPANSION",
    "CONFIRMED_EXPANSION",
    "EXTREME",
    "EXHAUSTION",
    "NORMALIZATION",
)

# Volatility ratio regime bands
BANDS = (
    ("NORMAL", 0.0, 1.25),
    ("ELEVATED", 1.25, 1.75),
    ("EXPANSION", 1.75, 2.5),
    ("EXTREME", 2.5, 99.0),
)

DIRECTIONS = ("LONG_BIAS", "SHORT_BIAS", "NEUTRAL", "NOISE")

EXCHANGE = "Ourbit"


def band_of(ratio: float | None) -> str:
    if ratio is None:
        return "UNKNOWN"
    for name, lo, hi in BANDS:
        if lo <= ratio < hi:
            return name
    return "EXTREME" if ratio and ratio >= 2.5 else "UNKNOWN"


def component(*, status: Status, raw: Any = None, points: float | None = None, max_points: float | None = None) -> dict[str, Any]:
    return {
        "status": status,
        "raw": raw,
        "points": None if status != AVAILABLE else points,
        "maxPoints": max_points,
    }
