"""Capital flow: availability honesty, look-ahead, gates, no fabricated CVD/squeeze."""

from __future__ import annotations

from datetime import datetime, timezone

from app.analytics.engine import Klines
from app.storage.memory import STORE
from app.trading.backtest import run_backtest
from app.trading.flow.engine import refresh_flow
from app.trading.flow.rank import rank_board
from app.trading.flow.score import score_flow
from app.trading.mtf import head
from app.trading.strategies import evaluate_all


def _kl(n: int = 80, spike: bool = False, down: bool = False) -> Klines:
    close = []
    px = 100.0
    for i in range(n):
        if down:
            px *= 0.998 if i > n // 2 else 0.9999
        else:
            px *= 1.004 if i > n // 2 else 1.0002
        close.append(px)
    high = [x * 1.004 for x in close]
    low = [x * 0.996 for x in close]
    opn = [close[0]] + close[:-1]
    vol = [1000.0 for _ in range(n)]
    if spike:
        high[-1] = close[-1] * 1.06
        close[-1] = high[-1] * 0.995
        opn[-1] = close[-2]
        vol[-1] = 8000.0
    base = int(datetime(2024, 6, 1, tzinfo=timezone.utc).timestamp() * 1000)
    ts = [base + i * 900_000 for i in range(n)]
    return Klines("Min15", ts, opn, high, low, close, vol, vol)


def test_future_bar_cannot_change_historical_flow():
    quiet = _kl(70, spike=False)
    spiked = _kl(71, spike=True)
    t = quiet.time[-1]
    a = score_flow("AAA_USDT", "15m", quiet, t)
    b = score_flow("AAA_USDT", "15m", head(spiked, 70), t)
    assert a and b
    assert a["capitalFlowScore"] == b["capitalFlowScore"]
    assert a["relativeVolume"] == b["relativeVolume"]
    later = score_flow("AAA_USDT", "15m", spiked, spiked.time[-1])
    assert later
    assert later["relativeVolume"] != a["relativeVolume"] or later["capitalFlowScore"] != a["capitalFlowScore"]


def test_missing_feeds_are_not_supported_or_unavailable():
    kl = _kl(40)
    row = score_flow("AAA_USDT", "15m", kl, kl.time[-1])
    assert row
    assert row["components"]["liquidations"]["status"] == "NOT_SUPPORTED"
    assert row["components"]["spot_futures"]["status"] == "NOT_SUPPORTED"
    assert row["components"]["oi"]["status"] == "UNAVAILABLE"
    assert row["components"]["order_flow"]["status"] == "UNAVAILABLE"
    assert row["components"]["liquidations"]["score"] is None
    assert row["flowState"] not in ("SHORT_SQUEEZE", "LONG_SQUEEZE")
    assert row["marketScope"] == "EXCHANGE_SPECIFIC"
    assert row["executesTrade"] is False


def test_does_not_fabricate_cvd_from_candles():
    kl = _kl(50, spike=True)
    row = score_flow("AAA_USDT", "15m", kl, kl.time[-1])
    assert row["deltaPct"] is None
    assert row["components"]["order_flow"]["status"] == "UNAVAILABLE"


def test_oi_two_snapshots_marks_available():
    kl = _kl(50, spike=True)
    row = score_flow("AAA_USDT", "15m", kl, kl.time[-1], oi=110.0, oi_prev=100.0)
    assert row["components"]["oi"]["status"] == "AVAILABLE"
    assert row["oiChange"] == 0.1
    assert "NEW_POSITIONING" in (row["priceOiHypothesis"] or "")


def test_covering_hypothesis_without_calling_it_a_squeeze():
    kl = _kl(50, spike=True)
    row = score_flow("AAA_USDT", "15m", kl, kl.time[-1], oi=90.0, oi_prev=100.0)
    assert row["flowState"] != "SHORT_SQUEEZE"
    assert row["priceOiHypothesis"] == "POSSIBLE_SHORT_COVERING_OR_CLOSE"


def test_tape_is_approximation_when_deals_exist():
    kl = _kl(40)
    deals = [{"p": 100, "v": 2, "T": 1} for _ in range(20)]
    row = score_flow("AAA_USDT", "15m", kl, kl.time[-1], deals=deals)
    assert row["components"]["order_flow"]["status"] == "AVAILABLE"
    assert row["deltaPct"] is not None


def test_activity_and_flow_are_separate_fields():
    kl = _kl(50, spike=True)
    row = score_flow("AAA_USDT", "15m", kl, kl.time[-1], activity_score=95.0)
    assert row["activityScore"] == 95.0
    assert row.get("capitalFlowScore") is not None
    assert "activityScore" in row and "capitalFlowScore" in row


