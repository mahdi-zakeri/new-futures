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
