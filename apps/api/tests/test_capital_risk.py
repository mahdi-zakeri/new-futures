"""Capital-at-risk over REAL Ourbit history. Read-only; STORE.paper must never be touched."""

from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.storage.memory import STORE
from app.trading.performance.capital_risk import (
    BASIS_FULL_NOTIONAL,
    BASIS_STOP_LOSS,
    EQUITY_UNAVAILABLE,
    annotate_capital_at_risk,
    backsolve_equity_series,
    capital_at_risk_for_trade,
    fetch_contract_sizes,
)
from app.trading.performance.ourbit_live import fetch_live_closed_trades


def _trade(id_: str, *, quantity=None, entryPrice=None, stopDistance=None, netPnl=0.0, exitTime=1000.0):
    return {
        "id": id_,
        "symbol": "TEST_USDT",
        "quantity": quantity,
        "entryPrice": entryPrice,
        "stopDistance": stopDistance,
        "netPnl": netPnl,
        "exitTime": exitTime,
    }


# ---- capital_at_risk_for_trade: hand-computed ---------------------------------


def test_stop_loss_basis_exact_pct():
    # qty 10 units, stop distance 2 -> cash-at-risk = 2 * 10 = 20 real dollars on equity 1000
    t = _trade("a", quantity=10.0, entryPrice=100.0, stopDistance=2.0)
    out = capital_at_risk_for_trade(t, equity_at_trade=1000.0, safe_threshold_pct=2.0)
    assert out["capitalAtRiskBasis"] == BASIS_STOP_LOSS
    assert out["capitalAtRiskPct"] == pytest.approx(2.0)
    assert out["flaggedHighRisk"] is False  # exactly at threshold, not above it


def test_full_notional_fallback_basis_exact_pct():
    t = _trade("b", quantity=5.0, entryPrice=100.0, stopDistance=None)  # notional = 5*100 = 500
    out = capital_at_risk_for_trade(t, equity_at_trade=1000.0, safe_threshold_pct=2.0)
    assert out["capitalAtRiskBasis"] == BASIS_FULL_NOTIONAL
    assert out["capitalAtRiskPct"] == pytest.approx(50.0)
    assert out["flaggedHighRisk"] is True


def test_contract_size_multiplier_applied_to_raw_quantity():
    """Regression for a real bug found live: `quantity` is exchange CONTRACTS, not underlying
    units (confirmed on the real account: BTC_USDT contractSize=0.0001, and a real trade's
    pre-existing `notional` field read ~$366M against an actual ~$36.6k position). Cash-at-risk
    must apply the real per-symbol contractSize, not assume 1 contract = 1 unit."""
    t = _trade("btc", quantity=4650.0, entryPrice=78760.4, stopDistance=None)
    out = capital_at_risk_for_trade(t, equity_at_trade=1_000_000.0, safe_threshold_pct=2.0, contract_size=0.0001)
    # real units = 4650 * 0.0001 = 0.465 BTC; notional = 0.465 * 78760.4 ≈ 36623.586
    assert out["capitalAtRiskCash"] == pytest.approx(36623.586, rel=1e-4)
    assert out["capitalAtRiskPct"] == pytest.approx(3.6623586, rel=1e-4)


def test_context_example_dollar_into_five_dollars_flagged():
    """The motivating case: a tiny account, no stop, full notional at leverage vastly exceeds
    a sane per-trade risk threshold — must be flagged, not hidden by the good % return."""
    t = _trade("c", quantity=1.0, entryPrice=95.0, stopDistance=None)  # notional = 95, equity 1
    out = capital_at_risk_for_trade(t, equity_at_trade=1.0, safe_threshold_pct=2.0)
    assert out["capitalAtRiskBasis"] == BASIS_FULL_NOTIONAL
    assert out["capitalAtRiskPct"] == pytest.approx(9500.0)
    assert out["flaggedHighRisk"] is True


