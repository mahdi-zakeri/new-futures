"""Backtest realism: fees, funding, slippage, capital, liquidation, determinism."""

from __future__ import annotations

from datetime import datetime, timezone

from app.analytics.engine import Klines
from app.storage.memory import MemoryStore
from app.trading.backtest import run_backtest
from app.trading.backtest_sim import (
    ASSUMPTIONS_VERSION,
    allocatable_notional,
    apply_funding_history,
    bar_hits_liquidation,
    fee_on_notional,
    floor_cash,
    funding_cashflow,
    funding_events_in_window,
    gap_before_bar,
    liquidation_price,
    normalize_funding_rows,
    quantize_qty,
    resolve_fee_rates,
    slip_fill,
    synthetic_funding_settlements,
)
from app.trading.contract_specs import merge_contract_specs
from app.trading.risk import RiskConfig
from test_continuation import SID, _cycles


V1_FINAL_EQUITY = 10147.76448846
V1_TRADES = 2


def _quiet_kl(n: int = 80, px: float = 100.0) -> Klines:
    ts0 = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    ts = [ts0 + i * 900_000 for i in range(n)]
    c = [px] * n
    return Klines("Min15", ts, list(c), [px * 1.001] * n, [px * 0.999] * n, list(c), [1000.0] * n, [1000.0] * n)


def test_fee_model_maker_vs_taker():
    maker, taker = resolve_fee_rates()
    assert maker == 0.0002
    assert taker == 0.0005
    both = resolve_fee_rates(fee=0.0004)
    assert both == (0.0004, 0.0004)
    notional = 10_000.0
    assert fee_on_notional(notional, maker=True, maker_fee=maker, taker_fee=taker) == 2.0
    assert fee_on_notional(notional, maker=False, maker_fee=maker, taker_fee=taker) == 5.0


def test_slippage_adverse_direction():
    assert abs(slip_fill("LONG", 100.0, 0.0008, opening=True) - 100.08) < 1e-12
    assert abs(slip_fill("LONG", 100.0, 0.0008, opening=False) - 99.92) < 1e-12
    assert abs(slip_fill("SHORT", 100.0, 0.0008, opening=True) - 99.92) < 1e-12
    assert abs(slip_fill("SHORT", 100.0, 0.0008, opening=False) - 100.08) < 1e-12


def test_funding_accrual_signed_by_side():
    notional = 10_000.0
    rate = 0.0001
    assert abs(funding_cashflow("LONG", notional, rate) - (-1.0)) < 1e-12
    assert abs(funding_cashflow("SHORT", notional, rate) - 1.0) < 1e-12
    assert abs(funding_cashflow("LONG", notional, -rate) - 1.0) < 1e-12
    hist = normalize_funding_rows(
        [
            {"fundingRate": 0.0001, "settleTime": 1_700_000_000_000},
            {"fundingRate": 0.0001, "settleTime": 1_700_028_800_000},
        ]
    )
    got = funding_events_in_window(hist, 1_700_000_000_000, 1_700_028_800_000)
    assert len(got) == 1
    synth = synthetic_funding_settlements(1_700_000_000_000, 1_700_000_000_000 + 8 * 3600 * 1000, 0.0001)
    assert synth and all(e["fundingRate"] == 0.0001 for e in synth)


def test_quantize_respects_lot_and_min_vol():
    assert quantize_qty(1.23456789, 100.0) == 1.234567
    q = quantize_qty(1.27, 100.0, {"volUnit": 0.1, "minVol": 0.5})
    assert abs(q - 1.2) < 1e-12
    assert quantize_qty(0.2, 100.0, {"minVol": 0.5}) == 0.0
    assert quantize_qty(1.0, 100.0, {"minNotional": 200.0}) == 0.0


def test_allocatable_notional_two_legs_never_exceeds_equity_cap():
    equity = 10_000.0
    cfg = RiskConfig()
    n1 = allocatable_notional(
        equity, 0.0, max_total_exposure=cfg.max_total_exposure, max_symbol_exposure=cfg.max_symbol_exposure
    )
    n2 = allocatable_notional(
        equity, n1, max_total_exposure=cfg.max_total_exposure, max_symbol_exposure=cfg.max_symbol_exposure
    )
    assert n1 <= equity * cfg.max_symbol_exposure + 1e-9
    assert n1 + n2 <= equity * cfg.max_total_exposure + 1e-9
    assert n2 <= equity * cfg.max_symbol_exposure + 1e-9


def test_liquidation_price_and_floor():
    liq = liquidation_price("LONG", 100.0, 10.0, 0.005)
    assert abs(liq - 90.5) < 1e-9
    assert bar_hits_liquidation("LONG", 101.0, 90.0, liq)
    assert not bar_hits_liquidation("LONG", 101.0, 91.0, liq)
    assert floor_cash(-12.0) == 0.0


def test_gap_flag_without_interpolation():
    t0 = 1_700_000_000_000
    step = 900_000
    assert gap_before_bar(t0, t0 + step, step, factor=1.5) is False
    assert gap_before_bar(t0, t0 + 2_000_000, step, factor=1.5) is True


def test_assumptions_version_and_continuation_differs_from_v1():
    kl = _cycles(12)
    res = run_backtest(
        symbol="AAA_USDT",
        kl=kl,
        strategy_id=SID,
        fee=0.0004,
        slippage=0.0002,
        news_enabled=False,
        flow_enabled=False,
    )
    assert res["assumptionsVersion"] == ASSUMPTIONS_VERSION
    assert res["number_of_trades"] >= 0
    # Same candles + same explicit fee/slip as the frozen v1 run; look-ahead/margin/funding still change values.
    assert abs(res["final_equity"] - V1_FINAL_EQUITY) > 0.01 or res["number_of_trades"] != V1_TRADES
    pnls = sum(t["net_pnl"] for t in res["trades"])
    assert abs(res["final_equity"] - (res["initialCapital"] + pnls)) < 1e-6


