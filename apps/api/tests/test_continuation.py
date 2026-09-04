"""MTF Trend Continuation. Deterministic rules; no ML. ruleScore is not a probability."""

from copy import deepcopy
from datetime import datetime, timezone

import orjson
from app.analytics.engine import Klines
from app.trading.backtest import ablation, param_sweep, run_backtest
from app.trading.lifecycle import TRIGGERED, WAITING_ENTRY, apply_signal, market_event
from app.trading.lifecycle_policy import LifecyclePolicy, policy_from_dict
from app.trading.risk import RiskConfig, geometry_from_stop
from app.trading.signals import build_signal
from app.trading.strategies import DEFAULT_CONTINUATION, STRATEGIES, evaluate_all, mtf_trend_continuation

NOW = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)  # LONDON open
SID = "mtf_trend_continuation"


def cfg(**over) -> dict:
    c = deepcopy(DEFAULT_CONTINUATION)
    c.update(over)
    return c


def long_values(**over) -> dict:
    v = {
        "close": 105.0,
        "open": 104.0,
        "high": 105.5,
        "low": 103.5,
        "ATR": 2.0,
        "EMA9": 104.5,
        "EMA21": 104.0,
        "EMA50": 103.0,
        "EMA200": 100.0,
        "RSI": 60.0,
        "RSI_slope": 2.0,
        "relative_volume": 2.0,
        "volume_rel_prev": 1.0,
        "range_high_10": 104.5,
        "range_high_20": 104.5,
        "range_high_50": 104.5,
        "range_low_10": 101.5,
        "range_low_20": 101.0,
        "range_low_50": 100.0,
        "breakout_level": 104.5,
        "breakdown_level": 101.5,
        "spread_percentage": 0.02,
        "liquidity_class": "NORMAL",
        "volatility_class": "NORMAL",
        "depth": 5_000.0,
        "orderbook_imbalance": 0.30,
        "current_funding": 0.0,
        "funding_class": "NEUTRAL",
    }
    v.update(over)
    return v


def short_values(**over) -> dict:
    v = {
        "close": 95.0,
        "open": 96.0,
        "high": 96.5,
        "low": 94.5,
        "ATR": 2.0,
        "EMA9": 95.5,
        "EMA21": 96.0,
        "EMA50": 97.0,
        "EMA200": 100.0,
        "RSI": 40.0,
        "RSI_slope": -2.0,
        "relative_volume": 2.0,
        "volume_rel_prev": 1.0,
        "range_high_10": 98.5,
        "range_high_20": 99.0,
        "range_high_50": 100.0,
        "range_low_10": 95.5,
        "range_low_20": 95.5,
        "range_low_50": 95.5,
        "breakout_level": 98.5,
        "breakdown_level": 95.5,
        "spread_percentage": 0.02,
        "liquidity_class": "NORMAL",
        "volatility_class": "NORMAL",
        "depth": 5_000.0,
        "orderbook_imbalance": -0.30,
        "current_funding": 0.0,
        "funding_class": "NEUTRAL",
    }
    v.update(over)
    return v


def snap(values: dict, *, direction: str = "LONG", **over) -> dict:
    trend = "TREND_UP" if direction == "LONG" else "TREND_DOWN"
    s = {
        "symbol": "AAA_USDT",
        "timeframe": "15m",
        "timestamp": int(NOW.timestamp() * 1000),
        "values": values,
        "mtf": {
            "perTimeframe": {"15m": trend, "1h": trend, "4h": trend},
            "perTimeframeValues": {
                "1h": {
                    "EMA50": 103.0 if direction == "LONG" else 97.0,
                    "EMA200": 100.0 if direction == "LONG" else 100.0,
                    "EMA_slope": 0.01 if direction == "LONG" else -0.01,
                }
            },
            "alignmentScore": 100.0,
        },
        "regimeTags": [trend],
        "primaryRegime": trend,
        "sessions": ["LONDON"],
        "liquidityScore": 80.0,
        "now": NOW,
    }
    s.update(over)
    return s


# ---------------------------------------------------------------- setups


