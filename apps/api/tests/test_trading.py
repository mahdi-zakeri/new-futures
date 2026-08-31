from copy import deepcopy
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.analytics.engine import Klines
from app.trading.backtest import run_backtest, sensitivity, walk_forward
from app.trading.features import classify_volume, compute_features
from app.trading.mtf import enrich_klines
from app.trading.paper import empty_book, on_price, on_signal
from app.trading.regime import ema_trend, regime_tags
from app.trading.research import analogues, event_study
from app.trading.risk import RiskConfig, geometry, validate
from app.trading.sessions import active_sessions, overlap_status, session_state
from app.trading.strategies import STRATEGIES, evaluate_all


def synth(n: int = 120, start: float = 100.0, drift: float = 0.003) -> Klines:
    close = []
    px = start
    for i in range(n):
        px *= 1.0 + drift if i > n // 4 else 1.0001
        close.append(px)
    high = [x * 1.006 for x in close]
    low = [x * 0.994 for x in close]
    opn = [close[0]] + close[:-1]
    vol = [800.0 + (50.0 if i < n - 3 else 4000.0) for i in range(n)]
    base = int(datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)
    ts = [base + i * 900_000 for i in range(n)]
    high[-1] = close[-1] * 1.02
    close[-1] = high[-1] * 0.999
    opn[-1] = close[-2]
    return Klines("Min15", ts, opn, high, low, close, vol, vol)


def test_rsi_and_volume_class():
    kl = synth()
    snap = compute_features("AAA_USDT", "15m", kl, kl.time[-1])
    v = snap["values"]
    assert 0 <= v["RSI"] <= 100
    assert classify_volume(3.2) == "EXTREME"
    assert v["ATR"] > 0
    assert snap["calculation_version"].startswith("technical:")


def test_sessions_dst_london():
    summer = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)
    winter = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    assert "LONDON" in active_sessions(summer)
    assert "LONDON" in active_sessions(winter)
    assert winter.astimezone(ZoneInfo("Europe/London")).hour == 12
    # 07:00 UTC is 07:00 GMT (closed) vs 08:00 BST (open)
    assert "LONDON" not in active_sessions(datetime(2026, 1, 15, 7, 0, tzinfo=timezone.utc))
    assert "LONDON" in active_sessions(datetime(2026, 7, 15, 7, 0, tzinfo=timezone.utc))
    st = session_state(summer)
    assert st.seconds_to_next >= 0
    assert st.next_session in ("ASIA", "LONDON", "NEW_YORK")


def test_london_new_york_overlap_windows():
    winter_ov = datetime(2026, 1, 15, 15, 0, tzinfo=timezone.utc)
    winter_no = datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)
    summer_ov = datetime(2026, 7, 15, 14, 0, tzinfo=timezone.utc)
    asia_ln = datetime(2026, 1, 15, 8, 30, tzinfo=timezone.utc)
    assert "LONDON_NEW_YORK" in active_sessions(winter_ov)
    assert "LONDON_NEW_YORK" not in active_sessions(winter_no)
    assert "LONDON_NEW_YORK" in active_sessions(summer_ov)
    assert "ASIA_LONDON" in active_sessions(asia_ln)
    st = overlap_status("LONDON_NEW_YORK", winter_ov)
    assert st["active"] is True
    assert st["remainingSeconds"] > 0
    nxt = overlap_status("LONDON_NEW_YORK", winter_no)
    assert nxt["active"] is False
    assert nxt["untilStartSeconds"] > 0


def test_regime_and_mtf_tags():
    kl = synth()
    v = compute_features("AAA_USDT", "15m", kl, kl.time[-1])["values"]
    tags = regime_tags(v)
    assert ema_trend(v) in tags
    assert any(t in tags for t in ("TREND_UP", "TREND_DOWN", "RANGE"))


