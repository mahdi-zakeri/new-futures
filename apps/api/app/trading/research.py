"""Rule-based event studies and historical analogues. Distance is Euclidean, not a model."""

from __future__ import annotations

import math
from typing import Any, Callable

from app.analytics.engine import Klines
from app.trading.features import compute_features
from app.trading.regime import ema_trend


def _forward(closes: list[float], i: int, bars: int) -> float | None:
    j = i + bars
    if j >= len(closes) or closes[i] <= 0:
        return None
    return closes[j] / closes[i] - 1.0


def event_study(
    kl: Klines,
    predicate: Callable[[dict[str, Any]], bool],
    timeframe: str = "15m",
    symbol: str = "SYN",
    horizons: tuple[int, ...] = (1, 3, 5, 12, 24),
    warmup: int = 40,
) -> dict[str, Any]:
    hits: list[int] = []
    for i in range(warmup, len(kl.close) - max(horizons)):
        window = Klines(
            interval=kl.interval,
            time=kl.time[: i + 1],
            open=kl.open[: i + 1],
            high=kl.high[: i + 1],
            low=kl.low[: i + 1],
            close=kl.close[: i + 1],
            vol=kl.vol[: i + 1],
            amount=kl.amount[: i + 1],
        )
        ts = window.time[-1] if window.time else i
        snap = compute_features(symbol, timeframe, window, ts)
        if predicate(snap["values"]):
            hits.append(i)
    by_h: dict[str, dict[str, float]] = {}
    for h in horizons:
        rets = [r for i in hits if (r := _forward(kl.close, i, h)) is not None]
        if not rets:
            by_h[str(h)] = {"sample_count": 0, "win_rate": 0, "mean_return": 0, "median_return": 0, "min_return": 0, "max_return": 0}
            continue
        srt = sorted(rets)
        by_h[str(h)] = {
            "sample_count": len(rets),
            "win_rate": sum(1 for x in rets if x > 0) / len(rets),
            "mean_return": sum(rets) / len(rets),
            "median_return": srt[len(srt) // 2],
            "min_return": min(rets),
            "max_return": max(rets),
        }
    return {"events": len(hits), "horizons": by_h}


def default_predicates() -> dict[str, Callable[[dict[str, Any]], bool]]:
    return {
        "volume_spike": lambda v: float(v.get("relative_volume") or 0) >= 3,
        "volatility_spike": lambda v: float(v.get("volatility_percentile") or 0) >= 90,
        "breakout": lambda v: float(v.get("breakout_up") or 0) >= 1,
        "breakdown": lambda v: float(v.get("breakdown") or 0) >= 1,
        "funding_extreme": lambda v: abs(float(v.get("current_funding") or 0)) >= 0.001,
        "trend_up": lambda v: ema_trend(v) == "TREND_UP",
    }


def parse_conditions(conds: list[dict[str, Any]]) -> Callable[[dict[str, Any]], bool]:
    ops = {
        ">": lambda a, b: float(a) > float(b),
        ">=": lambda a, b: float(a) >= float(b),
        "<": lambda a, b: float(a) < float(b),
        "<=": lambda a, b: float(a) <= float(b),
        "=": lambda a, b: str(a) == str(b),
    }

    def pred(values: dict[str, Any]) -> bool:
        for c in conds:
            fn = ops.get(c.get("op") or "")
            if not fn:
                return False
            got = values.get(c.get("field"))
            if got is None or not fn(got, c.get("value")):
                return False
        return True

    return pred


VECTOR_KEYS = ("volatility_percentile", "relative_volume", "RSI", "EMA_slope", "current_funding")


def _vec(values: dict[str, Any], weights: dict[str, float] | None = None) -> list[float]:
    w = weights or {}
    out = []
    for k in VECTOR_KEYS:
        raw = float(values.get(k) or 0)
        if k == "RSI":
            raw = raw / 100.0
        elif k == "relative_volume":
            raw = min(raw / 5.0, 1.0)
        elif k == "volatility_percentile":
            raw = raw / 100.0
        elif k == "current_funding":
            raw = max(-1.0, min(1.0, raw * 200))
        out.append(raw * float(w.get(k, 1.0)))
    return out


def analogues(
    current: dict[str, Any],
    history: list[tuple[dict[str, Any], list[float]]],
    k: int = 12,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """history items: (feature values at t, forward returns at chosen horizon)."""
    cv = _vec(current, weights)
    scored: list[tuple[float, list[float]]] = []
    for vals, fwd in history:
        hv = _vec(vals, weights)
        dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(cv, hv)))
        scored.append((dist, fwd))
    scored.sort(key=lambda x: x[0])
    top = scored[:k]
    fw = [x[1][0] if x[1] else 0.0 for x in top]
    return {
        "method": "weighted_euclidean",
        "k": len(top),
        "mean_distance": sum(x[0] for x in top) / len(top) if top else 0,
        "mean_forward": sum(fw) / len(fw) if fw else 0,
        "win_rate": sum(1 for x in fw if x > 0) / len(fw) if fw else 0,
        "neighbors": [{"distance": d, "forward": (f[0] if f else 0)} for d, f in top],
    }
