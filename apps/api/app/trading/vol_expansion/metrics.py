"""Pure volatility-expansion metrics from closed OHLC. Fail closed on missing data."""

from __future__ import annotations

import math
from typing import Any

from app.analytics.engine import Klines, atr_pct, mean

EPS = 1e-12


def _finite(x: float | None) -> bool:
    return x is not None and math.isfinite(x)


def bar_abs_change(o: float, c: float) -> float | None:
    if o <= 0 or c <= 0:
        return None
    return abs(c / o - 1.0)


def bar_signed_change(o: float, c: float) -> float | None:
    if o <= 0 or c <= 0:
        return None
    return c / o - 1.0


def bar_range_pct(o: float, h: float, low: float) -> float | None:
    if o <= 0:
        return None
    return (h - low) / o


def abs_changes(kl: Klines) -> list[float]:
    out: list[float] = []
    for o, c in zip(kl.open, kl.close):
        v = bar_abs_change(float(o or 0), float(c or 0))
        if v is not None:
            out.append(v)
    return out


def signed_changes(kl: Klines) -> list[float]:
    out: list[float] = []
    for o, c in zip(kl.open, kl.close):
        v = bar_signed_change(float(o or 0), float(c or 0))
        if v is not None:
            out.append(v)
    return out


def avg_absolute_change(kl: Klines, n: int | None = None) -> float | None:
    xs = abs_changes(kl)
    if n is not None:
        xs = xs[-n:] if len(xs) >= n else []
    if len(xs) < 3:
        return None
    return mean(xs)


def volatility_ratio(current: float | None, baseline: float | None) -> float | None:
    if not _finite(current) or not _finite(baseline) or baseline is None or baseline <= EPS:
        return None
    return float(current) / float(baseline)


