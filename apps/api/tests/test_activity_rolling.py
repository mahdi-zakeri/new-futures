"""Tier B rolling anomaly view: on-demand, single-symbol, degrades gracefully, never fabricates."""

from __future__ import annotations

import pytest

from app.analytics.engine import Klines
from app.trading.activity.rolling import ROLLING_WINDOW, rolling_activity


def _series(interval: str, n: int, changes: list[float], *, base_vol: float = 1000.0) -> Klines:
    """`changes` cycles to length n. open is flat 100 so change_rate == the requested value exactly."""
    close = []
    px = 100.0
    for i in range(n):
        cr = changes[i % len(changes)]
        px = 100.0 * (1.0 + cr)
        close.append(px)
    opn = [100.0] * n
    high = [max(o, c) * 1.001 for o, c in zip(opn, close)]
    low = [min(o, c) * 0.999 for o, c in zip(opn, close)]
    vol = [base_vol] * n
    ts = list(range(n))
    return Klines(interval, ts, opn, high, low, close, vol, vol)


def test_anomaly_ratio_and_streak_hand_computed():
    # |change_rate| pattern: 0.01,0.01,0.05,0.05,0.05,0.01,0.01,0.01 -> mean = 0.025
    # ratio for 0.05 candles = 2.0 (>=1.5 threshold, streak); ratio for 0.01 = 0.4 (not streak)
    changes = [0.01, 0.01, 0.05, 0.05, 0.05, 0.01, 0.01, 0.01]
    kl = _series("Min15", 8, changes)
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",))
    tf = res["timeframes"]["15m"]
    assert tf["sampleSize"] == 8
    ratios = [p["anomalyRatio"] for p in tf["points"]]
    assert ratios[2] == pytest.approx(2.0)
    assert ratios[0] == pytest.approx(0.4)
    streaks = [p["streak"] for p in tf["points"]]
    assert streaks == [0, 0, 1, 2, 3, 0, 0, 0]
    assert tf["streak"]["best"] == 3
    assert tf["streak"]["current"] == 0


def test_degrades_gracefully_with_fewer_than_window_candles():
    kl = _series("Min15", 12, [0.01, -0.02, 0.03])
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, window=ROLLING_WINDOW, timeframes=("15m",))
    tf = res["timeframes"]["15m"]
    assert tf["sampleSize"] == 12  # real count, never padded/fabricated up to 100
    assert len(tf["points"]) == 12


def test_missing_timeframe_reports_null_not_fabricated():
    kl = _series("Min15", 20, [0.01])
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m", "1h"))
    assert res["timeframes"]["15m"] is not None
    assert res["timeframes"]["1h"] is None  # no Min60 source at all — never guessed


def test_volume_anomaly_ratio_computed_independently_of_price():
    kl = _series("Min15", 6, [0.01, 0.01, 0.01, 0.01, 0.01, 0.01])
    kl.vol[3] = 5000.0  # one volume spike among flat price changes
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",))
    pts = res["timeframes"]["15m"]["points"]
    assert pts[3]["volumeAnomalyRatio"] > pts[0]["volumeAnomalyRatio"]


def test_extra_timeframes_derived_from_native_sources_not_available_elsewhere():
    """3m/2h/3h/6h/12h/30m have no derivation anywhere else in the codebase (mtf.AGG_RULES
    doesn't cover them) — this module adds its own, scoped to itself only."""
    min1 = _series("Min1", 60, [0.001, -0.001])
    min15 = _series("Min15", 50, [0.01, -0.01])
    min60 = _series("Min60", 70, [0.02, -0.02])
    hour4 = _series("Hour4", 40, [0.03, -0.03])
    raw = {"Min1": min1, "Min15": min15, "Min60": min60, "Hour4": hour4}
    res = rolling_activity(
        "AAA_USDT",
        raw,
        min1.time[-1] + 60_000,
        timeframes=("3m", "30m", "2h", "3h", "6h", "12h"),
    )
    for tf in ("3m", "30m", "2h", "3h", "6h", "12h"):
        assert res["timeframes"][tf] is not None, f"{tf} should derive from native sources"
        assert res["timeframes"][tf]["sampleSize"] > 0


def test_accepts_raw_api_dicts_not_just_klines_objects():
    """Regression: found live against the real API. STORE.klines holds raw exchange payload
    dicts (per STORE.put_kline), not Klines objects — rolling_activity must normalize them
    itself rather than assuming the caller already converted them (enrich_klines/aggregate
    both require real Klines and raise AttributeError on a bare dict)."""
    kl = _series("Min15", 20, [0.01, -0.01])
    raw_dict = {
        "time": kl.time,
        "open": kl.open,
        "high": kl.high,
        "low": kl.low,
        "close": kl.close,
        "vol": kl.vol,
        "amount": kl.amount,
    }
    res = rolling_activity("AAA_USDT", {"Min15": raw_dict}, kl.time[-1] + 900_000, timeframes=("15m",))
    assert res["timeframes"]["15m"] is not None
    assert res["timeframes"]["15m"]["sampleSize"] == 20