def test_long_breakout_creates_valid_signal():
    row = mtf_trend_continuation(snap(long_values()), cfg())
    assert row["pass"] is True
    assert row["direction"] == "LONG"
    assert row["setup"] == "BREAKOUT"
    assert row["signalTier"] in ("VALID_SIGNAL", "HIGH_QUALITY_SIGNAL")
    assert row["ruleScoreKind"] == "RULE_SCORE"
    assert 0 <= row["ruleScore"] <= 100
    assert row["geometry"]["stopLoss"] < row["setupReference"]
    assert row["conditions"]["structure"] == "PASS"


def test_short_breakdown_is_symmetric():
    row = mtf_trend_continuation(snap(short_values(), direction="SHORT"), cfg())
    long_row = mtf_trend_continuation(snap(long_values()), cfg())
    assert row["pass"] is True
    assert row["direction"] == "SHORT"
    assert row["setup"] == "BREAKOUT"
    assert row["geometry"]["stopLoss"] > 95.0
    assert abs(row["ruleScore"] - long_row["ruleScore"]) < 1e-6
    assert row["groupScores"] == long_row["groupScores"]


def test_pullback_setup_when_no_breakout():
    v = long_values(close=104.6, open=104.2, high=104.8, low=104.0, relative_volume=1.3, range_high_20=106.0)
    row = mtf_trend_continuation(snap(v), cfg())
    assert row["setup"] == "PULLBACK"
    assert row["pass"] is True
    assert row["lifecyclePolicy"]["entry_mode"] == "limit"


def test_breakout_and_pullback_use_different_volume_rules():
    weak = mtf_trend_continuation(snap(long_values(relative_volume=1.0)), cfg())
    assert weak["pass"] is False
    assert any("breakout without volume" in f for f in weak["reasons"]["failed"])
    # same relative volume, but a pullback with re-entry expansion is accepted
    v = long_values(close=104.6, open=104.2, high=104.8, low=104.0, range_high_20=106.0, relative_volume=1.0, volume_rel_prev=0.8)
    ok = mtf_trend_continuation(snap(v), cfg())
    assert ok["setup"] == "PULLBACK"
    assert ok["conditions"]["volume"] == "PASS"


def test_pullback_without_reentry_volume_is_rejected():
    v = long_values(close=104.6, open=104.2, high=104.8, low=104.0, range_high_20=106.0, relative_volume=1.0, volume_rel_prev=1.0)
    row = mtf_trend_continuation(snap(v), cfg())
    assert row["pass"] is False
    assert any("re-entry volume" in f for f in row["reasons"]["failed"])


def test_setup_mode_restricts_setups():
    v = long_values(close=104.6, open=104.2, high=104.8, low=104.0, range_high_20=106.0, relative_volume=1.3)
    row = mtf_trend_continuation(snap(v), cfg(setup_mode="breakout"))
    assert row["pass"] is False
    assert any("no structural setup" in f for f in row["reasons"]["failed"])


# ---------------------------------------------------------------- hard gates


def test_missing_higher_timeframe_fails_instead_of_guessing():
    s = snap(long_values())
    s["mtf"]["perTimeframe"].pop("4h")
    row = mtf_trend_continuation(s, cfg())
    assert row["pass"] is False
    assert "4h unavailable" in row["reasons"]["failed"]
    s2 = snap(long_values())
    s2["mtf"]["perTimeframeValues"] = {}
    assert "1h unavailable" in mtf_trend_continuation(s2, cfg())["reasons"]["failed"]


def test_htf_against_direction_gives_no_signal():
    s = snap(long_values())
    s["mtf"]["perTimeframe"]["4h"] = "TREND_DOWN"
    row = mtf_trend_continuation(s, cfg())
    assert row["pass"] is False
    assert row["signalTier"] == "NO_SIGNAL"


def test_range_regime_disabled():
    row = mtf_trend_continuation(snap(long_values(), primaryRegime="RANGE"), cfg())
    assert row["pass"] is False
    assert any("RANGE disabled" in f for f in row["reasons"]["failed"])


def test_exhaustion_blocks_entry():
    row = mtf_trend_continuation(snap(long_values(RSI=80.0)), cfg())
    assert row["pass"] is False
    assert any("exhaustion" in f for f in row["reasons"]["failed"])
    shrt = mtf_trend_continuation(snap(short_values(RSI=20.0), direction="SHORT"), cfg())
    assert shrt["pass"] is False
    assert any("exhaustion" in f for f in shrt["reasons"]["failed"])


