"""Tier B: on-demand, single-symbol, multi-timeframe rolling anomaly view.

Never precomputed for the whole universe, never called from the ingest cycle — only from the
per-symbol `/activity/{symbol}/rolling` route, scoped to exactly the one symbol being viewed.
"""

from __future__ import annotations

from typing import Any

from app.analytics.engine import Klines
from app.trading.candle_shape import (
    DEFAULT_DOJI_BODY_PCT,
    DEFAULT_HAMMER_MAX_BODY_PCT,
    DEFAULT_HAMMER_MAX_OPPOSITE_SHADOW_PCT,
    DEFAULT_HAMMER_MIN_SHADOW_TO_BODY,
    DEFAULT_TREND_LOOKBACK_BARS,
    DEFAULT_TREND_MIN_CHANGE_PCT,
    annotate_candle,
)
from app.trading.features import TF_MAP
from app.trading.mtf import aggregate, enrich_klines, slice_completed

ROLLING_TFS = ("1m", "3m", "5m", "15m", "30m", "1h", "2h", "3h", "4h", "6h", "8h", "12h", "1d")
ROLLING_WINDOW = 100
DEFAULT_STREAK_THRESHOLD = 1.5

# Per-candle shape annotation — descriptive/filterable only, no strategy wiring (see
# config.py's candle_shape_* comment for the full rationale). Classifier itself
# (candle_direction/candle_shape/trend_context/combined_label) and its threshold defaults now
# live in app/trading/candle_shape.py — a shared module also used by the candle drill-down
# explorer (app/api/trading.py's /candle-shapes route), so there is exactly one definition of
# "hammer shape"/"doji" in this codebase, not one per feature.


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
# Real per-bar seconds for each source interval above — known/fixed, never inferred from
# fetched data (a synthetic/gappy series' own time deltas would be meaningless). Used only by
# _trim_to_wall_clock_boundary() below.
_SRC_BAR_SECONDS: dict[str, int] = {"Min1": 60, "Min15": 900, "Min60": 3600, "Hour4": 14400}


def _tf_to_ourbit(tf: str) -> str:
    return TF_MAP.get(tf) or _EXTRA_TF_NAMES.get(tf) or tf


def _trim_to_wall_clock_boundary(kl: Klines, factor: int, bar_seconds: int) -> Klines:
    """Ourbit's kline response starts wherever its paging window happens to begin, not
    necessarily on a wall-clock boundary divisible by `factor` bars — confirmed empirically
    against a real fetch during this feature's investigation (2000 Min1 bars returned; 2000 is
    not a multiple of 3, so the first bar's alignment to a :00/:03/:06 boundary depends on the
    wall-clock minute at fetch time, not on anything guaranteed by the API or this code).
    `aggregate()` groups in fixed blocks of `factor` starting at index 0, so an unaligned first
    bar silently offsets every resulting coarser candle (e.g. 3m candles starting at :01/:04/:07
    instead of :00/:03/:06 — a mismatch against what a chart would draw). This drops only the
    minimum leading bars needed to reach the next boundary — never trims from the end, since
    those are the most recent, most relevant candles."""
    if not kl.time:
        return kl
    unit_index = int(kl.time[0]) // bar_seconds
    offset = unit_index % factor
    if offset == 0:
        return kl
    drop = factor - offset
    if drop >= len(kl.time):
        return kl
    return Klines(
        kl.interval,
        kl.time[drop:],
        kl.open[drop:],
        kl.high[drop:],
        kl.low[drop:],
        kl.close[drop:],
        kl.vol[drop:],
        kl.amount[drop:] if kl.amount else [],
    )


def _prepare_klines(raw: dict[str, Klines]) -> dict[str, Klines]:
    """Native + mtf's own AGG_RULES first (Min5/Min15/Min60/Hour4/Hour8/Day1, whatever sources
    allow), then this module's extra rules for the timeframes nothing else in the codebase
    derives. Reuses `mtf.aggregate()` verbatim — no new aggregation math. Each source is first
    trimmed to a wall-clock-aligned start (_trim_to_wall_clock_boundary) so the derived candles
    land on the boundaries a chart actually draws, not an arbitrary paging-window offset."""
    out = enrich_klines(dict(raw))
    for src, dst, factor in _EXTRA_AGG_RULES:
        if dst in out:
            continue
        src_kl = out.get(src)
        if not src_kl or len(src_kl.close) < factor * 10:
            continue
        bar_seconds = _SRC_BAR_SECONDS.get(src)
        aligned = _trim_to_wall_clock_boundary(src_kl, factor, bar_seconds) if bar_seconds else src_kl
        out[dst] = aggregate(aligned, factor, dst)
    return out


def _closed(kl: Klines | None, ts_ms: int) -> Klines | None:
    if not kl:
        return None
    out = slice_completed({kl.interval: kl}, ts_ms).get(kl.interval)
    return out if out and out.close else None


