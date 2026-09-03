"""Relative-volume consolidation: /activity, /vol-expansion/{symbol}, and the funnel gate
must all read the same number `compute_features()` already computes — no separate manual
SMA/z implementations left in activity/score.py or vol_expansion/metrics.py+engine.py."""

from __future__ import annotations

from app.analytics.engine import Klines
from app.storage.memory import STORE
from app.trading.activity.score import score_timeframe
from app.trading.features import compute_features
from app.trading.pipeline import build_snapshot
from app.trading.vol_expansion.engine import score_symbol

SYMBOL = "RVOLCHK_USDT"


def _kl(n: int = 60) -> Klines:
    """Synthetic Min15 bars with a varying, non-flat volume series (avoids a degenerate
    zero-stdev baseline) and a real final-bar spike, far enough in the past (base ts from
    2023) that no explicit slice_completed cutoff is needed relative to real wall-clock time."""
    o, h, low, c, v, t = [], [], [], [], [], []
    price = 100.0
    base = 1_700_000_000_000
    for i in range(n):
        move = 0.001 if i % 3 else -0.0007
        o.append(price)
        nxt = price * (1.0 + move)
        c.append(nxt)
        h.append(max(price, nxt) * 1.002)
        low.append(min(price, nxt) * 0.998)
        vol = 800.0 + (i % 5) * 40.0
        if i == n - 1:
            vol = 5000.0  # spike on the current/last bar
        v.append(vol)
        t.append(base + i * 900_000)
        price = nxt
    return Klines(interval="Min15", open=o, high=h, low=low, close=c, vol=v, amount=list(v), time=t)


def test_activity_relative_volume_matches_canonical_compute_features():
    kl = _kl()
    ts = kl.time[-1]
    expected = compute_features(SYMBOL, "15m", kl, ts)["values"]["relative_volume"]
    row = score_timeframe(SYMBOL, "15m", kl, ts)
    assert row is not None
    assert row["relativeVolume"] == expected


def test_vol_expansion_volume_ratio_matches_canonical_compute_features():
    kl = _kl()
    expected = compute_features(SYMBOL, "15m", kl, kl.time[-1])["values"]["relative_volume"]
    STORE.vol_expansion = {}
    STORE.klines = {SYMBOL: {"Min15": kl}}
    STORE.tickers[SYMBOL] = {"symbol": SYMBOL, "lastPrice": kl.close[-1]}
    row = score_symbol(STORE, SYMBOL, timeframe="15m")
    assert row is not None
    assert row["volumeRatio"] == expected


def test_funnel_snapshot_relative_volume_matches_canonical_compute_features():
    kl = _kl()
    ts = kl.time[-1]
    expected = compute_features(SYMBOL, "15m", kl, ts)["values"]["relative_volume"]
    snap = build_snapshot(SYMBOL, {"Min15": kl}, None, None, ts)
    assert snap is not None
    assert snap["values"]["relative_volume"] == expected


def test_all_three_consumers_agree_on_one_number():
    """The actual cross-page consistency claim: not just each vs canonical, but all three
    against each other, for the same symbol/timeframe/kline data."""
    kl = _kl()
    ts = kl.time[-1]
    activity_rvol = score_timeframe(SYMBOL, "15m", kl, ts)["relativeVolume"]

    STORE.vol_expansion = {}
    STORE.klines = {SYMBOL: {"Min15": kl}}
    STORE.tickers[SYMBOL] = {"symbol": SYMBOL, "lastPrice": kl.close[-1]}
    vol_expansion_ratio = score_symbol(STORE, SYMBOL, timeframe="15m")["volumeRatio"]

    funnel_rvol = build_snapshot(SYMBOL, {"Min15": kl}, None, None, ts)["values"]["relative_volume"]

    assert activity_rvol == vol_expansion_ratio == funnel_rvol
    assert activity_rvol != 1.0  # sanity: the fixture's spike actually moves the ratio


def test_activity_volume_zscore_traces_to_canonical_compute_features():
    kl = _kl()
    ts = kl.time[-1]
    raw_z = compute_features(SYMBOL, "15m", kl, ts)["values"]["volume_zscore"]
    expected_display = max(0.0, min(100.0, 50.0 + 12.5 * max(-4.0, min(4.0, raw_z))))
    row = score_timeframe(SYMBOL, "15m", kl, ts)
    assert row is not None
    assert row["volumeZscore"] == expected_display