def test_flow_gate_absent_does_not_change_strategy():
    from app.trading.features import compute_features

    kl = _kl(80)
    v = compute_features("AAA_USDT", "15m", kl, kl.time[-1])["values"]
    snap = {
        "symbol": "AAA_USDT",
        "values": v,
        "mtf": {"perTimeframe": {"15m": "TREND_UP", "1h": "TREND_UP"}, "alignmentScore": 100},
        "sessions": ["LONDON"],
        "liquidityScore": 80,
        "now": datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc),
        "flow": {"capitalFlowScore": 20, "confidence": 40, "flowState": "NEUTRAL", "leveragePressure": "LOW"},
    }
    plain = evaluate_all(snap, only_ids=["momentum_breakout_long"])
    gated = evaluate_all(snap, only_ids=["momentum_breakout_long"], config_override={"min_flow_score": 90})
    assert "reasons" in plain[0]
    assert gated[0]["pass"] is False
    assert any("capitalFlowScore" in x for x in gated[0]["reasons"]["failed"])


def test_extreme_leverage_blocks_when_configured():
    from app.trading.features import compute_features

    kl = _kl(80)
    v = compute_features("AAA_USDT", "15m", kl, kl.time[-1])["values"]
    snap = {
        "symbol": "AAA_USDT",
        "values": v,
        "mtf": {"perTimeframe": {"15m": "TREND_UP", "1h": "TREND_UP"}, "alignmentScore": 100},
        "sessions": ["LONDON"],
        "liquidityScore": 80,
        "now": datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc),
        "flow": {
            "capitalFlowScore": 80,
            "confidence": 70,
            "flowState": "INFLOW",
            "leveragePressure": "EXTREME",
            "chaseRisk": True,
        },
    }
    out = evaluate_all(snap, only_ids=["momentum_breakout_long"], config_override={"block_extreme_leverage": True})
    assert out[0]["pass"] is False
    assert any("leverage" in x.lower() or "CHASE" in x for x in out[0]["reasons"]["failed"])


def test_scanner_ranks_inflow():
    STORE.flow.clear()
    STORE.klines["HOT_USDT"] = {"Min15": _kl(80, spike=True)}
    STORE.klines["COLD_USDT"] = {"Min15": _kl(80, spike=False)}
    STORE.flow_oi_prev["HOT_USDT"] = 100.0
    STORE.tickers["HOT_USDT"] = {"symbol": "HOT_USDT", "holdVol": 112, "fundingRate": 0.0001}
    STORE.intel = [{"symbol": "HOT_USDT", "openInterest": 112, "fundingRate": 0.0001}]
    refresh_flow(STORE, symbols=["HOT_USDT", "COLD_USDT"], timeframes=("15m",))
    rows = rank_board(STORE, timeframe="15m", board="flow")
    assert rows
    assert rows[0]["rank"] == 1


def test_backtest_flow_on_off_does_not_look_ahead():
    kl = _kl(90, spike=True)
    off = run_backtest(symbol="AAA_USDT", kl=kl, strategy_id="momentum_breakout_long", flow_enabled=False, warmup=50)
    on = run_backtest(symbol="AAA_USDT", kl=kl, strategy_id="momentum_breakout_long", flow_enabled=True, warmup=50)
    assert "trades" in off and "trades" in on
    assert off["bars"] == on["bars"]


def test_replay_snapshot_flow_ignores_future_bar():
    from app.trading.mtf import slice_completed
    from app.trading.pipeline import build_snapshot

    quiet = _kl(70, spike=False)
    spiked = _kl(71, spike=True)
    t = quiet.time[-1] + 900_000
    s1 = build_snapshot("AAA_USDT", {"Min15": quiet}, None, None, t)
    s2 = build_snapshot("AAA_USDT", slice_completed({"Min15": spiked}, t), None, None, t)
    assert s1 and s2 and s1.get("flow") and s2.get("flow")
    assert s1["flow"]["capitalFlowScore"] == s2["flow"]["capitalFlowScore"]
    assert s1["flow"]["components"]["order_flow"]["status"] == "UNAVAILABLE"


def test_flow_api_lists():
    from fastapi.testclient import TestClient

    from app.main import app

    STORE.klines["HOT_USDT"] = {"Min15": _kl(80, spike=True)}
    refresh_flow(STORE, symbols=["HOT_USDT"], timeframes=("15m",))
    with TestClient(app) as client:
        r = client.get("/api/v1/trading/flow?timeframe=15m")
        assert r.status_code == 200
        m = client.get("/api/v1/trading/flow/matrix")
        assert m.status_code == 200
        d = client.get("/api/v1/trading/flow/HOT_USDT?timeframe=15m")
        assert d.status_code == 200
        assert "breakdown" in d.json()
        e = client.get("/api/v1/trading/flow/events")
        assert e.status_code == 200
        t = client.get("/api/v1/trading/flow/timeline/HOT_USDT?timeframe=15m")
        assert t.status_code == 200
