"""Discipline tab math: reference ATR-stop distance and the counterfactual loss cap built on
it (app/trading/performance/discipline.py). No pre-existing capping implementation was found
in this codebase (see that module's docstring) — this is a fresh design, tested against known
synthetic inputs, not against any prior "discipline-adjusted-counterfactual" behavior."""

from __future__ import annotations

import asyncio

from app.trading.performance.discipline import (
    REF_STOP_ATR_PERIOD,
    REF_STOP_LOOKBACK_BARS,
    counterfactual_loss,
    near_miss_equity_pct,
    reference_stop_distance,
)


class _FakeClient:
    def __init__(self, kline_payload: dict | None, *, raise_error: bool = False):
        self._payload = kline_payload
        self._raise = raise_error
        self.calls: list[tuple[str, str, int | None]] = []

    async def kline(self, symbol: str, interval: str, start: int | None = None, end: int | None = None):
        self.calls.append((symbol, interval, end))
        if self._raise:
            raise RuntimeError("boom")
        return self._payload


def _wide_range_klines(n: int, *, price: float = 100.0, half_range_pct: float = 0.06, end_ts: int = 1_700_100_000):
    """Consistently wide bar range -> a real, sizeable ATR% (unlike compression's narrowing
    series — this just needs a known, stable ATR value)."""
    t, o, h, low, c = [], [], [], [], []
    step = 3600
    start = end_ts - (n - 1) * step
    for i in range(n):
        half = price * half_range_pct / 2
        t.append(start + i * step)
        o.append(price)
        c.append(price)
        h.append(price + half)
        low.append(price - half)
    return {"time": t, "open": o, "high": h, "low": low, "close": c, "vol": [1000.0] * n, "amount": [1000.0] * n}


def test_reference_stop_distance_computes_from_real_atr():
    n = REF_STOP_LOOKBACK_BARS + REF_STOP_ATR_PERIOD + 5
    entry_ts = 1_700_100_000
    payload = _wide_range_klines(n, half_range_pct=0.06, end_ts=entry_ts)
    client = _FakeClient(payload)

    result = asyncio.run(reference_stop_distance(client, "TEST_USDT", float(entry_ts)))
    assert result["available"] is True
    assert result["basis"] == "atr_percentage_at_entry"
    assert result["refStopPct"] is not None
    # half_range_pct=0.06 -> bar range ~6% of price -> ATR% should land in a sane neighborhood
    assert 0.01 < result["refStopPct"] < 0.10
    assert result["disclaimer"].startswith("Illustrative reference point only")


def test_reference_stop_distance_filters_bars_after_entry_no_lookahead():
    """Bars after entry_time must never influence the ATR calc, even if the fake server
    ignores `end` and returns future data too."""
    n = REF_STOP_LOOKBACK_BARS + REF_STOP_ATR_PERIOD + 5
    entry_ts = 1_700_100_000
    payload = _wide_range_klines(n, half_range_pct=0.06, end_ts=entry_ts)
    # Tack on 20 "future" bars with an enormous range that would blow up ATR% if not filtered.
    future_n = 20
    step = 3600
    for i in range(1, future_n + 1):
        payload["time"].append(entry_ts + i * step)
        payload["open"].append(100.0)
        payload["close"].append(100.0)
        payload["high"].append(1000.0)
        payload["low"].append(1.0)
        payload["vol"].append(1000.0)
        payload["amount"].append(1000.0)
    client = _FakeClient(payload)

    result = asyncio.run(reference_stop_distance(client, "TEST_USDT", float(entry_ts)))
    assert result["available"] is True
    assert result["refStopPct"] < 0.10  # not contaminated by the huge future bars


def test_reference_stop_distance_unavailable_when_insufficient_bars():
    payload = _wide_range_klines(10, end_ts=1_700_100_000)  # far fewer than lookback+period
    client = _FakeClient(payload)
    result = asyncio.run(reference_stop_distance(client, "TEST_USDT", 1_700_100_000.0))
    assert result["available"] is False
    assert result["refStopPct"] is None
    assert result["basis"] == "insufficient_bars_for_atr"


def test_reference_stop_distance_unavailable_when_fetch_fails():
    client = _FakeClient(None, raise_error=True)
    result = asyncio.run(reference_stop_distance(client, "TEST_USDT", 1_700_100_000.0))
    assert result["available"] is False
    assert result["basis"] == "no_historical_candles"


