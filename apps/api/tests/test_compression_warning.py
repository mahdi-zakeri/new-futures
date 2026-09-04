"""compressionWarning: direction-agnostic pre-breakout annotation (vol_expansion.metrics::
compression_signal). Separate call path from classify_state()/score_breakdown() — additive
only, does not read or write `signalState`/`signalScore`. See app/trading/vol_expansion/
metrics.py::compression_signal for the definition: ATR_percentage — the exact same formula
(atr_pct() from app.analytics.engine, period=14) features.py's own ATR_percentage field and
vol_series use for the current bar — re-derived at each of the last `lookback_bars` (default
20) closed 1h-bar closes. Fires when the recent half of that ATR% series is both below the
whole window's own average AND below the older half's average (genuinely trending down, not
just a single quiet bar). Graceful None ("unknown"), never a guessed False, when there aren't
enough closed bars (lookback_bars + atr_period + 1 = 35 by default) to evaluate."""

from __future__ import annotations

from app.analytics.engine import Klines
from app.storage.memory import STORE
from app.trading.vol_expansion.engine import score_symbol
from app.trading.vol_expansion.metrics import compression_signal


def _klines(highs: list[float], lows: list[float], closes: list[float]) -> Klines:
    n = len(closes)
    t = [1_700_000_000_000 + i * 3_600_000 for i in range(n)]
    return Klines(interval="Min60", open=closes, high=highs, low=lows, close=closes, vol=[1000.0] * n, amount=[1000.0] * n, time=t)


def _flat_noisy_series(n: int, price: float = 100.0, half_range_pct: float = 0.01) -> Klines:
    """Ordinary noise: constant-magnitude bar range around a flat, unchanging close — true
    range stays roughly constant across the whole series, so its rolling-ATR% must NOT trend
    down. Close is held flat (no gaps) so true range is driven by (high-low) alone."""
    h, low, c = [], [], []
    for i in range(n):
        c.append(price)
        h.append(price + half_range_pct * price * (1.0 if i % 2 == 0 else 0.8))
        low.append(price - half_range_pct * price * (1.0 if i % 2 == 0 else 0.8))
    return _klines(h, low, c)


def _narrowing_series(n: int, price: float = 100.0, start_pct: float = 0.08, end_pct: float = 0.003) -> Klines:
    """Bar range shrinks smoothly from start_pct to end_pct of price across the series. Close
    held flat at `price` throughout, so true range is (high-low) each bar — no gap noise."""
    h, low, c = [], [], []
    for i in range(n):
        frac = i / max(1, n - 1)
        half = price * (start_pct - (start_pct - end_pct) * frac) / 2
        c.append(price)
        h.append(price + half)
        low.append(price - half)
    return _klines(h, low, c)


def _expanding_series(n: int, price: float = 100.0, start_pct: float = 0.003, end_pct: float = 0.08) -> Klines:
    """Bar range widens smoothly — the opposite of compression."""
    h, low, c = [], [], []
    for i in range(n):
        frac = i / max(1, n - 1)
        half = price * (start_pct + (end_pct - start_pct) * frac) / 2
        c.append(price)
        h.append(price + half)
        low.append(price - half)
    return _klines(h, low, c)


# Default lookback_bars(20) + atr_period(14) + 1 = 35 closed bars needed to evaluate at all.
MIN_BARS = 35


def test_narrowing_series_fires_compression_warning():
    kl = _narrowing_series(MIN_BARS)
    result = compression_signal(kl)
    assert result["active"] is True
    assert result["ratio"] is not None
    assert result["ratio"] < 0.80  # trend_down_factor default


def test_flat_noisy_series_does_not_fire():
    kl = _flat_noisy_series(MIN_BARS)
    result = compression_signal(kl)
    assert result["active"] is False


def test_expanding_series_does_not_fire():
    kl = _expanding_series(MIN_BARS)
    result = compression_signal(kl)
    assert result["active"] is False


