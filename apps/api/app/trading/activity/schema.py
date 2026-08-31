"""Market Activity (تحرک) contracts. Unsigned intensity; direction is a separate field."""

from __future__ import annotations

from typing import Any, Literal

AVAILABLE = "AVAILABLE"
UNAVAILABLE = "UNAVAILABLE"
NOT_SUPPORTED = "NOT_SUPPORTED"
Status = Literal["AVAILABLE", "UNAVAILABLE", "NOT_SUPPORTED"]

ACTIVITY_TFS = ("1m", "5m", "15m", "30m", "1h", "4h", "1d")

DEFAULT_WEIGHTS: dict[str, float] = {
    "price_movement": 0.20,
    "relative_volatility": 0.20,
    "relative_volume": 0.20,
    "range_expansion": 0.10,
    "momentum": 0.10,
    "trade_activity": 0.05,
    "oi_activity": 0.05,
    "liquidation_activity": 0.05,
    "session_activity": 0.05,
}

PRICE_KEYS = (
    "price_movement",
    "relative_volatility",
    "relative_volume",
    "range_expansion",
    "momentum",
    "session_activity",
)
FUTURES_KEYS = ("trade_activity", "oi_activity", "liquidation_activity")

CATEGORY_CUTS = (
    ("VERY_HIGH", 90.0),
    ("HIGH", 75.0),
    ("MEDIUM", 50.0),
    ("LOW", 25.0),
    ("VERY_LOW", 0.0),
)

BOARDS = (
    "activity",
    "price_movement",
    "volatility",
    "volume_anomaly",
    "momentum",
    "oi_activity",
    "liquidation_activity",
)


def normalize_weights(overrides: dict[str, float] | None = None) -> dict[str, float]:
    src = dict(DEFAULT_WEIGHTS)
    if overrides:
        for k, v in overrides.items():
            if k in src:
                src[k] = float(v)
    total = sum(src.values()) or 1.0
    return {k: v / total for k, v in src.items()}


def category_of(score: float, cuts: tuple[tuple[str, float], ...] = CATEGORY_CUTS) -> str:
    for name, lo in cuts:
        if score >= lo:
            return name
    return "VERY_LOW"


def component(*, status: Status, raw: Any = None, score: float | None = None) -> dict[str, Any]:
    return {"status": status, "raw": raw, "score": None if status != AVAILABLE else score}