def test_wrong_side_of_neutral_rsi_blocks_entry():
    row = mtf_trend_continuation(snap(long_values(RSI=45.0)), cfg())
    assert row["pass"] is False
    assert any("wrong side" in f for f in row["reasons"]["failed"])


def test_extension_filter_blocks_chase():
    row = mtf_trend_continuation(snap(long_values(close=115.0, high=115.5)), cfg())
    assert row["pass"] is False
    assert any("chased entry" in f for f in row["reasons"]["failed"])
    off = mtf_trend_continuation(snap(long_values(close=115.0, high=115.5)), cfg(use_extension_filter=False))
    assert off["conditions"]["extension"] == "NEUTRAL"


def test_market_filter_rejects_thin_book_and_wide_spread():
    assert mtf_trend_continuation(snap(long_values(), liquidityScore=10.0), cfg())["pass"] is False
    assert mtf_trend_continuation(snap(long_values(spread_percentage=1.0)), cfg())["pass"] is False
    assert mtf_trend_continuation(snap(long_values(liquidity_class="LOW")), cfg())["pass"] is False
    assert mtf_trend_continuation(snap(long_values(volatility_class="EXTREME")), cfg())["pass"] is False
    assert mtf_trend_continuation(snap(long_values(ATR=0.0)), cfg())["pass"] is False


def test_session_filter_is_hard_but_switchable():
    """use_session_filter defaults to False (continuation:v1.1+, see docs/market/sessions.md);
    this test proves the switch itself still hard-blocks when explicitly enabled."""
    asia = datetime(2026, 7, 15, 2, 0, tzinfo=timezone.utc)
    blocked = mtf_trend_continuation(snap(long_values(), now=asia, sessions=["ASIA"]), cfg(use_session_filter=True))
    assert blocked["pass"] is False
    assert "session blocked" in blocked["reasons"]["failed"]
    allowed = mtf_trend_continuation(snap(long_values(), now=asia, sessions=["ASIA"]), cfg(use_session_filter=False))
    assert allowed["pass"] is True
    assert allowed["conditions"]["session"] == "NEUTRAL"


# ---------------------------------------------------------------- soft groups


def test_missing_orderbook_degrades_without_failing():
    row = mtf_trend_continuation(snap(long_values(depth=0.0, orderbook_imbalance=0.0)), cfg())
    assert row["conditions"]["microstructure"] == "NEUTRAL"
    assert row["pass"] is True


def test_order_flow_against_warns_or_fails_by_severity():
    v = long_values(orderbook_imbalance=-0.5)
    warn = mtf_trend_continuation(snap(v), cfg())
    assert warn["conditions"]["microstructure"] == "WARN"
    assert any("order flow against" in w for w in warn["reasons"]["warnings"])
    hard = mtf_trend_continuation(snap(v), cfg(micro_severity="hard"))
    assert hard["pass"] is False
    assert any("order flow against" in f for f in hard["reasons"]["failed"])


def test_btc_context_warning_versus_hard_block():
    btc = {"symbol": "BTC_USDT", "trend": "TREND_DOWN", "volatilityClass": "NORMAL"}
    warn = mtf_trend_continuation(snap(long_values(), btc=btc), cfg())
    assert warn["conditions"]["btc_context"] == "WARN"
    assert any("BTC TREND_DOWN" in w for w in warn["reasons"]["warnings"])
    hard = mtf_trend_continuation(snap(long_values(), btc=btc), cfg(btc_mode="hard"))
    assert hard["pass"] is False
    off = mtf_trend_continuation(snap(long_values(), btc=btc), cfg(btc_mode="off"))
    assert off["conditions"]["btc_context"] == "NEUTRAL"


def test_aligned_btc_scores_above_unavailable_btc():
    aligned = mtf_trend_continuation(
        snap(long_values(), btc={"symbol": "BTC_USDT", "trend": "TREND_UP"}), cfg()
    )
    unknown = mtf_trend_continuation(snap(long_values()), cfg())
    assert aligned["ruleScore"] > unknown["ruleScore"]
    assert unknown["conditions"]["btc_context"] == "NEUTRAL"