def test_equity_unavailable_never_fabricates():
    t = _trade("d", quantity=1.0, entryPrice=100.0, stopDistance=10.0)
    out = capital_at_risk_for_trade(t, equity_at_trade=None, safe_threshold_pct=2.0)
    assert out["capitalAtRiskPct"] is None
    assert out["capitalAtRiskBasis"] is None
    assert out["equityBasis"] == EQUITY_UNAVAILABLE
    assert out["flaggedHighRisk"] is False


def test_no_risk_figure_available_never_fabricates():
    t = _trade("e", quantity=None, entryPrice=None, stopDistance=None)
    out = capital_at_risk_for_trade(t, equity_at_trade=1000.0, safe_threshold_pct=2.0)
    assert out["capitalAtRiskPct"] is None
    assert out["capitalAtRiskBasis"] is None


# ---- backsolve_equity_series: hand-computed walk-back -------------------------


def test_backsolve_equity_series_walks_back_by_net_pnl():
    trades = [
        _trade("oldest", netPnl=100.0, exitTime=1.0),
        _trade("middle", netPnl=-50.0, exitTime=2.0),
        _trade("newest", netPnl=30.0, exitTime=3.0),
    ]
    eq = backsolve_equity_series(trades, equity_now=1000.0)
    assert eq["newest"] == pytest.approx(1000.0)
    assert eq["middle"] == pytest.approx(1000.0 - 30.0)
    assert eq["oldest"] == pytest.approx(1000.0 - 30.0 - (-50.0))


def test_backsolve_equity_series_empty_when_equity_now_missing():
    assert backsolve_equity_series([_trade("a")], equity_now=None) == {}


# ---- annotate_capital_at_risk: aggregate + flagging ---------------------------


def test_annotate_aggregate_and_flagged_list():
    trades = [
        _trade("safe", quantity=1.0, entryPrice=100.0, stopDistance=1.0, netPnl=0.0, exitTime=2.0),  # 0.1% of 1000
        _trade("risky", quantity=3.0, entryPrice=100.0, stopDistance=None, netPnl=0.0, exitTime=1.0),  # 30% of 1000
    ]
    annotated, summary = annotate_capital_at_risk(trades, equity_now=1000.0, safe_threshold_pct=2.0)
    by_id = {t["id"]: t for t in annotated}
    assert by_id["safe"]["flaggedHighRisk"] is False
    assert by_id["risky"]["flaggedHighRisk"] is True
    assert by_id["safe"]["riskPct"] == by_id["safe"]["capitalAtRiskPct"]  # long-reserved field populated too
    assert summary["flaggedCount"] == 1
    assert "risky" in summary["flaggedTradeIds"]
    assert summary["minPct"] == pytest.approx(0.1)
    assert summary["maxPct"] == pytest.approx(30.0)
    assert summary["safeThresholdPct"] == 2.0


def test_annotate_does_not_mutate_input_dicts():
    original = _trade("x", quantity=5.0, entryPrice=100.0, stopDistance=1.0)
    snapshot = copy.deepcopy(original)
    annotate_capital_at_risk([original], equity_now=1000.0, safe_threshold_pct=2.0)
    assert original == snapshot


# ---- Read-only enforcement + STORE.paper isolation ----------------------------


class _ReadOnlyFakeClient:
    """Only history_positions/assets implemented — any other attribute access (a write/order
    method, or anything unexpected) raises immediately, failing the test loudly."""

    def __init__(self):
        self.calls: list[str] = []

    async def history_positions(self, **params):
        self.calls.append("history_positions")
        return {
            "data": [
                {
                    "symbol": "BTC_USDT",
                    "positionType": 1,
                    "openAvgPrice": 100.0,
                    "closeAvgPrice": 105.0,
                    "closeVol": 1.0,
                    "leverage": 10,
                    "realised": 5.0,
                    "totalFee": 0.1,
                    "createTime": 1_700_000_000_000,
                    "updateTime": 1_700_000_100_000,
                    "positionId": "p1",
                }
            ]
        }

    async def assets(self):
        self.calls.append("assets")
        return [{"currency": "USDT", "equity": 1000.0}]

    async def contract_detail(self, symbol=None):
        self.calls.append("contract_detail")
        return [{"symbol": "BTC_USDT", "contractSize": 0.0001}]

    def __getattr__(self, name):
        def _boom(*a, **k):
            raise AssertionError(f"read-only violation: OurbitClient.{name}() was called")

        return _boom