def test_window_is_actually_applied_not_just_reported():
    kl = _series("Min15", 250, [0.01, -0.02, 0.03, -0.01])
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, window=100, timeframes=("15m",))
    tf = res["timeframes"]["15m"]
    assert tf["sampleSize"] == 100
    assert len(tf["points"]) == 100


# ---- Per-candle shape annotation: direction, shadow ratios, doji/hammer classification. ----


def _ohlc_series(interval: str, ohlc: list[tuple[float, float, float, float]]) -> Klines:
    """Explicit (o, h, low, c) per candle — needed here since hammer/doji/marubozu shapes can't
    be synthesized from a single change-rate value the way `_series()` does."""
    n = len(ohlc)
    opn = [o for o, _, _, _ in ohlc]
    high = [h for _, h, _, _ in ohlc]
    low = [low_ for _, _, low_, _ in ohlc]
    close = [c for _, _, _, c in ohlc]
    vol = [1000.0] * n
    ts = list(range(n))
    return Klines(interval, ts, opn, high, low, close, vol, vol)


def test_shape_values_equal_wick_pcts_directly():
    """Proves reuse, not reimplementation: bodyPct/upperShadowPct/lowerShadowPct on each point
    must equal wick_pcts()'s own output for that same candle, exactly."""
    from app.trading.features import wick_pcts

    candles = [(100.0, 101.2, 97.0, 101.0), (100.0, 100.5, 99.8, 99.9), (100.0, 100.0, 100.0, 100.0)]
    kl = _ohlc_series("Min15", candles)
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",))
    points = res["timeframes"]["15m"]["points"]
    for (o, h, low, c), p in zip(candles, points):
        body, upper, lower = wick_pcts(o, h, low, c)
        assert p["bodyPct"] == pytest.approx(round(body, 4))
        assert p["upperShadowPct"] == pytest.approx(round(upper, 4))
        assert p["lowerShadowPct"] == pytest.approx(round(lower, 4))


def test_perfect_doji_isDoji_and_ratios_none():
    kl = _ohlc_series("Min15", [(100.0, 101.0, 99.0, 100.0)])
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",))
    p = res["timeframes"]["15m"]["points"][0]
    assert p["bodyPct"] == 0.0
    assert p["isDoji"] is True
    assert p["shape"] == "DOJI"
    assert p["upperToBody"] is None
    assert p["lowerToBody"] is None
    assert p["totalShadowToBody"] is None
    assert p["direction"] == "FLAT"


def test_zero_range_candle_no_inf_or_nan():
    kl = _ohlc_series("Min15", [(100.0, 100.0, 100.0, 100.0)])
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",))
    p = res["timeframes"]["15m"]["points"][0]
    assert p["bodyPct"] == 0.0
    assert p["upperShadowPct"] == 0.0
    assert p["lowerShadowPct"] == 0.0
    assert p["isDoji"] is True
    assert p["upperToBody"] is None
    assert p["lowerToBody"] is None
    assert p["totalShadowToBody"] is None
    for v in (p["bodyPct"], p["upperShadowPct"], p["lowerShadowPct"]):
        assert v == v  # NaN != NaN; this fails if v were NaN
        assert v not in (float("inf"), float("-inf"))


def test_marubozu_no_shadows_normal_shape():
    kl = _ohlc_series("Min15", [(100.0, 105.0, 100.0, 105.0)])
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",))
    p = res["timeframes"]["15m"]["points"][0]
    assert p["isDoji"] is False
    assert p["shape"] == "NORMAL"
    assert p["upperToBody"] == 0.0
    assert p["lowerToBody"] == 0.0
    assert p["direction"] == "BULLISH"


def test_textbook_hammer_shape():
    # small body near the top, long lower shadow, negligible upper shadow.
    kl = _ohlc_series("Min15", [(100.0, 101.2, 97.0, 101.0)])
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",))
    p = res["timeframes"]["15m"]["points"][0]
    assert p["shape"] == "HAMMER_SHAPE"
    assert p["isDoji"] is False
    assert p["lowerToBody"] > 2.0
    assert p["direction"] == "BULLISH"


def test_textbook_inverted_hammer_shape():
    # small body near the bottom, long upper shadow, negligible lower shadow.
    kl = _ohlc_series("Min15", [(100.0, 103.0, 98.8, 99.0)])
    res = rolling_activity("AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",))
    p = res["timeframes"]["15m"]["points"][0]
    assert p["shape"] == "INVERTED_HAMMER_SHAPE"
    assert p["upperToBody"] > 2.0
    assert p["direction"] == "BEARISH"


