"""key_ma_test (compute_features): configurable key-MA support/resistance test, computed
once in the canonical feature layer. Not a strategy/funnel gate — a filterable/sortable
dimension only. See app/config.py::key_ma_periods/key_ma_test_atr/key_ma_test_lookback_bars
and app/trading/features.py::key_ma_test/sma_series."""

from __future__ import annotations

from app.analytics.engine import Klines, ema
from app.trading.features import atr_abs, compute_features, key_ma_test, sma_series

SYMBOL = "MATEST_USDT"


def _kl(o, h, low, c, v=None) -> Klines:
    n = len(c)
    v = v or [1000.0] * n
    t = [1_700_000_000_000 + i * 900_000 for i in range(n)]
    return Klines(interval="Min15", open=o, high=h, low=low, close=c, vol=v, amount=v, time=t)


def test_price_testing_sma60_as_resistance():
    """80-bar smooth ramp 70->85 (so SMA60 settles near the ramp's own trajectory), then an
    8-bar tail closing in on the live SMA60 from below (target-4.0 ... target-0.05) — price
    approaching a rising SMA60 from below, i.e. testing it as resistance. Real ATR of this
    construction (h/low = close +/- 0.1) comes out to ~1.25, well above the raw offsets used
    for the last few tail bars, which is what puts them inside the 0.5-ATR test band."""
    ramp = [70.0 + 15.0 * i / 79 for i in range(80)]
    target = sma_series(ramp, 60)[-1]
    tail = [target - off for off in (4.0, 3.0, 2.0, 1.2, 0.6, 0.3, 0.12, 0.05)]
    closes = ramp + tail
    o = [closes[0]] + closes[:-1]
    h = [max(a, b) + 0.1 for a, b in zip(o, closes)]
    low = [min(a, b) - 0.1 for a, b in zip(o, closes)]
    atr = atr_abs(h, low, closes)
    assert atr > 0

    result = key_ma_test(
        closes,
        atr,
        keys=["SMA60"],
        threshold_atr=0.5,
        lookback_bars=5,
    )
    assert result is not None
    assert result["period"] == 60
    assert result["type"] == "SMA"
    assert result["role"] == "RESISTANCE_TEST"
    assert abs(result["distance_atr"]) < 0.5
    assert result["test_bars"] >= 2

    # compute_features() uses the full default key-MA set (EMA50/EMA60/EMA200/SMA60), so it
    # may pick a different (closer) MA than the SMA60-only call above — cross-check it
    # against key_ma_test() run with that same default set, not against `result` above.
    kl = _kl(o, h, low, closes)
    vals = compute_features(SYMBOL, "15m", kl, kl.time[-1])["values"]
    from app.config import get_settings

    settings = get_settings()
    expected_default = key_ma_test(
        closes,
        atr,
        keys=settings.key_ma_period_list,
        threshold_atr=settings.key_ma_test_atr,
        lookback_bars=settings.key_ma_test_lookback_bars,
    )
    assert vals["key_ma_test"] == expected_default
    assert expected_default is not None


def test_price_far_from_all_key_mas_returns_none():
    n = 260
    closes = [100.0 + 0.01 * i for i in range(n)]
    closes[-1] = closes[-2] * 1.5  # sudden large jump, far (in ATR terms) above every MA
    o = [closes[0]] + closes[:-1]
    h = [max(a, b) + 0.05 for a, b in zip(o, closes)]
    low = [min(a, b) - 0.05 for a, b in zip(o, closes)]
    atr = atr_abs(h, low, closes)
    assert atr > 0

    result = key_ma_test(
        closes,
        atr,
        keys=["EMA50", "EMA60", "EMA200", "SMA60"],
        threshold_atr=0.5,
        lookback_bars=5,
    )
    assert result is None

    kl = _kl(o, h, low, closes)
    vals = compute_features(SYMBOL, "15m", kl, kl.time[-1])["values"]
    assert vals["key_ma_test"] is None


def test_sma60_ema60_match_reference_calculation():
    closes = [100.0 + i * 0.5 + (2.0 if i % 7 == 0 else 0.0) for i in range(120)]
    o = [closes[0]] + closes[:-1]
    h = [max(a, b) + 0.1 for a, b in zip(o, closes)]
    low = [min(a, b) - 0.1 for a, b in zip(o, closes)]
    kl = _kl(o, h, low, closes)
    vals = compute_features(SYMBOL, "15m", kl, kl.time[-1])["values"]

    expected_sma60 = sum(closes[-60:]) / 60.0
    expected_ema60 = ema(closes, 60)[-1]
    assert vals["SMA60"] == expected_sma60
    assert vals["EMA60"] == expected_ema60


def test_key_ma_periods_default_excludes_fast_mas():
    from app.config import get_settings

    settings = get_settings()
    assert settings.key_ma_period_list == ["EMA50", "EMA60", "EMA200", "SMA60"]
    assert "EMA9" not in settings.key_ma_period_list
    assert "EMA21" not in settings.key_ma_period_list
    assert "SMA20" not in settings.key_ma_period_list