def test_narrowing_then_reexpanding_tail_does_not_fire():
    """Compression that has already resolved into expansion by the most recent bars must not
    still read as 'currently compressing' — the newer half must itself be the quiet part."""
    narrowing = _narrowing_series(25, start_pct=0.05, end_pct=0.004)
    expanding = _expanding_series(25, start_pct=0.004, end_pct=0.05)
    h = narrowing.high + expanding.high
    low = narrowing.low + expanding.low
    c = narrowing.close + expanding.close
    kl = _klines(h, low, c)
    result = compression_signal(kl)
    assert result["active"] is False


def test_insufficient_bars_returns_none_not_false():
    """Fewer than lookback_bars + atr_period + 1 closed bars → graceful unknown (None), never a
    guessed True or False."""
    kl = _narrowing_series(MIN_BARS - 1)
    result = compression_signal(kl)
    assert result == {"active": None, "ratio": None}


def test_zero_bars_does_not_raise():
    kl = _klines([], [], [])
    result = compression_signal(kl)
    assert result == {"active": None, "ratio": None}


def test_thresholds_are_configurable():
    kl = _narrowing_series(MIN_BARS, start_pct=0.02, end_pct=0.016)  # mild narrowing only
    strict = compression_signal(kl, below_avg_factor=0.5, trend_down_factor=0.5)
    lenient = compression_signal(kl, below_avg_factor=0.97, trend_down_factor=0.97)
    assert strict["active"] is False
    assert lenient["active"] is True


def test_score_symbol_exposes_compression_fields_without_touching_signal_state():
    """End-to-end: score_symbol()'s row carries compressionWarning/compressionRatio, computed
    from Min60 (kl60, the already-cached local kline window) regardless of the requested
    primary timeframe, and signalState/signalScore are unaffected."""
    sym = "COMPRESSTEST_USDT"
    kl60 = _narrowing_series(50, price=50.0)
    STORE.vol_expansion = {}
    STORE.klines = {sym: {"Min60": kl60}}
    STORE.tickers[sym] = {"symbol": sym, "lastPrice": kl60.close[-1]}

    row = score_symbol(STORE, sym, timeframe="1h")
    assert row is not None
    assert row["compressionWarning"] is True
    assert row["compressionRatio"] is not None
    assert row["compressionRatio"] < 1.0
    # Independent of the expansion state machine — a quiet/narrow series is NORMAL, not
    # something classify_state() would ever label EARLY_EXPANSION/CONFIRMED_EXPANSION/EXTREME.
    assert row["signalState"] in ("NORMAL", "NORMALIZATION")


def test_score_symbol_compression_unknown_when_insufficient_local_history():
    """A recently-listed contract with fewer than the required closed 1h bars must degrade to
    null/unknown, not a guessed False — and must not raise."""
    sym = "NEWLISTING_USDT"
    kl60 = _narrowing_series(10, price=10.0)  # well under MIN_BARS
    STORE.vol_expansion = {}
    STORE.klines = {sym: {"Min60": kl60}}
    STORE.tickers[sym] = {"symbol": sym, "lastPrice": kl60.close[-1]}

    row = score_symbol(STORE, sym, timeframe="1h")
    assert row is not None
    assert row["compressionWarning"] is None
    assert row["compressionRatio"] is None


def test_score_symbol_compression_unknown_when_no_hour_klines():
    """No Min60 data at all (e.g. a symbol only trading on lower timeframes) must degrade
    gracefully, not raise."""
    sym = "NOHOUR_USDT"
    kl15 = _narrowing_series(50, price=10.0)
    kl15.interval = "Min15"
    STORE.vol_expansion = {}
    STORE.klines = {sym: {"Min15": kl15}}
    STORE.tickers[sym] = {"symbol": sym, "lastPrice": kl15.close[-1]}

    row = score_symbol(STORE, sym, timeframe="15m")
    assert row is not None
    assert row["compressionWarning"] is None
    assert row["compressionRatio"] is None