def test_hammer_shape_plus_downtrend_yields_hammer_label():
    # 5 declining closes, then a hammer-shaped candle -> bullish-reversal HAMMER label.
    downtrend = [(100.0 - i, 100.3 - i, 99.7 - i, 99.9 - i) for i in range(5)]
    hammer = (94.9, 96.1, 91.9, 95.9)  # small body, long lower shadow, from a lower base
    kl = _ohlc_series("Min15", downtrend + [hammer])
    res = rolling_activity(
        "AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",), trend_lookback_bars=5
    )
    p = res["timeframes"]["15m"]["points"][-1]
    assert p["shape"] == "HAMMER_SHAPE"
    assert p["trendContext"] == "TREND_DOWN"
    assert p["label"] == "HAMMER"


def test_hammer_shape_plus_uptrend_yields_hanging_man_label():
    uptrend = [(100.0 + i, 100.3 + i, 99.7 + i, 100.1 + i) for i in range(5)]
    hammer = (105.1, 106.3, 102.1, 106.1)
    kl = _ohlc_series("Min15", uptrend + [hammer])
    res = rolling_activity(
        "AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",), trend_lookback_bars=5
    )
    p = res["timeframes"]["15m"]["points"][-1]
    assert p["shape"] == "HAMMER_SHAPE"
    assert p["trendContext"] == "TREND_UP"
    assert p["label"] == "HANGING_MAN"


def test_trend_context_unknown_when_window_too_short():
    kl = _ohlc_series("Min15", [(100.0, 101.2, 97.0, 101.0), (100.0, 101.2, 97.0, 101.0)])
    res = rolling_activity(
        "AAA_USDT", {"Min15": kl}, kl.time[-1] + 900_000, timeframes=("15m",), trend_lookback_bars=5
    )
    for p in res["timeframes"]["15m"]["points"]:
        assert p["trendContext"] == "UNKNOWN"
        assert p["label"] is None  # never guessed without a real trend basis


def test_shape_only_candle_no_combined_label_when_trend_is_range():
    flat = [(100.0, 100.3, 99.7, 100.0 + (0.0001 if i % 2 else -0.0001)) for i in range(5)]
    hammer = (99.9, 101.1, 96.9, 100.9)
    kl = _ohlc_series("Min15", flat + [hammer])
    res = rolling_activity(
        "AAA_USDT",
        {"Min15": kl},
        kl.time[-1] + 900_000,
        timeframes=("15m",),
        trend_lookback_bars=5,
        trend_min_change_pct=0.01,
    )
    p = res["timeframes"]["15m"]["points"][-1]
    assert p["shape"] == "HAMMER_SHAPE"
    assert p["trendContext"] == "RANGE"
    assert p["label"] is None


# ---- 3m (and sibling derived-timeframe) wall-clock alignment ----


def test_3m_aggregation_trims_to_wall_clock_boundary():
    from app.trading.activity.rolling import _trim_to_wall_clock_boundary

    # First bar at minute :01 (60s bars) -> not divisible by 3 -> must drop 2 leading bars so
    # the retained series starts at minute :03.
    n = 30
    ts = [60 + i * 60 for i in range(n)]  # :01, :02, :03, ... (epoch minute 1 = 00:01:00)
    kl = Klines("Min1", ts, [100.0] * n, [101.0] * n, [99.0] * n, [100.0] * n, [1.0] * n, [1.0] * n)
    trimmed = _trim_to_wall_clock_boundary(kl, 3, 60)
    assert (trimmed.time[0] // 60) % 3 == 0
    assert trimmed.time[0] == ts[2]
    assert len(trimmed.time) == n - 2


def test_3m_aggregation_no_trim_when_already_aligned():
    from app.trading.activity.rolling import _trim_to_wall_clock_boundary

    n = 30
    ts = [180 + i * 60 for i in range(n)]  # starts at minute :03, already aligned to a 3m boundary
    kl = Klines("Min1", ts, [100.0] * n, [101.0] * n, [99.0] * n, [100.0] * n, [1.0] * n, [1.0] * n)
    trimmed = _trim_to_wall_clock_boundary(kl, 3, 60)
    assert trimmed.time == ts
    assert trimmed is kl


def test_3m_output_candles_start_on_wall_clock_boundary_end_to_end():
    n = 90
    ts = [61 + i * 60 for i in range(n)]  # first bar minute :01 -> misaligned by construction
    min1 = Klines("Min1", ts, [100.0] * n, [101.0] * n, [99.0] * n, [100.0] * n, [1000.0] * n, [1000.0] * n)
    res = rolling_activity("AAA_USDT", {"Min1": min1}, ts[-1] * 1000 + 60_000, timeframes=("3m",))
    # No direct access to the aggregated candle timestamps from this payload (points don't carry
    # `t`), so assert indirectly via the trim helper feeding the same rule this call uses.
    from app.trading.activity.rolling import _trim_to_wall_clock_boundary

    aligned = _trim_to_wall_clock_boundary(min1, 3, 60)
    assert (aligned.time[0] // 60) % 3 == 0
    assert res["timeframes"]["3m"] is not None
    assert res["timeframes"]["3m"]["sampleSize"] > 0