def test_extreme_funding_against_direction_warns_only():
    row = mtf_trend_continuation(
        snap(long_values(current_funding=0.002, funding_class="POSITIVE_EXTREME")), cfg()
    )
    assert row["pass"] is True
    assert any("funding" in w for w in row["reasons"]["warnings"])


# ---------------------------------------------------------------- score and geometry


def test_score_stays_within_bounds_and_tiers_are_ordered():
    strong = mtf_trend_continuation(snap(long_values(), btc={"symbol": "BTC_USDT", "trend": "TREND_UP"}), cfg())
    weaker = mtf_trend_continuation(snap(long_values(RSI=51.0, RSI_slope=-1.0, orderbook_imbalance=0.0)), cfg())
    assert 0 <= weaker["ruleScore"] <= strong["ruleScore"] <= 100
    assert sum(strong["groupScores"].values()) <= 100.0 + 1e-9
    assert strong["quality"] in ("A", "A+")


def test_disabled_group_keeps_score_scale():
    row = mtf_trend_continuation(snap(long_values()), cfg(use_volume=False, use_momentum=False))
    assert row["groupScores"]["volume"] == 15.0
    assert row["groupScores"]["momentum"] == 15.0
    assert sum(row["groupScores"].values()) <= 100.0 + 1e-9


def test_stop_is_structure_plus_atr_buffer():
    v = long_values()
    row = mtf_trend_continuation(snap(v), cfg())
    expected = v["range_low_10"] - v["ATR"] * DEFAULT_CONTINUATION["sl_atr_buffer"]
    assert abs(row["geometry"]["stopLoss"] - expected) < 1e-9


def test_stop_too_wide_is_rejected_and_too_tight_is_widened():
    wide = mtf_trend_continuation(snap(long_values(range_low_10=90.0)), cfg())
    assert wide["pass"] is False
    assert any("too wide" in f for f in wide["reasons"]["failed"])
    tight = mtf_trend_continuation(snap(long_values(range_low_10=104.9)), cfg())
    risk = tight["geometry"]["stopLoss"]
    assert abs((105.0 - risk) - DEFAULT_CONTINUATION["min_stop_atr"] * 2.0) < 1e-9


def test_r_targets_from_structural_stop():
    row = mtf_trend_continuation(snap(long_values()), cfg())
    geo = geometry_from_stop("LONG", 105.0, row["geometry"]["stopLoss"], RiskConfig(), tp_r=row["geometry"]["tpFinalR"])
    assert abs(geo["riskReward"] - 3.0) < 1e-6
    assert geo["takeProfit"] > 105.0 > geo["stopLoss"]


def test_lifecycle_policy_carries_tp_fractions_and_age():
    row = mtf_trend_continuation(snap(long_values()), cfg())
    pol = policy_from_dict(row["lifecyclePolicy"], LifecyclePolicy())
    assert abs(pol.tp1_fraction - 1.0 / 3.0) < 1e-3
    assert abs(pol.tp2_fraction - 2.0 / 3.0) < 1e-3
    assert pol.break_even_R == DEFAULT_CONTINUATION["be_at_r"]
    assert pol.trail_kind == "atr"
    assert pol.tp_final_action == "trail"
    assert pol.lock_stop_on_tp is True
    assert pol.signal_max_age_s == DEFAULT_CONTINUATION["signal_max_age_s"]


# ---------------------------------------------------------------- integration


def test_catalog_registers_strategy_without_mutation():
    before = deepcopy(STRATEGIES[SID]["config"])
    rows = evaluate_all(snap(long_values()), only_ids=[SID], config_override={"min_relative_volume": 3.0})
    assert rows and rows[0]["strategyId"] == SID
    assert rows[0]["strategyVersion"] == "continuation:v1.2"
    assert STRATEGIES[SID]["config"] == before