def test_risk_geometry_long_short():
    cfg = RiskConfig(atr_stop_mult=1.5, min_risk_reward=1.5, initial_capital=10_000)
    long = geometry("LONG", 100, 2, cfg)
    short = geometry("SHORT", 100, 2, cfg)
    assert long["stopLoss"] < 100 < long["takeProfit"]
    assert short["takeProfit"] < 100 < short["stopLoss"]
    assert long["riskReward"] >= 1.5
    ok, fail = validate(
        cfg=cfg,
        direction="LONG",
        geo=long,
        liquidity_score=80,
        spread_pct=0.01,
        data_age_s=5,
        open_positions=0,
        symbol_exposure=0,
        total_exposure=0,
        daily_pnl_frac=0,
        drawdown=0,
        duplicate=False,
        in_cooldown=False,
        session_ok=True,
    )
    assert ok and not fail
    ok2, fail2 = validate(
        cfg=cfg,
        direction="LONG",
        geo=long,
        liquidity_score=80,
        spread_pct=0.01,
        data_age_s=120,
        open_positions=0,
        symbol_exposure=0,
        total_exposure=0,
        daily_pnl_frac=0,
        drawdown=0,
        duplicate=False,
        in_cooldown=False,
        session_ok=True,
    )
    assert not ok2 and "NO_SIGNAL_DATA_STALE" in fail2


def test_session_dead_zone_utc():
    """20:00-24:00 UTC has no active cash session (Asia/London/NY union covers 00:00-20:00)."""
    for hour in (20, 21, 22, 23):
        assert active_sessions(datetime(2026, 8, 29, hour, 30, tzinfo=timezone.utc)) == []
    assert active_sessions(datetime(2026, 8, 29, 12, 0, tzinfo=timezone.utc)) != []
    assert active_sessions(datetime(2026, 8, 30, 0, 0, tzinfo=timezone.utc)) != []


def test_strategies_no_longer_hard_gate_on_session():
    """v1.3/v1.2/continuation:v1.1: session is informational, not a pass/fail gate (see
    docs/market/sessions.md). A snap timestamped in the dead zone must not fail on session."""
    kl = synth()
    v = compute_features("AAA_USDT", "15m", kl, kl.time[-1])["values"]
    dead_zone = datetime(2026, 8, 29, 21, 0, tzinfo=timezone.utc)
    assert active_sessions(dead_zone) == []
    snap = {
        "symbol": "AAA_USDT",
        "timeframe": "15m",
        "timestamp": kl.time[-1],
        "values": v,
        "mtf": {"perTimeframe": {"15m": "TREND_UP", "1h": "TREND_UP"}, "alignmentScore": 100},
        "regimeTags": ["TREND_UP"],
        "primaryRegime": "TREND_UP",
        "sessions": [],
        "liquidityScore": 80,
        "now": dead_zone,
    }
    rows = evaluate_all(snap, only_ids=["momentum_breakout_long", "momentum_breakdown_short", "mean_reversion"])
    assert rows
    for r in rows:
        assert "session blocked" not in (r["reasons"].get("failed") or []), r["strategyId"]

    # mtf_trend_continuation hard-fails earlier (trend/HTF layers) on this minimal synthetic
    # snap before ever reaching the session layer, so assert the switch directly instead of
    # threading a full passing snap through every prior layer.
    assert STRATEGIES["mtf_trend_continuation"]["config"]["use_session_filter"] is False


def test_strategy_eval_returns_reasons():
    kl = synth()
    v = compute_features("AAA_USDT", "15m", kl, kl.time[-1])["values"]
    snap = {
        "symbol": "AAA_USDT",
        "timeframe": "15m",
        "timestamp": kl.time[-1],
        "values": v,
        "mtf": {"perTimeframe": {"15m": "TREND_UP", "1h": "TREND_UP"}, "alignmentScore": 100},
        "regimeTags": ["TREND_UP"],
        "primaryRegime": "TREND_UP",
        "sessions": ["LONDON"],
        "liquidityScore": 80,
        "now": datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc),
    }
    rows = evaluate_all(snap)
    assert {r["strategyId"] for r in rows} >= {"momentum_breakout_long", "mean_reversion"}
    for r in rows:
        assert "reasons" in r
        assert "passed" in r["reasons"]


