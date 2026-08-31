"""Historical replay: no look-ahead, one trading path, reproducible."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.analytics.engine import Klines
from app.main import create_app
from app.storage.memory import STORE
from app.trading.lifecycle import apply_position
from app.trading.lifecycle_policy import LifecyclePolicy
from app.trading.mtf import bar_ms, head, slice_completed, to_ms
from app.trading.replay import ReplayError, create_session

from test_continuation import _cycles

SID = "momentum_breakout_long"
SYMBOL = "AAA_USDT"


def _load(kl: Klines) -> None:
    STORE.klines[SYMBOL] = {"Min15": kl}


def _closes(kl: Klines) -> list[int]:
    step = bar_ms(kl)
    return [to_ms(t) + step for t in kl.time]


def _session(kl: Klines, **kw):
    _load(kl)
    return create_session(STORE, symbol=SYMBOL, strategy_id=SID, timeframe="15m", **kw)


IDS = ("tradeId", "signalId", "id")


def _scrub(rows: list[dict]) -> list[dict]:
    """Signal ids are random by design; everything else must match run to run."""
    return [{k: v for k, v in row.items() if k not in IDS} for row in rows]


def test_slice_completed_drops_the_forming_higher_timeframe_bar():
    base = int(datetime(2026, 5, 4, 8, 0, tzinfo=timezone.utc).timestamp() * 1000)
    m60 = Klines(
        "Min60",
        [base, base + 3_600_000, base + 7_200_000],  # opens 08:00, 09:00, 10:00
        [1, 1, 1],
        [2, 2, 9],
        [1, 1, 1],
        [1, 1, 1],
        [1, 1, 1],
        [1, 1, 1],
    )
    at_1015 = base + 2 * 3_600_000 + 15 * 60_000  # a 15m bar closing at 10:15
    kept = slice_completed({"Min60": m60}, at_1015)["Min60"]
    assert len(kept.close) == 2, "the 10:00 hourly bar has not closed at 10:15"
    assert to_ms(kept.time[-1]) == base + 3_600_000
    assert 9 not in kept.high, "the forming bar's high must not be visible"

    at_1100 = base + 3 * 3_600_000
    assert len(slice_completed({"Min60": m60}, at_1100)["Min60"].close) == 3


def test_future_candles_cannot_change_features_or_the_decision_at_t():
    kl = _cycles(12)
    closes = _closes(kl)
    start, end = closes[140], closes[199]

    short = _session(head(kl, 200), start_ts=start, end_ts=end)
    short.run()

    full = _session(kl, start_ts=start, end_ts=end)
    full.run()

    assert short.start_index == full.start_index and short.end_index == full.end_index
    assert len(short.traces) == 60
    assert short.traces == full.traces, "appending later candles changed a past decision"
    assert [e["type"] for e in short.events] == [e["type"] for e in full.events]
    assert short.metrics()["equity"] == full.metrics()["equity"]


def test_higher_timeframe_is_never_read_ahead_of_the_clock():
    kl = _cycles(12)
    sess = _session(kl, start_ts=_closes(kl)[150], end_ts=_closes(kl)[170])
    sess.run()
    step = bar_ms(kl)
    for trace in sess.traces:
        series = slice_completed(STORE.klines[SYMBOL], trace["virtualTs"])
        for name, kept in series.items():
            assert to_ms(kept.time[-1]) + step <= trace["virtualTs"] or name != "Min15"


def test_two_runs_of_the_same_session_produce_identical_trades():
    kl = _cycles(12)
    closes = _closes(kl)
    a = _session(kl, start_ts=closes[100], end_ts=closes[250])
    a.run()
    b = _session(kl, start_ts=closes[100], end_ts=closes[250])
    b.run()
    assert a.trades and _scrub(a.trades) == _scrub(b.trades)
    assert [e["type"] for e in a.events] == [e["type"] for e in b.events]
    for key in ("equity", "trades", "wins", "losses", "averageR", "maxDrawdown", "fees", "expectancy"):
        assert a.metrics()[key] == b.metrics()[key]


def test_stepping_bar_by_bar_equals_one_continuous_run():
    kl = _cycles(12)
    closes = _closes(kl)
    stepped = _session(kl, start_ts=closes[100], end_ts=closes[240])
    while stepped.status not in ("COMPLETED", "FAILED"):
        stepped.step(1)
        stepped.set_status("PAUSED")
        stepped.set_status("RUNNING")
    straight = _session(kl, start_ts=closes[100], end_ts=closes[240])
    straight.run()
    assert stepped.status == "COMPLETED"
    assert _scrub(stepped.trades) == _scrub(straight.trades)
    assert stepped.metrics()["equity"] == straight.metrics()["equity"]


def test_reset_clears_the_book_and_rewinds_the_clock():
    kl = _cycles(12)
    sess = _session(kl, start_ts=_closes(kl)[100], end_ts=_closes(kl)[250])
    sess.run()
    assert sess.trades and sess.signals
    start = sess.start_index
    sess.reset()
    assert sess.index == start - 1
    assert sess.status == "CREATED"
    assert sess.signals == [] and sess.trades == []
    assert sess.paper["positions"] == [] and sess.paper["closed"] == []
    assert sess.paper["balance"] == sess.cfg.initial_capital
    assert sess.processed == 0


def test_timestamps_come_from_the_bar_not_the_wall_clock():
    kl = _cycles(12)
    closes = _closes(kl)
    sess = _session(kl, start_ts=closes[100], end_ts=closes[250])
    sess.run()
    window = set(closes[100:251])
    for sig in sess.signals:
        assert int(float(sig["createdAt"]) * 1000) in window
        assert float(sig["createdAt"]) < 2e9, "wall clock leaked into createdAt"
    for trade in sess.trades:
        assert int(trade["entryTime"] * 1000) in window
        assert int(trade["exitTime"] * 1000) in window
        assert trade["entryTime"] <= trade["exitTime"]


def test_one_fill_per_signal():
    kl = _cycles(12)
    sess = _session(kl, start_ts=_closes(kl)[100], end_ts=_closes(kl)[300])
    sess.run()
    filled = [p["signalId"] for p in (sess.paper["closed"] + sess.paper["positions"])]
    assert filled
    assert len(filled) == len(set(filled))


def test_same_bar_take_profit_and_stop_resolve_by_policy():
    signal = {
        "id": "sig1",
        "direction": "LONG",
        "status": "ACTIVE",
        "entry": 100.0,
        "stopLoss": 98.0,
        "takeProfit": 104.0,
        "takeProfitFinal": 104.0,
        "createdAt": 1_700_000_000.0,
    }
    position = {
        "id": "pos1",
        "signalId": "sig1",
        "symbol": SYMBOL,
        "direction": "LONG",
        "entry": 100.0,
        "qty": 1.0,
        "qtyInitial": 1.0,
        "stopLoss": 98.0,
        "initialStop": 98.0,
        "takeProfit": 104.0,
        "openedAt": 1_700_000_000.0,
    }
    bar = {"kind": "candle", "ts": 1_700_000_900.0, "last": 101.0, "high": 105.0, "low": 97.0, "eventId": "bar:1"}

    conservative = {**signal}
    pos_c = {**position}
    apply_position(conservative, pos_c, bar, None, LifecyclePolicy(ambiguity_policy="CONSERVATIVE"))
    assert conservative["status"] == "AMBIGUOUS_EXIT"
    assert pos_c["exit"] == 98.0

    optimistic = {**signal}
    pos_o = {**position}
    apply_position(optimistic, pos_o, bar, None, LifecyclePolicy(ambiguity_policy="OPTIMISTIC"))
    assert pos_o["exit"] == 104.0


def test_session_carries_the_configured_ambiguity_policy():
    kl = _cycles(12)
    sess = _session(kl, ambiguity_policy="OPTIMISTIC")
    assert sess.policy.ambiguity_policy == "OPTIMISTIC"
    with pytest.raises(ReplayError):
        _session(kl, ambiguity_policy="GUESS")


def test_replay_refuses_a_period_without_enough_history():
    with pytest.raises(ReplayError):
        _session(_cycles(2))


def test_browser_never_receives_candles_past_the_clock():
    kl = _cycles(12)
    sess = _session(kl, start_ts=_closes(kl)[120], end_ts=_closes(kl)[200])
    view = sess.public()
    assert view["candles"], "history before the start point is context the chart needs"
    assert max(c["i"] for c in view["candles"]) == sess.start_index - 1
    frame = sess.step(3)
    assert [c["i"] for c in frame["candles"]] == [sess.start_index, sess.start_index + 1, sess.start_index + 2]
    assert frame["virtualTs"] == _closes(kl)[sess.start_index + 2]


def test_replay_api_round_trip():
    _load(_cycles(12))
    with TestClient(create_app()) as client:
        made = client.post(
            "/api/v1/trading/replay",
            json={"symbol": SYMBOL, "strategyId": SID, "timeframe": "15m", "capital": 5000, "leverage": 2},
        )
        assert made.status_code == 200, made.text
        body = made.json()
        sid = body["sessionId"]
        assert body["status"] == "CREATED"
        assert body["config"]["candle_source"] == "CLOSED_CANDLES_ONLY"
        assert body["metrics"]["initialCapital"] == 5000

        frame = client.post(f"/api/v1/trading/replay/{sid}/step", json={"n": 5}).json()
        assert frame["status"] == "RUNNING"
        assert len(frame["candles"]) == 5
        assert frame["trace"]["strategyId"] == SID

        assert client.post(f"/api/v1/trading/replay/{sid}/pause").json()["status"] == "PAUSED"
        report = client.post(f"/api/v1/trading/replay/{sid}/run").json()
        assert report["status"] == "COMPLETED"
        assert report["metrics"]["trades"] >= 0
        assert client.get(f"/api/v1/trading/replay/{sid}/trades").status_code == 200
        assert client.get(f"/api/v1/trading/replay/{sid}/decision-traces").json()["items"]

        after_reset = client.post(f"/api/v1/trading/replay/{sid}/reset").json()
        assert after_reset["processed"] == 0 and after_reset["metrics"]["trades"] == 0
        assert client.get("/api/v1/trading/replay").json()["items"][0]["sessionId"] == sid
        assert client.get("/api/v1/trading/replay/nope").status_code == 404


def test_replay_never_touches_the_live_store():
    STORE.signals = []
    STORE.paper["balance"] = 10_000.0
    sess = _session(_cycles(12), start_ts=_closes(_cycles(12))[100], end_ts=_closes(_cycles(12))[250])
    sess.run()
    assert sess.trades
    assert STORE.signals == []
    assert STORE.paper["balance"] == 10_000.0