def test_signal_build_uses_structural_stop_and_reaches_lifecycle():
    s = snap(long_values())
    row = evaluate_all(s, only_ids=[SID])[0]
    sig = build_signal(
        snap=s,
        eval_row=row,
        cfg=RiskConfig(),
        portfolio={"openCount": 0, "bySymbol": {}, "exposure": 0, "dailyPnlFrac": 0, "drawdown": 0},
        existing=[],
        data_age_s=2.0,
    )
    assert sig["status"] == "CREATED"
    assert sig["setup"] == "BREAKOUT"
    assert sig["quality"] in ("A", "A+")
    assert abs(sig["stopLoss"] - row["geometry"]["stopLoss"]) < 1e-9
    assert sig["takeProfit"] > sig["entry"] > sig["stopLoss"]
    assert sig["takeProfit1"] < sig["takeProfit2"] < sig["takeProfitFinal"]
    assert sig["expiresAt"] - sig["createdAt"] == DEFAULT_CONTINUATION["signal_max_age_s"]

    policy = policy_from_dict(sig["lifecyclePolicy"], LifecyclePolicy())
    apply_signal(
        sig,
        market_event(kind="candle", last=104.2, high=104.4, low=103.9, ts=sig["createdAt"] + 1, event_id="e1", data_age_s=1),
        s,
        policy,
    )
    assert sig["status"] == WAITING_ENTRY
    assert sig["validations"]

    apply_signal(
        sig,
        market_event(kind="candle", last=105.4, high=105.6, low=105.0, ts=sig["createdAt"] + 2, event_id="e2", data_age_s=1),
        s,
        policy,
    )
    assert sig["status"] == TRIGGERED
    assert sig["triggerPrice"] >= sig["entry"]


def test_no_signal_row_is_candidate_not_failed():
    s = snap(long_values(relative_volume=1.0))
    row = evaluate_all(s, only_ids=[SID])[0]
    sig = build_signal(
        snap=s,
        eval_row=row,
        cfg=RiskConfig(),
        portfolio={"openCount": 0, "bySymbol": {}, "exposure": 0, "dailyPnlFrac": 0, "drawdown": 0},
        existing=[],
        data_age_s=2.0,
    )
    assert sig["status"] == "CANDIDATE"
    assert sig["signalTier"] == "NO_SIGNAL"


def _cycles(cycles: int = 12, down: bool = False) -> Klines:
    """Range, volume breakout, drift, pullback to the EMA, continuation - repeated.

    Sized so the breakout is not a chase (extension < 1.5 ATR) and the structural stop
    stays inside max_stop_atr, otherwise the strategy would correctly refuse every bar
    and the backtest assertions below would be vacuous.
    """
    band, jump = 0.006, 0.010
    sign = -1.0 if down else 1.0
    o: list[float] = []
    h: list[float] = []
    lo: list[float] = []
    c: list[float] = []
    v: list[float] = []

    def bar(close: float, vol: float, rng: float = 0.004) -> None:
        op = c[-1] if c else close
        o.append(op)
        c.append(close)
        h.append(max(op, close) * (1 + rng))
        lo.append(min(op, close) * (1 - rng))
        v.append(vol)

    px = 100.0
    for _ in range(cycles):
        anchor = px
        for i in range(20):
            bar(anchor * (1 + sign * (band if i % 2 else -band)), 900.0)
        px = anchor * (1 + sign * (band + jump))
        bar(px, 3200.0, rng=0.002)
        for _ in range(2):
            px *= 1 + sign * 0.003
            bar(px, 1100.0)
        for _ in range(3):
            px *= 1 - sign * 0.004
            bar(px, 650.0)
        px *= 1 + sign * 0.005
        bar(px, 1500.0)
        px *= 1 + sign * 0.002
        bar(px, 950.0)
    base = int(datetime(2026, 3, 2, 8, 0, tzinfo=timezone.utc).timestamp() * 1000)
    ts = [base + i * 900_000 for i in range(len(c))]
    return Klines("Min15", ts, o, h, lo, c, v, v)


def test_backtest_takes_trades_and_reports_segments():
    res = run_backtest(symbol="AAA_USDT", kl=_cycles(), strategy_id=SID)
    assert res["strategyId"] == SID
    assert res["number_of_trades"] > 0
    assert all(t["direction"] == "LONG" for t in res["trades"])
    assert "by_regime" in res and "by_session" in res
    assert "no order book" in res["liquidityAssumption"]
    pnls = sum(t["net_pnl"] for t in res["trades"])
    assert abs(res["final_equity"] - (res["initialCapital"] + pnls)) < 1e-6