def directional_efficiency(kl: Klines, n: int = 20) -> dict[str, Any]:
    """|net close-to-close| / sum(|bar closes|). Low = noisy range; high = directional."""
    c = [float(x) for x in kl.close if x and float(x) > 0]
    if len(c) < max(4, n // 2):
        return {"status": "UNAVAILABLE", "efficiency": None, "net": None, "total": None}
    window = c[-n:] if len(c) >= n else c
    if window[0] <= 0:
        return {"status": "UNAVAILABLE", "efficiency": None, "net": None, "total": None}
    net = window[-1] / window[0] - 1.0
    total = 0.0
    for a, b in zip(window, window[1:]):
        if a > 0 and b > 0:
            total += abs(b / a - 1.0)
    if total <= EPS:
        return {"status": "AVAILABLE", "efficiency": 0.0, "net": net, "total": 0.0}
    return {
        "status": "AVAILABLE",
        "efficiency": abs(net) / total,
        "net": net,
        "total": total,
    }


def window_avg_abs_from_series(abs_rets: list[float], bars: int) -> float | None:
    if bars < 3 or len(abs_rets) < bars:
        return None
    return mean(abs_rets[-bars:])


def compression_signal(
    kl: Klines,
    *,
    lookback_bars: int = 20,
    atr_period: int = 14,
    below_avg_factor: float = 0.75,
    trend_down_factor: float = 0.80,
) -> dict[str, Any]:
    """Direction-agnostic pre-breakout warning: ATR_percentage — the exact same formula (and
    default 14-period) as `atr_pct()` in app.analytics.engine, which features.py's own
    `ATR_percentage` field and its `vol_series` percentile computation already use — re-derived
    at each of the last `lookback_bars` closed-bar closes (trailing `atr_period`-bar window
    ending at that bar), instead of just the current single value. No second ATR formula.

    Fires when the recent half of that ATR% series is BOTH (a) below the whole window's own
    average (currently quiet, not just declining from a still-elevated level) and (b) below the
    older half's average (genuinely trending down across the window, not one quiet bar). No
    prior rally/pump is assumed or required — a narrowing range ahead of a breakdown
    continuation is treated the same as one ahead of a breakout.

    `kl` must already be closed-bar-only (see engine.py::_kl's slice_completed).

    Returns {"active": bool | None, "ratio": float | None}. `ratio` = newer-half ATR% avg /
    older-half ATR% avg (lower = more compressed). Both are None — graceful "unknown", not a
    guessed False — when fewer than `lookback_bars + atr_period` closed bars are available
    (e.g. a recently-listed contract): re-deriving ATR% needs `atr_period` bars of warmup
    *before* the first point in the lookback window, same as atr_pct() needs for a single value.
    """
    if lookback_bars < 4 or atr_period < 2:
        return {"active": None, "ratio": None}
    n = min(len(kl.high), len(kl.low), len(kl.close))
    if n < lookback_bars + atr_period + 1:
        return {"active": None, "ratio": None}
    h, low, c = kl.high[:n], kl.low[:n], kl.close[:n]
    series = [atr_pct(h[: i + 1], low[: i + 1], c[: i + 1], period=atr_period) for i in range(n - lookback_bars, n)]
    if any(v <= EPS for v in series):
        # atr_pct() returns 0.0 (not None) on its own insufficient-data path — treat that the
        # same way here: unknown, not a false "compressing".
        return {"active": None, "ratio": None}
    half = lookback_bars // 2
    older_avg = mean(series[:half])
    newer_avg = mean(series[-half:])
    window_avg = mean(series)
    if older_avg <= EPS or window_avg <= EPS:
        return {"active": None, "ratio": None}
    ratio = newer_avg / older_avg
    below_avg = newer_avg <= window_avg * below_avg_factor
    trending_down = newer_avg <= older_avg * trend_down_factor
    return {"active": bool(below_avg and trending_down), "ratio": round(ratio, 4)}


# Oldest → newest. Matches _horizon_vols keys (includes 3D; 30D is longer than 7D).
LADDER_OLDEST_FIRST = ("30D", "7D", "3D", "24h", "12h", "6h", "1h")
# Shorter timeframe → higher weight. Keys match LADDER_OLDEST_FIRST.
DEFAULT_TF_DECAY_WEIGHTS: dict[str, float] = {
    "1h": 1.00,
    "6h": 0.85,
    "12h": 0.70,
    "24h": 0.55,
    "3D": 0.40,
    "7D": 0.25,
    "30D": 0.15,
}


def weighted_mean(pairs: list[tuple[float, float]]) -> float | None:
    """Weighted average; renormalize over pairs with positive weight. Empty → None."""
    mass = 0.0
    acc = 0.0
    for value, weight in pairs:
        if not math.isfinite(value) or not math.isfinite(weight) or weight <= 0:
            continue
        acc += value * weight
        mass += weight
    if mass <= EPS:
        return None
    return acc / mass


def momentum_flow_pct(composite: float | None) -> float | None:
    if not _finite(composite):
        return None
    return max(-100.0, min(300.0, (float(composite) - 1.0) * 100.0))


def acceleration_ladder(
    vols: dict[str, float | None],
    *,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Full-ladder composite ratio vs longest available baseline; consecutive changes kept for API."""
    wtab = weights or DEFAULT_TF_DECAY_WEIGHTS
    order = [k for k in LADDER_OLDEST_FIRST if k in vols]
    series = [(k, vols[k]) for k in order if _finite(vols.get(k))]
    changes: list[dict[str, Any]] = []
    for i in range(1, len(series)):
        a_k, a_v = series[i - 1]
        b_k, b_v = series[i]
        if a_v and a_v > EPS and b_v is not None:
            changes.append({"from": a_k, "to": b_k, "delta": float(b_v) - float(a_v), "ratio": float(b_v) / float(a_v)})
    accel = None
    if len(changes) >= 2:
        d1 = changes[-1]["delta"]
        d0 = changes[-2]["delta"]
        accel = float(d1) - float(d0)

    available = {k: float(v) for k, v in series if v is not None and float(v) > EPS}
    baseline_key = next((k for k in LADDER_OLDEST_FIRST if k in available), None)
    rung_ratios: list[dict[str, Any]] = []
    weighted: list[tuple[float, float]] = []
    if baseline_key is not None:
        base = available[baseline_key]
        for k in LADDER_OLDEST_FIRST:
            if k == baseline_key or k not in available:
                continue
            w = float(wtab.get(k) or 0.0)
            if w <= 0:
                continue
            ratio = available[k] / base
            rung_ratios.append({"rung": k, "baseline": baseline_key, "ratio": ratio, "weight": w})
            weighted.append((ratio, w))
    composite = weighted_mean(weighted)
    accelerating = bool(composite is not None and composite > 1.05)
    return {
        "series": series,
        "changes": changes,
        "acceleration": accel,
        "accelerating": accelerating,
        "composite": composite,
        "rungRatios": rung_ratios,
        "baselineRung": baseline_key,
    }


def price_change_across(kl: Klines, bars: int) -> float | None:
    c = [float(x) for x in kl.close if x and float(x) > 0]
    if len(c) <= bars or c[-(bars + 1)] <= 0:
        return None
    return c[-1] / c[-(bars + 1)] - 1.0


def hl_range_across(kl: Klines, bars: int) -> float | None:
    if len(kl.close) < bars or not kl.high or not kl.low:
        return None
    hi = max(float(x) for x in kl.high[-bars:])
    lo = min(float(x) for x in kl.low[-bars:])
    base = float(kl.close[-(bars)] or 0)
    if base <= 0:
        return None
    return (hi - lo) / base


def mtf_direction_agreement(signed_by_tf: dict[str, float | None]) -> dict[str, Any]:
    votes = {k: v for k, v in signed_by_tf.items() if _finite(v) and abs(float(v)) > 0.001}
    if len(votes) < 2:
        return {"status": "UNAVAILABLE", "bias": "NEUTRAL", "agreement": None, "votes": votes}
    ups = sum(1 for v in votes.values() if float(v) > 0)
    dns = sum(1 for v in votes.values() if float(v) < 0)
    n = len(votes)
    if ups >= max(2, (n + 1) // 2) and ups > dns:
        bias = "LONG_BIAS"
        agreement = ups / n
    elif dns >= max(2, (n + 1) // 2) and dns > ups:
        bias = "SHORT_BIAS"
        agreement = dns / n
    else:
        bias = "NEUTRAL"
        agreement = max(ups, dns) / n if n else 0.0
    return {"status": "AVAILABLE", "bias": bias, "agreement": agreement, "votes": votes}


def oi_regime(price_chg: float | None, oi_chg: float | None) -> str | None:
    """Analytical regime label only — not a fact about positioning."""
    if not _finite(price_chg) or not _finite(oi_chg):
        return None
    p, o = float(price_chg), float(oi_chg)
    if abs(p) < 0.001 or abs(o) < 0.001:
        return "FLAT"
    if p > 0 and o > 0:
        return "POTENTIAL_NEW_LONGS"
    if p < 0 and o > 0:
        return "POTENTIAL_NEW_SHORTS"
    if p > 0 and o < 0:
        return "POTENTIAL_SHORT_COVERING"
    if p < 0 and o < 0:
        return "POTENTIAL_LONG_UNWIND"
    return "MIXED"