def test_vol_expansion_volume_zscore_matches_canonical_raw_zscore():
    kl = _kl()
    expected = compute_features(SYMBOL, "15m", kl, kl.time[-1])["values"]["volume_zscore"]
    STORE.vol_expansion = {}
    STORE.klines = {SYMBOL: {"Min15": kl}}
    STORE.tickers[SYMBOL] = {"symbol": SYMBOL, "lastPrice": kl.close[-1]}
    row = score_symbol(STORE, SYMBOL, timeframe="15m")
    assert row is not None
    assert row["volumeZscore"] == expected


def test_vol_expansion_sparse_bars_stay_unavailable_not_fabricated():
    """This module's own 'fail closed on missing data' contract: below the old
    lookback+1=21-bar threshold, volumeRatio/volumeZscore/volume/avgVolume must stay None,
    not silently accept compute_features()'s neutral 1.0/0.0 fallback."""
    kl = _kl(n=10)
    STORE.vol_expansion = {}
    STORE.klines = {SYMBOL: {"Min15": kl}}
    STORE.tickers[SYMBOL] = {"symbol": SYMBOL, "lastPrice": kl.close[-1]}
    row = score_symbol(STORE, SYMBOL, timeframe="15m")
    assert row is not None
    assert row["volumeRatio"] is None
    assert row["volumeZscore"] is None
    assert row["volume"] is None
    assert row["avgVolume"] is None


def _rvol(series: list[float], window: int = 20) -> float:
    windowed = series[-window:]
    avg = sum(windowed) / window
    return series[-1] / avg


def test_relative_volume_uses_amount_not_contract_count_when_they_diverge():
    """Flat contract count + last-bar USDT spike: RVOL must follow amount, not vol."""
    n = 60
    o, h, low, c, vol, amt, t = [], [], [], [], [], [], []
    price = 100.0
    base = 1_700_000_000_000
    for i in range(n):
        o.append(price)
        nxt = price * (1.02 if i == n - 1 else 1.0005)
        c.append(nxt)
        h.append(max(price, nxt) * 1.001)
        low.append(min(price, nxt) * 0.999)
        contracts = 1000.0  # flat lot count even on the spike bar
        vol.append(contracts)
        notional = 100_000.0
        if i == n - 1:
            notional = 800_000.0  # USDT surge without extra contracts
        amt.append(notional)
        t.append(base + i * 900_000)
        price = nxt
    kl = Klines(interval="Min15", open=o, high=h, low=low, close=c, vol=vol, amount=amt, time=t)
    got = compute_features(SYMBOL, "15m", kl, t[-1])["values"]["relative_volume"]
    assert got == _rvol(amt)
    assert abs(got - _rvol(vol)) > 0.5
    assert got >= 3.0
    assert _rvol(vol) == 1.0


def test_volume_features_fail_closed_when_amount_missing():
    """Enough contract history is not a fallback: empty amount → UNAVAILABLE, not kl.vol RVOL."""
    kl = _kl()
    kl.amount = []
    vals = compute_features(SYMBOL, "15m", kl, kl.time[-1])["values"]
    assert vals["relative_volume"] is None
    assert vals["volume_ratio"] is None
    assert vals["volume_zscore"] is None
    assert vals["volume_class"] is None
    assert vals["volume_sma"] is None
    row = score_timeframe(SYMBOL, "15m", kl, kl.time[-1])
    assert row is not None
    assert row["relativeVolume"] is None


def test_volume_features_fail_closed_when_last_amount_is_zero():
    kl = _kl()
    kl.amount = list(kl.amount)
    kl.amount[-1] = 0.0
    vals = compute_features(SYMBOL, "15m", kl, kl.time[-1])["values"]
    assert vals["relative_volume"] is None
    assert vals["volume_class"] is None
    STORE.vol_expansion = {}
    STORE.klines = {SYMBOL: {"Min15": kl}}
    STORE.tickers[SYMBOL] = {"symbol": SYMBOL, "lastPrice": kl.close[-1]}
    row = score_symbol(STORE, SYMBOL, timeframe="15m")
    assert row is not None
    assert row["volumeRatio"] is None
    assert row["volume"] is None
    assert row["avgVolume"] is None