def test_backtest_shorts_a_downtrend():
    res = run_backtest(symbol="AAA_USDT", kl=_cycles(down=True), strategy_id=SID)
    assert res["number_of_trades"] > 0
    assert all(t["direction"] == "SHORT" for t in res["trades"])


def test_ablation_reports_each_group_without_mutating_catalog():
    before = deepcopy(STRATEGIES[SID]["config"])
    out = ablation("AAA_USDT", _cycles(6), SID)
    assert "ALL" in out["runs"]
    assert {"no_volume", "no_momentum", "no_microstructure", "no_btc_context", "no_session_filter", "no_extension_filter"} <= set(
        out["runs"]
    )
    for stats in out["runs"].values():
        assert {"trades", "win_rate", "profit_factor", "expectancy", "max_drawdown", "sharpe"} <= set(stats)
    assert STRATEGIES[SID]["config"] == before


def test_param_sweep_covers_grid_values():
    rows = param_sweep("AAA_USDT", _cycles(5), SID, {"min_relative_volume": [1.3, 1.8]})
    assert [r["value"] for r in rows] == [1.3, 1.8]
    assert all(r["parameter"] == "min_relative_volume" for r in rows)


def _dump(row: dict) -> bytes:
    return orjson.dumps(row, option=orjson.OPT_SORT_KEYS)


def test_omitting_trend_timeframe_regime_matches_catalog_default_byte_for_byte():
    """Unchanged configs (no new key) must match DEFAULT_CONTINUATION including the default."""
    s = snap(long_values())
    catalog_cfg = cfg()
    omitted = deepcopy(DEFAULT_CONTINUATION)
    omitted.pop("trend_timeframe_regime", None)
    explicit = cfg(trend_timeframe_regime="AGREE_WITH_HTF")
    a = mtf_trend_continuation(s, catalog_cfg)
    b = mtf_trend_continuation(s, omitted)
    c = mtf_trend_continuation(s, explicit)
    assert _dump(a) == _dump(b) == _dump(c)
    assert a["pass"] is True


def _prom_like_snap() -> dict:
    """4h TREND_UP, 15m RANGE (flat EMA stack), 1m pullback to EMA60 — PROM_USDT-like."""
    v = long_values(
        close=104.55,
        open=104.20,
        high=104.80,
        low=104.00,
        EMA21=104.40,
        EMA60=104.50,
        ATR=2.0,
        relative_volume=1.3,
        volume_rel_prev=0.8,
        range_high_20=106.0,
        range_high_10=106.0,
        range_high_50=106.0,
        breakout_level=106.0,
    )
    s = snap(v, direction="LONG")
    s["timeframe"] = "1m"
    s["mtf"]["perTimeframe"] = {"1m": "TREND_UP", "15m": "RANGE", "4h": "TREND_UP"}
    s["mtf"]["perTimeframeValues"] = {
        "15m": {"EMA50": 104.0, "EMA200": 104.0, "EMA_slope": 0.0},
        "4h": {"EMA50": 103.0, "EMA200": 100.0, "EMA_slope": 0.01},
    }
    return s


def _prom_cfg(**over) -> dict:
    return cfg(
        timeframe="1m",
        trend_timeframe="15m",
        htf_timeframe="4h",
        pullback_ema=60,
        setup_mode="pullback",
        **over,
    )


def test_range_then_trigger_passes_when_configured():
    row = mtf_trend_continuation(_prom_like_snap(), _prom_cfg(trend_timeframe_regime="RANGE"))
    assert row["pass"] is True
    assert row["direction"] == "LONG"
    assert row["setup"] == "PULLBACK"
    assert row["conditions"]["trend"] == "PASS"
    assert row["setupReference"] == 104.50


def test_range_then_trigger_hard_fails_on_default_agree_with_htf():
    row = mtf_trend_continuation(_prom_like_snap(), _prom_cfg())
    assert row["pass"] is False
    assert any("alignment" in f for f in row["reasons"]["failed"])
    assert row["conditions"]["trend"] == "FAIL"
