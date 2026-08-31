"""Trader performance metrics — deterministic, paper closed trades."""

from __future__ import annotations

from app.storage.memory import STORE
from app.trading.paper import empty_book
from app.trading.performance.behavior import behavior_analytics
from app.trading.performance.closed import normalize_closed_from_paper
from app.trading.performance.engine import build_performance_snapshot
from app.trading.performance.metrics import core_metrics, equity_curve
from app.trading.performance.rr import rr_analytics
from app.trading.risk import RiskConfig


def _closed(n_win: int = 3, n_loss: int = 2) -> list[dict]:
    rows = []
    t0 = 1_700_000_000.0
    for i in range(n_win):
        rows.append(
            {
                "id": f"w{i}",
                "signalId": f"s_w{i}",
                "symbol": "BTC_USDT",
                "direction": "LONG",
                "strategy": "continuation",
                "entry": 100.0,
                "exit": 103.0,
                "qty": 1.0,
                "stopLoss": 99.0,
                "takeProfit": 103.0,
                "openedAt": t0 + i * 3600,
                "closedAt": t0 + i * 3600 + 600,
                "feesPaid": 0.04,
                "leverage": 2.0,
                "maxFavorableR": 3.5,
                "maxAdverseR": 0.3,
                "realizedR": 3.0,
            }
        )
    for i in range(n_loss):
        rows.append(
            {
                "id": f"l{i}",
                "signalId": f"s_l{i}",
                "symbol": "ETH_USDT",
                "direction": "SHORT",
                "strategy": "continuation",
                "entry": 50.0,
                "exit": 51.0,
                "qty": 2.0,
                "stopLoss": 49.5,
                "takeProfit": 48.0,
                "openedAt": t0 + 10_000 + i * 3600,
                "closedAt": t0 + 10_000 + i * 3600 + 900,
                "feesPaid": 0.04,
                "leverage": 5.0,
                "maxFavorableR": 0.2,
                "maxAdverseR": 1.5,
                "realizedR": -2.0,
            }
        )
    return rows


def test_normalize_and_core_metrics():
    book = empty_book(10_000)
    book["closed"] = _closed()
    trades = normalize_closed_from_paper(book, [])
    assert len(trades) == 5
    assert all(t.get("netPnl") is not None for t in trades)
    m = core_metrics(trades, 10_000)
    assert m["sampleSize"] == 5
    assert m["winningTrades"] == 3
    assert m["losingTrades"] == 2
    assert m["winRate"] == 0.6
    assert m["netPnl"] is not None
    assert m["expectancy"] is not None
    assert m["formulas"]["expectancy"]
    assert m["drawdown"]["maxDrawdown"] >= 0
    curve = equity_curve(trades, 10_000)
    assert len(curve) == 6
    assert abs(curve[-1]["equity"] - (curve[0]["equity"] + m["netPnl"])) < 1e-6


def test_rr_and_behavior():
    book = empty_book()
    book["closed"] = _closed(4, 4)
    # revenge size after loss
    book["closed"][4]["qty"] = 1.0
    book["closed"][5]["qty"] = 2.0
    book["closed"][4]["direction"] = "LONG"
    book["closed"][4]["exit"] = 99.0  # loss if entry 100 stop style — use explicit pnl path
    trades = normalize_closed_from_paper(book, [])
    # force win flags via net
    for t in trades:
        if t["id"].startswith("w"):
            t["win"] = True
        else:
            t["win"] = False
    rr = rr_analytics(trades, min_sample=3)
    assert "byPlannedRrBucket" in rr
    assert rr["sampleSize"] == 8
    beh = behavior_analytics(trades, min_sample=3)
    assert beh["sampleSize"] == 8
    assert isinstance(beh["patterns"], list)


def test_snapshot_engine_and_api():
    from fastapi.testclient import TestClient

    from app.main import app

    STORE.paper = empty_book(10_000)
    STORE.paper["closed"] = _closed(6, 4)
    STORE.signals = []
    snap = build_performance_snapshot(STORE, cfg=RiskConfig(), min_sample=5)
    assert snap["overview"]["sampleSize"] == 10
    assert snap["dataQuality"]["source"] == "paper"
    assert "scorecard" in snap
    assert "alerts" in snap
    assert "insights" in snap
    assert snap["label"].startswith("Paper")

    with TestClient(app) as client:
        r = client.get("/api/v1/trading/performance/overview")
        assert r.status_code == 200
        body = r.json()
        assert body["overview"]["sampleSize"] == 10
        assert "equityCurve" not in body["overview"]
        t = client.get("/api/v1/trading/performance/trades?limit=5")
        assert t.status_code == 200
        assert t.json()["total"] == 10
        assert len(t.json()["items"]) == 5
        a = client.get("/api/v1/trading/performance/alerts")
        assert a.status_code == 200
        assert "items" in a.json()


def test_empty_book_honest():
    STORE.paper = empty_book()
    STORE.signals = []
    snap = build_performance_snapshot(STORE, cfg=RiskConfig())
    assert snap["overview"]["sampleSize"] == 0
    assert snap["dataQuality"]["confidence"] == "NONE"
    assert snap["insights"]


def test_ourbit_history_normalize_and_live_snapshot():
    from app.trading.performance.ourbit_live import normalize_ourbit_history_row, unwrap_rows

    raw = {
        "symbol": "BTC_USDT",
        "positionType": 1,
        "closeVol": 0.01,
        "openAvgPrice": 100000,
        "closeAvgPrice": 101000,
        "leverage": 10,
        "realised": 8.5,
        "totalFee": 0.5,
        "holdFee": 0.1,
        "createTime": 1_700_000_000_000,
        "updateTime": 1_700_003_600_000,
        "positionId": 42,
    }
    t = normalize_ourbit_history_row(raw)
    assert t is not None
    assert t["symbol"] == "BTC_USDT"
    assert t["direction"] == "LONG"
    assert t["netPnl"] == 8.5
    assert t["fees"] == 0.5
    assert t["win"] is True
    assert unwrap_rows({"data": {"list": [raw]}})[0]["positionId"] == 42

    STORE.live_closed_trades = [t]
    STORE.live_account_meta = {
        "equityNow": 10008.5,
        "initialCapitalEstimate": 10000.0,
        "syncedAt": 1_700_010_000.0,
        "pagesFetched": 1,
        "note": "test",
    }
    snap = build_performance_snapshot(STORE, cfg=RiskConfig(), source="live", min_sample=1)
    assert snap["source"] == "live"
    assert snap["overview"]["sampleSize"] == 1
    assert snap["overview"]["netPnl"] == 8.5
    assert snap["label"].startswith("Live")
    assert snap["dataQuality"]["source"] == "ourbit_live"