def test_reference_stop_distance_unavailable_when_empty_payload():
    client = _FakeClient({"time": [], "open": [], "high": [], "low": [], "close": [], "vol": [], "amount": []})
    result = asyncio.run(reference_stop_distance(client, "TEST_USDT", 1_700_100_000.0))
    assert result["available"] is False
    assert result["basis"] == "no_historical_candles"


def _ref_stop(pct: float) -> dict:
    return {"available": True, "refStopPct": pct, "atrPercentage": pct * 100, "basis": "atr_percentage_at_entry"}


def test_counterfactual_loss_caps_at_reference_risk_cash():
    # entry=100, qty=10 -> notional=1000; refStopPct=0.05 -> reference risk cash = 0.05*100*10=50
    trade = {"netPnl": -200.0, "entryPrice": 100.0, "quantity": 10.0}
    out = counterfactual_loss(trade, _ref_stop(0.05))
    assert out["actualLossCash"] == -200.0
    assert out["cappedLossCash"] == -50.0
    assert out["avoidableCash"] == 150.0
    assert out["basis"] == "capped_at_reference_atr_stop_cash"


def test_counterfactual_loss_does_not_widen_a_loss_already_inside_reference_risk():
    # Actual loss (30) smaller than reference risk cash (50) -> capped == actual, nothing avoidable.
    trade = {"netPnl": -30.0, "entryPrice": 100.0, "quantity": 10.0}
    out = counterfactual_loss(trade, _ref_stop(0.05))
    assert out["cappedLossCash"] == -30.0
    assert out["avoidableCash"] == 0.0


def test_counterfactual_loss_applies_contract_size():
    # Same as the first test but contract_size=0.1 -> qty_units=1, reference risk cash=0.05*100*1=5
    trade = {"netPnl": -200.0, "entryPrice": 100.0, "quantity": 10.0}
    out = counterfactual_loss(trade, _ref_stop(0.05), contract_size=0.1)
    assert out["cappedLossCash"] == -5.0
    assert out["avoidableCash"] == 195.0


def test_counterfactual_loss_passthrough_for_winning_trade():
    trade = {"netPnl": 120.0, "entryPrice": 100.0, "quantity": 10.0}
    out = counterfactual_loss(trade, _ref_stop(0.05))
    assert out["actualLossCash"] == 120.0
    assert out["cappedLossCash"] == 120.0
    assert out["avoidableCash"] == 0.0
    assert out["basis"] == "not_a_loss"


def test_counterfactual_loss_none_when_reference_stop_unavailable():
    trade = {"netPnl": -200.0, "entryPrice": 100.0, "quantity": 10.0}
    out = counterfactual_loss(trade, {"available": False, "basis": "insufficient_bars_for_atr"})
    assert out["cappedLossCash"] is None
    assert out["avoidableCash"] is None
    assert out["basis"] == "insufficient_bars_for_atr"
    assert out["actualLossCash"] == -200.0


def test_counterfactual_loss_none_when_trade_missing_fields():
    trade = {"netPnl": -200.0, "entryPrice": None, "quantity": 10.0}
    out = counterfactual_loss(trade, _ref_stop(0.05))
    assert out["cappedLossCash"] is None
    assert out["basis"] == "missing_trade_fields"


def test_near_miss_equity_pct_computes_from_mae_and_equity():
    # mae price distance=10, qty=5 -> maeCash=50; equityAtTrade=1000 -> 5%
    trade = {"equityAtTrade": 1000.0, "quantity": 5.0, "equityBasis": "backsolved_from_current_balance"}
    out = near_miss_equity_pct(trade, 10.0)
    assert out["available"] is True
    assert out["maeCash"] == 50.0
    assert out["maeEquityPct"] == 5.0


def test_near_miss_equity_pct_applies_contract_size():
    trade = {"equityAtTrade": 1000.0, "quantity": 5.0, "equityBasis": "backsolved_from_current_balance"}
    out = near_miss_equity_pct(trade, 10.0, contract_size=0.1)
    assert out["maeCash"] == 5.0
    assert out["maeEquityPct"] == 0.5


def test_near_miss_equity_pct_unavailable_when_equity_missing():
    trade = {"equityAtTrade": None, "quantity": 5.0, "equityBasis": "unavailable"}
    out = near_miss_equity_pct(trade, 10.0)
    assert out["available"] is False
    assert out["maeEquityPct"] is None
    assert out["equityBasis"] == "unavailable"


def test_near_miss_equity_pct_unavailable_when_mae_missing():
    trade = {"equityAtTrade": 1000.0, "quantity": 5.0, "equityBasis": "backsolved_from_current_balance"}
    out = near_miss_equity_pct(trade, None)
    assert out["available"] is False
    assert out["maeCash"] is None
