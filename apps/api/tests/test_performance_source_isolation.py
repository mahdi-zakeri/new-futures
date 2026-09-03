"""Paper vs live performance must never blend. STORE.paper is the standing sim book."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from app.main import app
from app.storage.memory import STORE
from app.trading.paper import empty_book
from app.trading.performance.engine import build_performance_snapshot
from app.trading.risk import RiskConfig

BLEND_KEYS = {
    "blended",
    "blendedPnl",
    "combinedEquity",
    "combinedNetPnl",
    "combinedPnl",
    "combinedRoi",
    "combinedWinRate",
    "liveAndPaper",
    "mergedEquity",
    "mergedPnl",
    "paperPlusLive",
    "totalBoth",
}


def _paper_closed(n_win: int = 6, n_loss: int = 4) -> list[dict]:
    rows = []
    t0 = 1_700_000_000.0
    for i in range(n_win):
        rows.append(
            {
                "id": f"paper-win-{i}",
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
                "realizedR": 3.0,
            }
        )
    for i in range(n_loss):
        rows.append(
            {
                "id": f"paper-loss-{i}",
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
                "realizedR": -2.0,
            }
        )
    return rows


def _live_trade(*, net: float = 8.5) -> dict:
    return {
        "id": "ourbit_live-only-1",
        "exchange": "ourbit",
        "account": "live",
        "symbol": "BTC_USDT",
        "direction": "LONG",
        "entryPrice": 100_000.0,
        "exitPrice": 101_000.0,
        "quantity": 0.01,
        "leverage": 10.0,
        "fees": 0.5,
        "funding": 0.1,
        "netPnl": net,
        "grossPnl": net + 0.5,
        "win": net > 0,
        "entryTime": 1_700_000_000.0,
        "exitTime": 1_700_003_600.0,
    }


def _seed_both() -> None:
    STORE.paper = empty_book(10_000)
    STORE.paper["closed"] = _paper_closed()
    STORE.signals = []
    STORE.intel = []
    STORE.live_closed_trades = [_live_trade()]
    STORE.live_account_meta = {
        "equityNow": 10008.5,
        "initialCapitalEstimate": 10000.0,
        "syncedAt": time.time(),
        "pagesFetched": 1,
        "note": "test isolation",
    }


def _collect_keys(obj: object, found: set[str] | None = None) -> set[str]:
    found = found if found is not None else set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            found.add(str(k))
            _collect_keys(v, found)
    elif isinstance(obj, list):
        for item in obj:
            _collect_keys(item, found)
    return found


def test_engine_isolates_paper_and_live_when_both_present():
    _seed_both()
    paper = build_performance_snapshot(STORE, cfg=RiskConfig(), source="paper", min_sample=1)
    live = build_performance_snapshot(STORE, cfg=RiskConfig(), source="live", min_sample=1)

    paper_ids = {t["id"] for t in paper["trades"]}
    live_ids = {t["id"] for t in live["trades"]}
    assert paper_ids == {f"paper-win-{i}" for i in range(6)} | {f"paper-loss-{i}" for i in range(4)}
    assert live_ids == {"ourbit_live-only-1"}
    assert paper_ids.isdisjoint(live_ids)
    assert all(t.get("account") != "live" for t in paper["trades"])
    assert all(t.get("account") != "paper" for t in live["trades"])
    assert paper["overview"]["sampleSize"] == 10
    assert live["overview"]["sampleSize"] == 1
    assert live["overview"]["netPnl"] == 8.5
    assert paper["overview"]["netPnl"] != live["overview"]["netPnl"]
    assert paper["source"] == "paper"
    assert live["source"] == "live"
    assert "combined" not in (paper.get("label") or "").lower()
    assert BLEND_KEYS.isdisjoint(_collect_keys(paper))
    assert BLEND_KEYS.isdisjoint(_collect_keys(live))


def test_live_snapshot_strips_paper_account_rows_if_injected():
    _seed_both()
    STORE.live_closed_trades = [
        _live_trade(),
        {
            "id": "sneaky-paper",
            "account": "paper",
            "exchange": "paper",
            "symbol": "DOGE_USDT",
            "netPnl": 9_999.0,
            "win": True,
            "exitTime": 1_700_010_000.0,
        },
    ]
    live = build_performance_snapshot(STORE, cfg=RiskConfig(), source="live", min_sample=1)
    ids = {t["id"] for t in live["trades"]}
    assert "sneaky-paper" not in ids
    assert live["overview"]["sampleSize"] == 1
    assert live["overview"]["netPnl"] == 8.5


def test_http_paper_and_live_routes_stay_isolated():
    _seed_both()
    with TestClient(app) as client:
        paper = client.get("/api/v1/trading/performance/paper")
        live = client.get("/api/v1/trading/performance/live")
        via_q_paper = client.get("/api/v1/trading/performance?source=paper")
        via_q_live = client.get("/api/v1/trading/performance?source=live")
        rr = client.get("/api/v1/trading/performance/risk-reward?source=live")
        beh = client.get("/api/v1/trading/performance/behavior?source=paper")
        cmp = client.get("/api/v1/trading/compare")
        book = client.get("/api/v1/trading/paper")

    assert paper.status_code == 200
    assert live.status_code == 200
    pbody, lbody = paper.json(), live.json()
    assert pbody["source"] == "paper"
    assert lbody["source"] == "live"
    assert {t["id"] for t in pbody["trades"]} == {t["id"] for t in via_q_paper.json()["trades"]}
    assert {t["id"] for t in lbody["trades"]} == {t["id"] for t in via_q_live.json()["trades"]}
    assert "ourbit_live-only-1" not in {t["id"] for t in pbody["trades"]}
    assert all(not str(t["id"]).startswith("paper-") for t in lbody["trades"])
    assert pbody["overview"]["sampleSize"] == 10
    assert lbody["overview"]["sampleSize"] == 1
    assert BLEND_KEYS.isdisjoint(_collect_keys(pbody) | _collect_keys(lbody))
    assert rr.status_code == 200 and rr.json().get("source") == "live"
    assert beh.status_code == 200 and beh.json().get("source") == "paper"
    cbody = cmp.json()
    assert "paper" in cbody and "backtests" in cbody
    assert "combinedPnl" not in cbody
    assert cbody["paper"]["source"] == "paper"
    assert BLEND_KEYS.isdisjoint(_collect_keys(cbody))
    assert book.json().get("source") == "paper"
    assert book.json().get("equity") == STORE.paper.get("equity")


def test_no_blended_fields_on_affected_endpoints():
    _seed_both()
    with TestClient(app) as client:
        payloads = [
            client.get("/api/v1/trading/performance/paper").json(),
            client.get("/api/v1/trading/performance/live").json(),
            client.get("/api/v1/trading/performance/overview?source=paper").json(),
            client.get("/api/v1/trading/performance/overview?source=live").json(),
            client.get("/api/v1/trading/compare").json(),
            client.get("/api/v1/trading/paper").json(),
            client.get("/api/v1/trading/positions").json(),
        ]
    for body in payloads:
        keys = _collect_keys(body)
        assert BLEND_KEYS.isdisjoint(keys), keys & BLEND_KEYS