def _rolling_series(
    values: list[float],
    volumes: list[float],
    opens: list[float],
    highs: list[float],
    lows: list[float],
    closes: list[float],
    *,
    streak_threshold: float,
    doji_body_pct: float = DEFAULT_DOJI_BODY_PCT,
    hammer_max_body_pct: float = DEFAULT_HAMMER_MAX_BODY_PCT,
    hammer_min_shadow_to_body: float = DEFAULT_HAMMER_MIN_SHADOW_TO_BODY,
    hammer_max_opposite_shadow_pct: float = DEFAULT_HAMMER_MAX_OPPOSITE_SHADOW_PCT,
    trend_lookback_bars: int = DEFAULT_TREND_LOOKBACK_BARS,
    trend_min_change_pct: float = DEFAULT_TREND_MIN_CHANGE_PCT,
) -> dict[str, Any]:
    """`values` = signed change-rate per candle, oldest first, already sliced to the window.
    anomaly ratio = |change_rate| / mean(|change_rate|) over this same window (ratio-to-mean,
    matching vol_expansion's convention — not a z-score). Same treatment for volume.

    `opens`/`highs`/`lows`/`closes` are the same window's raw OHLC, same length/order as
    `values` — used only for the per-candle shape annotation (direction, shadow ratios, shape,
    trend context, combined label). body/upper/lower are wick_pcts() verbatim, never
    reimplemented; see candle_shape.py."""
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

        shape_fields = annotate_candle(
            opens[i],
            highs[i],
            lows[i],
            closes[i],
            closes,
            i,
            doji_body_pct=doji_body_pct,
            hammer_max_body_pct=hammer_max_body_pct,
            hammer_min_shadow_to_body=hammer_min_shadow_to_body,
            hammer_max_opposite_shadow_pct=hammer_max_opposite_shadow_pct,
            trend_lookback_bars=trend_lookback_bars,
            trend_min_change_pct=trend_min_change_pct,
        )

        points.append(
            {
                "changeRate": round(values[i], 6),
                "anomalyRatio": round(anomaly, 4) if anomaly is not None else None,
                "volumeAnomalyRatio": round(vol_anomaly, 4) if vol_anomaly is not None else None,
                "streak": streak,
                **shape_fields,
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
    doji_body_pct: float = DEFAULT_DOJI_BODY_PCT,
    hammer_max_body_pct: float = DEFAULT_HAMMER_MAX_BODY_PCT,
    hammer_min_shadow_to_body: float = DEFAULT_HAMMER_MIN_SHADOW_TO_BODY,
    hammer_max_opposite_shadow_pct: float = DEFAULT_HAMMER_MAX_OPPOSITE_SHADOW_PCT,
    trend_lookback_bars: int = DEFAULT_TREND_LOOKBACK_BARS,
    trend_min_change_pct: float = DEFAULT_TREND_MIN_CHANGE_PCT,
) -> dict[str, Any]:
    """`raw_klines` keyed by Ourbit interval name (e.g. `STORE.klines[symbol]`). Per-timeframe
    rolling-window (last `window` closed candles) signed change-rate, its anomaly ratio,
    matching volume anomaly ratio, a streak counter, and a per-candle shape annotation
    (direction, shadow-to-body ratios, doji/hammer-shape classification, trend context — see
    config.py's candle_shape_* settings) — for as many of `timeframes` as have data. Degrades
    gracefully: uses whatever history exists (reports the real `sampleSize`, down to 0), never
    fabricates a full window that isn't there.

    3m alignment note: 3m is derived from Min1 via mtf.aggregate(), which groups bars in fixed
    blocks of 3 starting at index 0 of whatever Min1 slice it's given — so a naive aggregation
    aligns to wall-clock :00/:03/:06 boundaries only if that Min1 slice itself starts on a
    minute divisible by 3. Verified against a real fetch: Ourbit returns a fixed 2000-bar Min1
    page (2000 mod 3 = 2), so the first bar's alignment depends on the wall-clock minute at
    fetch time, not on anything the API guarantees — confirmed NOT reliably aligned by
    construction. Fixed here (not just documented): _prepare_klines() trims each source series
    to the next wall-clock-aligned bar before aggregating (_trim_to_wall_clock_boundary(),
    above) — same fix applied uniformly to every derived timeframe in _EXTRA_AGG_RULES
    (30m/2h/3h/6h/12h have the identical root cause, not just 3m), not a special case for 3m
    alone.
    """
    normalized = {iv: (kl if isinstance(kl, Klines) else Klines.from_api(iv, kl)) for iv, kl in raw_klines.items() if kl}
    prepared = _prepare_klines(normalized)
    out: dict[str, Any] = {"symbol": symbol, "asOfTs": ts_ms, "window": window, "timeframes": {}}
    for tf in timeframes:
        closed = _closed(prepared.get(_tf_to_ourbit(tf)), ts_ms)
        if not closed:
            out["timeframes"][tf] = None
            continue
        tail_o = closed.open[-window:]
        tail_h = closed.high[-window:]
        tail_l = closed.low[-window:]
        tail_c = closed.close[-window:]
        tail_v_raw = closed.vol[-window:] if closed.vol else []
        values = [(float(c) / float(o) - 1.0) if float(o or 0) > 0 else 0.0 for o, c in zip(tail_o, tail_c)]
        volumes = [float(x) if x is not None else 0.0 for x in tail_v_raw]
        opens = [float(x) for x in tail_o]
        highs = [float(x) for x in tail_h]
        lows = [float(x) for x in tail_l]
        closes = [float(x) for x in tail_c]
        out["timeframes"][tf] = _rolling_series(
            values,
            volumes,
            opens,
            highs,
            lows,
            closes,
            streak_threshold=streak_threshold,
            doji_body_pct=doji_body_pct,
            hammer_max_body_pct=hammer_max_body_pct,
            hammer_min_shadow_to_body=hammer_min_shadow_to_body,
            hammer_max_opposite_shadow_pct=hammer_max_opposite_shadow_pct,
            trend_lookback_bars=trend_lookback_bars,
            trend_min_change_pct=trend_min_change_pct,
        )
    return out