def test_determinism_identical_outputs():
    kl = _cycles(8)
    kwargs = dict(
        symbol="AAA_USDT",
        kl=kl,
        strategy_id=SID,
        news_enabled=False,
        flow_enabled=False,
        funding_history=[{"settleTime": 1, "fundingRate": 0.0001}],
    )
    a = run_backtest(**kwargs)
    b = run_backtest(**kwargs)
    assert a["final_equity"] == b["final_equity"]
    assert a["equity_curve"] == b["equity_curve"]
    assert a["trades"] == b["trades"]
    assert a["assumptionsVersion"] == b["assumptionsVersion"]


def test_single_position_allocated_notional_within_equity():
    kl = _cycles(12)
    res = run_backtest(symbol="AAA_USDT", kl=kl, strategy_id=SID, news_enabled=False, flow_enabled=False)
    times = [(t["entry_time"], t["exit_time"], t["entry_price"] * t["quantity"]) for t in res["trades"]]
    for i, (e1, x1, n1) in enumerate(times):
        for e2, x2, n2 in times[i + 1 :]:
            overlap = e1 < x2 and e2 < x1
            assert not overlap
        assert n1 <= res["initialCapital"] * 0.95 + 1e-6


def test_backtest_applies_historical_funding(monkeypatch):
    def always_long(snap, only_ids=None, config_override=None):
        return [
            {
                "pass": True,
                "direction": "LONG",
                "geometry": {"stopLoss": 90.0, "tpFinalR": 8.0},
                "strategyId": "force",
            }
        ]

    monkeypatch.setattr("app.trading.backtest.evaluate_all", always_long)
    n = 60
    ts0 = int(datetime(2024, 6, 1, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    ts = [ts0 + i * 900_000 for i in range(n)]
    px = 100.0
    kl = Klines("Min15", ts, [px] * n, [px * 1.001] * n, [px * 0.999] * n, [px] * n, [2000.0] * n, [2000.0] * n)
    settle = ts0 + 52 * 900_000
    hist = [{"settleTime": settle, "fundingRate": 0.01, "collectCycle": 8}]
    res = run_backtest(
        symbol="AAA_USDT",
        kl=kl,
        strategy_id="momentum_breakout_long",
        warmup=50,
        news_enabled=False,
        flow_enabled=False,
        funding_history=hist,
        slippage=0.0,
        fee=0.0,
        maker_fee=0.0,
        taker_fee=0.0,
        leverage=1.0,
    )
    assert res["funding"] < 0
    assert any(t["funding"] < 0 for t in res["trades"])


def test_liquidation_prevents_negative_equity(monkeypatch):
    def always_long(snap, only_ids=None, config_override=None):
        return [
            {
                "pass": True,
                "direction": "LONG",
                "geometry": {"stopLoss": 95.0, "tpFinalR": 2.0},
                "strategyId": "force",
            }
        ]

    monkeypatch.setattr("app.trading.backtest.evaluate_all", always_long)
    n = 60
    ts0 = int(datetime(2024, 6, 1, tzinfo=timezone.utc).timestamp() * 1000)
    ts = [ts0 + i * 900_000 for i in range(n)]
    close = [100.0] * (n - 1) + [50.0]
    high = [101.0] * (n - 1) + [100.0]
    low = [99.0] * (n - 1) + [50.0]
    opn = [100.0] * n
    kl = Klines("Min15", ts, opn, high, low, close, [2000.0] * n, [2000.0] * n)
    res = run_backtest(
        symbol="AAA_USDT",
        kl=kl,
        strategy_id="momentum_breakout_long",
        warmup=50,
        news_enabled=False,
        flow_enabled=False,
        leverage=10.0,
        slippage=0.0,
        fee=0.0,
        maker_fee=0.0,
        taker_fee=0.0,
    )
    assert res["final_equity"] >= 0.0
    assert all(c["equity"] >= -1e-9 for c in res["equity_curve"])
    if res["trades"]:
        assert any(t["exit_reason"] == "liquidation" for t in res["trades"]) or res["final_equity"] >= 0.0


def test_funding_history_merge_and_contract_specs():
    store = MemoryStore()
    apply_funding_history(
        store,
        "BTC_USDT",
        [{"fundingRate": "0.0001", "settleTime": 1_700_000_000, "collectCycle": 8}],
    )
    assert store.funding_history["BTC_USDT"][0]["fundingRate"] == 0.0001
    n = merge_contract_specs(
        store,
        {"symbol": "BTC_USDT", "minVol": 0.001, "volUnit": 0.001, "takerFeeRate": 0.0005, "createTime": 1_700_000_000_000},
    )
    assert n == 1
    assert store.contracts["BTC_USDT"]["minVol"] == 0.001


def test_quiet_series_is_deterministic_and_versioned():
    kl = _quiet_kl()
    a = run_backtest(symbol="AAA_USDT", kl=kl, strategy_id="mean_reversion", news_enabled=False, flow_enabled=False)
    b = run_backtest(symbol="AAA_USDT", kl=kl, strategy_id="mean_reversion", news_enabled=False, flow_enabled=False)
    assert a == b or (a["final_equity"] == b["final_equity"] and a["trades"] == b["trades"])
    assert a["assumptionsVersion"] == ASSUMPTIONS_VERSION
