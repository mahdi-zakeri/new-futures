"""Tier B: on-demand, single-symbol, multi-timeframe rolling anomaly view.

Never precomputed for the whole universe, never called from the ingest cycle — only from the
per-symbol `/activity/{symbol}/rolling` route, scoped to exactly the one symbol being viewed.
"""

from __future__ import annotations

from typing import Any

from app.analytics.engine import Klines
from app.trading.features import TF_MAP
from app.trading.mtf import aggregate, enrich_klines, slice_completed

ROLLING_TFS = ("1m", "3m", "5m", "15m", "30m", "1h", "2h", "3h", "4h", "6h", "8h", "12h", "1d")
ROLLING_WINDOW = 100
DEFAULT_STREAK_THRESHOLD = 1.5

# TF_MAP/mtf.AGG_RULES cover 1m/5m/15m/1h/4h/8h/1d natively. 3m/30m/2h/3h/6h/12h have no
# derivation anywhere else in the codebase — added here, scoped to this module only, so
# strategies/replay/backtest (which import the shared AGG_RULES directly) are never affected.
_EXTRA_TF_NAMES: dict[str, str] = {"3m": "Min3", "2h": "Hour2", "3h": "Hour3", "6h": "Hour6", "12h": "Hour12"}
_EXTRA_AGG_RULES: tuple[tuple[str, str, int], ...] = (
    ("Min1", "Min3", 3),
    ("Min15", "Min30", 2),
    ("Min60", "Hour2", 2),
    ("Min60", "Hour3", 3),
    ("Min60", "Hour6", 6),
    ("Hour4", "Hour12", 3),
)


def _tf_to_ourbit(tf: str) -> str:
    return TF_MAP.get(tf) or _EXTRA_TF_NAMES.get(tf) or tf


def _prepare_klines(raw: dict[str, Klines]) -> dict[str, Klines]:
    """Native + mtf's own AGG_RULES first (Min5/Min15/Min60/Hour4/Hour8/Day1, whatever sources
    allow), then this module's extra rules for the timeframes nothing else in the codebase
    derives. Reuses `mtf.aggregate()` verbatim — no new aggregation math."""
    out = enrich_klines(dict(raw))
    for src, dst, factor in _EXTRA_AGG_RULES:
        if dst in out:
            continue
        src_kl = out.get(src)
        if not src_kl or len(src_kl.close) < factor * 10:
            continue
        out[dst] = aggregate(src_kl, factor, dst)
    return out


def _closed(kl: Klines | None, ts_ms: int) -> Klines | None:
    if not kl:
        return None
    out = slice_completed({kl.interval: kl}, ts_ms).get(kl.interval)
    return out if out and out.close else None


def _rolling_series(values: list[float], volumes: list[float], *, streak_threshold: float) -> dict[str, Any]:
    """`values` = signed change-rate per candle, oldest first, already sliced to the window.
    anomaly ratio = |change_rate| / mean(|change_rate|) over this same window (ratio-to-mean,
    matching vol_expansion's convention — not a z-score). Same treatment for volume."""
    n = len(values)
    if n == 0:
        return {"sampleSize": 0, "points": [], "streak": {"current": 0, "best": 0, "direction": None}}

    abs_vals = [abs(v) for v in values]
    mean_abs = sum(abs_vals) / n
    vol_abs = [abs(v) for v in volumes]
    mean_vol = (sum(vol_abs) / len(vol_abs)) if vol_abs else None

    points: list[dict[str, Any]] = []
    streak = 0
    best_streak = 0
    for i in range(n):
        anomaly = (abs_vals[i] / mean_abs) if mean_abs > 1e-12 else None
        vol_anomaly = (vol_abs[i] / mean_vol) if (mean_vol is not None and mean_vol > 1e-12 and i < len(vol_abs)) else None
        above = anomaly is not None and anomaly >= streak_threshold
        streak = streak + 1 if above else 0
        best_streak = max(best_streak, streak)
        points.append(
            {
                "changeRate": round(values[i], 6),
                "anomalyRatio": round(anomaly, 4) if anomaly is not None else None,
                "volumeAnomalyRatio": round(vol_anomaly, 4) if vol_anomaly is not None else None,
                "streak": streak,
            }
        )
    direction = None
    if streak > 0:
        direction = "up" if values[-1] > 0 else "down" if values[-1] < 0 else None
    return {"sampleSize": n, "points": points, "streak": {"current": streak, "best": best_streak, "direction": direction}}


def rolling_activity(
    symbol: str,
    raw_klines: dict[str, Klines],
    ts_ms: int,
    *,
    window: int = ROLLING_WINDOW,
    streak_threshold: float = DEFAULT_STREAK_THRESHOLD,
    timeframes: tuple[str, ...] = ROLLING_TFS,
) -> dict[str, Any]:
    """`raw_klines` keyed by Ourbit interval name (e.g. `STORE.klines[symbol]`). Per-timeframe
    rolling-window (last `window` closed candles) signed change-rate, its anomaly ratio,
    matching volume anomaly ratio, and a streak counter — for as many of `timeframes` as have
    data. Degrades gracefully: uses whatever history exists (reports the real `sampleSize`,
    down to 0), never fabricates a full window that isn't there."""
    normalized = {iv: (kl if isinstance(kl, Klines) else Klines.from_api(iv, kl)) for iv, kl in raw_klines.items() if kl}
    prepared = _prepare_klines(normalized)
    out: dict[str, Any] = {"symbol": symbol, "asOfTs": ts_ms, "window": window, "timeframes": {}}
    for tf in timeframes:
        closed = _closed(prepared.get(_tf_to_ourbit(tf)), ts_ms)
        if not closed:
            out["timeframes"][tf] = None
            continue
        tail_o = closed.open[-window:]
        tail_c = closed.close[-window:]
        tail_v_raw = closed.vol[-window:] if closed.vol else []
        values = [(float(c) / float(o) - 1.0) if float(o or 0) > 0 else 0.0 for o, c in zip(tail_o, tail_c)]
        volumes = [float(x) if x is not None else 0.0 for x in tail_v_raw]
        out["timeframes"][tf] = _rolling_series(values, volumes, streak_threshold=streak_threshold)
    return out