def test_backtest_includes_costs_and_segments():
    kl = synth(160)
    res = run_backtest(symbol="AAA_USDT", kl=kl, strategy_id="momentum_breakout_long", fee=0.0004, slippage=0.0002)
    assert "total_return" in res
    assert res["fees"] >= 0
    assert "by_session" in res
    assert "by_regime" in res
    assert "equity_curve" in res
    wf = walk_forward("AAA_USDT", synth(220), "mean_reversion", is_bars=80, oos_bars=30)
    assert "robustness" in wf


def test_event_study_and_analogues():
    kl = synth(100)
    study = event_study(kl, lambda v: float(v.get("relative_volume") or 0) > 1.2, symbol="AAA_USDT")
    assert "horizons" in study
    hist = []
    for i in range(40, 80):
        hist.append(({"volatility_percentile": 50, "relative_volume": 1.2, "RSI": 55, "EMA_slope": 0.01, "current_funding": 0}, [0.01]))
    cur = {"volatility_percentile": 55, "relative_volume": 1.3, "RSI": 56, "EMA_slope": 0.01, "current_funding": 0}
    a = analogues(cur, hist, k=5)
    assert a["method"] == "weighted_euclidean"
    assert a["k"] == 5


def test_backtest_cash_identity_and_no_catalog_mutation():
    kl = synth(160)
    before = deepcopy(STRATEGIES["momentum_breakout_long"]["config"])
    res = run_backtest(symbol="AAA_USDT", kl=kl, strategy_id="momentum_breakout_long", fee=0.0004, slippage=0.0002)
    pnls = sum(t["net_pnl"] for t in res["trades"])
    assert abs(res["final_equity"] - (res["initialCapital"] + pnls)) < 1e-6
    assert STRATEGIES["momentum_breakout_long"]["config"] == before
    sensitivity("AAA_USDT", synth(100), "momentum_breakout_long")
    assert STRATEGIES["momentum_breakout_long"]["config"] == before


def test_mtf_aggregates_closed_hours():
    kl = synth(80)
    out = enrich_klines({"Min15": kl})
    assert "Min60" in out
    assert len(out["Min60"].close) == len(kl.close) // 4


def test_paper_long_roundtrip():
    cfg = RiskConfig(initial_capital=10_000)
    geo = geometry("LONG", 100.0, 2.0, cfg)
    book = empty_book(10_000)
    sig = {
        "id": "s1",
        "status": "TRIGGERED",
        "direction": "LONG",
        "symbol": "AAA_USDT",
        "positionSize": geo["positionSize"],
        "stopLoss": geo["stopLoss"],
        "takeProfit": geo["takeProfit"],
        "strategy": "t",
    }
    on_signal(book, sig, 100.0, cfg)
    assert sig["status"] == "ACTIVE"
    assert book["openCount"] == 1
    assert abs(book["equity"] - 10_000) < 20
    on_price(book, {"AAA_USDT": geo["takeProfit"]})
    assert book["openCount"] == 0
    assert book["closed"]
    assert book["closed"][0]["reason"] == "take_profit"


def test_merge_keeps_candidate_evals():
    from app.trading.signals import merge_signals

    incoming = [
        {"id": "1", "symbol": "AAA_USDT", "strategyId": "momentum_breakout_long", "status": "CANDIDATE"},
        {"id": "2", "symbol": "BBB_USDT", "strategyId": "mean_reversion", "status": "ACTIVE"},
    ]
    out = merge_signals([], incoming)
    assert {s["id"] for s in out} == {"1", "2"}