@pytest.mark.asyncio
async def test_fetch_contract_sizes_reads_real_contract_detail():
    client = _ReadOnlyFakeClient()
    sizes = await fetch_contract_sizes(client)
    assert sizes == {"BTC_USDT": 0.0001}
    assert client.calls == ["contract_detail"]


@pytest.mark.asyncio
async def test_fetch_live_closed_trades_never_calls_anything_but_reads():
    client = _ReadOnlyFakeClient()
    trades, meta = await fetch_live_closed_trades(client, max_pages=1)
    assert set(client.calls) == {"history_positions", "assets", "contract_detail"}
    assert "capitalAtRisk" in meta
    assert len(trades) == 1
    assert trades[0]["capitalAtRiskBasis"] in (BASIS_STOP_LOSS, BASIS_FULL_NOTIONAL)
    # BTC_USDT contractSize=0.0001 applied: qty 1.0 contract * 0.0001 * entry 100 = 0.01 notional
    assert trades[0]["capitalAtRiskCash"] == pytest.approx(0.01, rel=1e-3)


@pytest.mark.asyncio
async def test_store_paper_never_touched_by_capital_risk_path():
    sentinel = {"positions": ["do-not-touch"], "closed": ["do-not-touch"], "marker": object()}
    STORE.paper = sentinel
    try:
        client = _ReadOnlyFakeClient()
        await fetch_live_closed_trades(client, max_pages=1)
        assert STORE.paper is sentinel  # identity, not just equality — never replaced or mutated
        assert STORE.paper["positions"] == ["do-not-touch"]
    finally:
        from app.trading.paper import empty_book

        STORE.paper = empty_book()


def test_positions_endpoint_additive_and_read_only(monkeypatch):
    """API round-trip: existing open/history untouched, riskAnalysis additive, mocked client
    never receives a write-shaped call."""
    from app.security.deps import get_client

    fake = _ReadOnlyFakeClient()

    async def _open_positions(symbol=None):
        fake.calls.append("open_positions")
        return {"data": []}

    fake.open_positions = _open_positions

    STORE.paper = {
        "positions": [],
        "closed": [
            {
                "id": "paper-only-injected",
                "account": "paper",
                "symbol": "DOGE_USDT",
                "netPnl": 50_000.0,
                "qty": 1000,
                "entry": 0.1,
                "exit": 0.2,
            }
        ],
        "equity": 60_000.0,
    }

    app.dependency_overrides[get_client] = lambda: fake
    try:
        with TestClient(app) as tc:
            r = tc.get("/api/v1/positions")
            assert r.status_code == 200
            body = r.json()
            assert body["open"] == {"data": []}
            assert "history" in body
            assert body["source"] == "live"
            assert body["riskAnalysis"]["available"] is True
            assert "summary" in body["riskAnalysis"]
            risk_ids = {t.get("id") for t in (body["riskAnalysis"].get("trades") or [])}
            assert "paper-only-injected" not in risk_ids
            for t in body["riskAnalysis"].get("trades") or []:
                assert t.get("account") != "paper"
        assert set(fake.calls) == {"open_positions", "history_positions", "assets", "contract_detail"}
    finally:
        from app.trading.paper import empty_book

        STORE.paper = empty_book()
        app.dependency_overrides.pop(get_client, None)
