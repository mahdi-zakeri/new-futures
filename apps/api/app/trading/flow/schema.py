"""Capital Flow contracts. Decision support, not a buy/sell indicator. Not activity (تحرک)."""

from __future__ import annotations

from typing import Any, Literal

AVAILABLE = "AVAILABLE"
UNAVAILABLE = "UNAVAILABLE"
NOT_SUPPORTED = "NOT_SUPPORTED"
Status = Literal["AVAILABLE", "UNAVAILABLE", "NOT_SUPPORTED"]

FLOW_TFS = ("1m", "5m", "15m", "30m", "1h", "4h", "1d")

# Hypotheses, not certainties. SHORT_SQUEEZE / LONG_SQUEEZE require liquidation prints.
FLOW_STATES = (
    "NEUTRAL",
    "ACCUMULATION",
    "DISTRIBUTION",
    "INFLOW",
    "OUTFLOW",
    "BULLISH_EXPANSION",
    "BEARISH_EXPANSION",
    "SHORT_COVERING_HYPOTHESIS",
    "LONG_CLOSING_HYPOTHESIS",
    "SHORT_SQUEEZE",
    "LONG_SQUEEZE",
    "CAPITULATION",
    "LEVERAGE_BUILDUP",
    "LEVERAGE_RESET",
    "FLOW_DIVERGENCE",
    "EXTENDED_MOVE",
    "UNKNOWN",
)

DEFAULT_WEIGHTS: dict[str, float] = {
    "structure": 0.20,
    "volume": 0.15,
    "oi": 0.15,
    "order_flow": 0.15,
    "spot_futures": 0.10,
    "funding": 0.05,
    "liquidations": 0.05,
    "liquidity": 0.05,
    "multi_timeframe": 0.05,
    "multi_exchange": 0.05,
}

BOARDS = (
    "flow",
    "inflow",
    "outflow",
    "divergence",
    "leverage",
    "covering",
    "oi_anomaly",
    "volume_anomaly",
)

LEVERAGE_BANDS = (("EXTREME", 85.0), ("HIGH", 70.0), ("ELEVATED", 55.0), ("NORMAL", 30.0), ("LOW", 0.0))


def normalize_weights(overrides: dict[str, float] | None = None) -> dict[str, float]:
    src = dict(DEFAULT_WEIGHTS)
    if overrides:
        for k, v in overrides.items():
            if k in src:
                src[k] = float(v)
    total = sum(src.values()) or 1.0
    return {k: v / total for k, v in src.items()}


def component(*, status: Status, raw: Any = None, score: float | None = None) -> dict[str, Any]:
    return {"status": status, "raw": raw, "score": None if status != AVAILABLE else score}


def leverage_band(score: float) -> str:
    for name, lo in LEVERAGE_BANDS:
        if score >= lo:
            return name
    return "LOW"
