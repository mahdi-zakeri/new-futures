"""Honest capital-basis chain for the LIVE performance source (engine.py). Never falls back to
cfg.initial_capital (the PAPER default) — resolves through 4 explicit, always-labeled tiers:
backsolved_equity -> deposit_total -> user_provided -> unavailable. Every tier must be provably
independent of the others, and the paper path must be provably unaffected."""

from __future__ import annotations

import asyncio

from app.trading.performance.engine import build_performance_snapshot
from app.trading.performance.ourbit_live import fetch_deposit_total
from app.trading.risk import RiskConfig


class _FakeTransferClient:
    def __init__(self, payload=None, *, raise_error: bool = False):
        self._payload = payload
        self._raise = raise_error

    async def transfer_record(self, **params):
        if self._raise:
            raise RuntimeError("boom")
        return self._payload


def test_fetch_deposit_total_sums_transfer_in_rows():
    payload = {
        "data": [
            {"amount": "500.5", "type": "IN"},
            {"amount": "250", "type": "in"},
            {"amount": "100", "type": "OUT"},  # excluded — a withdrawal, not a deposit
        ]
    }
    client = _FakeTransferClient(payload)
    total = asyncio.run(fetch_deposit_total(client))
    assert total == 750.5


def test_fetch_deposit_total_none_when_call_fails():
    client = _FakeTransferClient(None, raise_error=True)
    assert asyncio.run(fetch_deposit_total(client)) is None


def test_fetch_deposit_total_none_when_no_rows():
    client = _FakeTransferClient({"data": []})
    assert asyncio.run(fetch_deposit_total(client)) is None


def test_fetch_deposit_total_none_when_unrecognized_shape():
    client = _FakeTransferClient({"data": [{"unexpectedKey": 123}]})
    assert asyncio.run(fetch_deposit_total(client)) is None


def test_fetch_deposit_total_handles_bare_list_payload():
    client = _FakeTransferClient([{"amount": 300, "type": "IN"}])
    assert asyncio.run(fetch_deposit_total(client)) == 300.0


# ---- Persistence.get/set_live_capital_override — a dedicated, non-expiring Redis key,
# distinct from the intel:trading 300s-TTL cache blob. ----


class _FakeRedis:
    def __init__(self):
        self.store: dict[str, str] = {}

    async def get(self, key):
        return self.store.get(key)

    async def set(self, key, value, ex=None):
        assert ex is None, "the override key must never expire — it's user-entered config, not a cache"
        self.store[key] = value

    async def delete(self, key):
        self.store.pop(key, None)


def test_persistence_override_roundtrip_with_fake_redis():
    from app.config import Settings
    from app.storage.persist import Persistence

    p = Persistence(Settings(memory_store=True))
    p.redis = _FakeRedis()

    async def run():
        assert await p.get_live_capital_override() is None
        await p.set_live_capital_override(1234.5)
        assert await p.get_live_capital_override() == 1234.5
        await p.set_live_capital_override(None)
        assert await p.get_live_capital_override() is None

    asyncio.run(run())


def test_persistence_override_none_when_redis_unavailable():
    from app.config import Settings
    from app.storage.persist import Persistence

    p = Persistence(Settings(memory_store=True))
    assert p.redis is None

    async def run():
        assert await p.get_live_capital_override() is None
        await p.set_live_capital_override(999.0)  # must not raise even though it's a no-op
        assert await p.get_live_capital_override() is None

    asyncio.run(run())


# ---- HTTP endpoints ----


def test_live_capital_override_endpoints_roundtrip_and_validate():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as tc:
        r = tc.get("/api/v1/settings/live-capital-override")
        assert r.status_code == 200
        assert r.json() == {"value": None}  # MEMORY_STORE=true in tests -> no redis -> honest None

        bad = tc.post("/api/v1/settings/live-capital-override", json={"value": -5.0})
        assert bad.status_code == 400

        bad_zero = tc.post("/api/v1/settings/live-capital-override", json={"value": 0})
        assert bad_zero.status_code == 400

        ok = tc.post("/api/v1/settings/live-capital-override", json={"value": 2000.0})
        assert ok.status_code == 200
        assert ok.json() == {"value": 2000.0}

        clear = tc.post("/api/v1/settings/live-capital-override", json={"value": None})
        assert clear.status_code == 200
        assert clear.json() == {"value": None}


def _trade(id_: str, net_pnl: float, win: bool) -> dict:
    return {
        "id": id_,
        "account": "live",
        "symbol": "BTC_USDT",
        "direction": "LONG",
        "netPnl": net_pnl,
        "win": win,
        "quantity": 1.0,
        "leverage": 2.0,
        "entryTime": 1_700_000_000.0,
        "exitTime": 1_700_000_600.0,
        "durationSec": 600.0,
    }


LIVE_TRADES = [_trade("t1", 100.0, True), _trade("t2", -40.0, False)]


def _snapshot(meta: dict, *, live_capital_override: float | None = None) -> dict:
    return build_performance_snapshot(
        object(),  # store is never touched when live_trades/live_meta are passed explicitly
        cfg=RiskConfig(),
        min_sample=1,
        source="live",
        live_trades=LIVE_TRADES,
        live_meta=meta,
        live_capital_override=live_capital_override,
    )


def test_tier1_backsolved_equity_when_available():
    snap = _snapshot({"initialCapitalEstimate": 5000.0, "equityNow": 5060.0})
    ov = snap["overview"]
    assert ov["capitalBasis"] == "backsolved_equity"
    assert ov["initialCapital"] == 5000.0
    assert ov["roi"] == (60.0 / 5000.0)
    assert snap["config"]["capitalBasis"] == "backsolved_equity"


def test_tier2_deposit_total_when_equity_unavailable():
    snap = _snapshot({"initialCapitalEstimate": None, "depositTotal": 8000.0})
    ov = snap["overview"]
    assert ov["capitalBasis"] == "deposit_total"
    assert ov["initialCapital"] == 8000.0
    assert ov["roi"] == (60.0 / 8000.0)


def test_tier3_user_provided_when_equity_and_deposit_unavailable():
    snap = _snapshot({"initialCapitalEstimate": None, "depositTotal": None}, live_capital_override=2500.0)
    ov = snap["overview"]
    assert ov["capitalBasis"] == "user_provided"
    assert ov["initialCapital"] == 2500.0
    assert ov["roi"] == (60.0 / 2500.0)


def test_tier4_unavailable_when_nothing_resolves():
    snap = _snapshot({"initialCapitalEstimate": None, "depositTotal": None}, live_capital_override=None)
    ov = snap["overview"]
    assert ov["capitalBasis"] == "unavailable"
    assert ov["initialCapital"] is None
    assert ov["roi"] is None
    assert ov["calmar"] is None
    assert ov["finalEquity"] is None
    dd = ov["drawdown"]
    assert dd["currentDrawdown"] is None
    assert dd["maxDrawdown"] is None
    assert dd["avgDrawdown"] is None
    assert dd["recoveryFactor"] is None
    assert dd["deepest"] == []
    assert snap["config"]["initialCapital"] is None
    assert snap["config"]["capitalBasis"] == "unavailable"
    # Absolute (non-capital-relative) fields must still be real numbers.
    assert ov["netPnl"] == 60.0
    assert ov["winRate"] == 0.5


def test_tier_priority_equity_beats_deposit_and_override():
    """Tier 1 wins even when tier 2/3 values are also present — priority order, not "any"."""
    snap = _snapshot({"initialCapitalEstimate": 5000.0, "depositTotal": 9999.0}, live_capital_override=1234.0)
    assert snap["overview"]["capitalBasis"] == "backsolved_equity"
    assert snap["overview"]["initialCapital"] == 5000.0


def test_tier_priority_deposit_beats_override():
    snap = _snapshot({"initialCapitalEstimate": None, "depositTotal": 9999.0}, live_capital_override=1234.0)
    assert snap["overview"]["capitalBasis"] == "deposit_total"
    assert snap["overview"]["initialCapital"] == 9999.0


def test_zero_or_negative_estimates_do_not_count_as_resolved():
    """A non-positive initialCapitalEstimate/depositTotal/override must not be treated as a
    real basis (division by zero or a negative baseline is nonsensical)."""
    snap = _snapshot({"initialCapitalEstimate": 0.0, "depositTotal": -5.0}, live_capital_override=0.0)
    assert snap["overview"]["capitalBasis"] == "unavailable"


def test_scorecard_risk_categories_null_and_excluded_from_overall_when_unavailable():
    snap = _snapshot({"initialCapitalEstimate": None, "depositTotal": None}, live_capital_override=None)
    cats = snap["scorecard"]["categories"]
    assert cats["riskManagement"]["score"] is None
    assert cats["drawdownControl"]["score"] is None
    assert "capitalBasis" in cats["riskManagement"]["note"] or "capital basis" in cats["riskManagement"]["note"].lower()
    # overall must be the average of the 7 remaining categories only, not treat None as 0.
    remaining = [v["score"] for k, v in cats.items() if k not in ("riskManagement", "drawdownControl")]
    assert all(s is not None for s in remaining)
    expected_overall = round(sum(remaining) / len(remaining), 1)
    assert snap["scorecard"]["overall"] == expected_overall
    assert snap["scorecard"]["strongest"] not in ("riskManagement", "drawdownControl")


def test_scorecard_risk_categories_real_when_basis_available():
    snap = _snapshot({"initialCapitalEstimate": 5000.0})
    cats = snap["scorecard"]["categories"]
    assert cats["riskManagement"]["score"] is not None
    assert cats["drawdownControl"]["score"] is not None


def test_alerts_do_not_fire_a_fake_drawdown_alert_when_unavailable():
    snap = _snapshot({"initialCapitalEstimate": None, "depositTotal": None}, live_capital_override=None)
    kinds = {a.get("kind") for a in snap["alerts"]}
    assert "drawdown_elevated" not in kinds


def test_paper_path_unaffected_capital_basis_and_real_numbers():
    from app.storage.memory import STORE
    from app.trading.paper import empty_book

    original_paper = STORE.paper
    STORE.paper = empty_book(10_000.0)
    STORE.paper["closed"] = [
        {
            "id": "p1",
            "symbol": "ETH_USDT",
            "direction": "LONG",
            "entry": 100.0,
            "exit": 110.0,
            "qty": 1.0,
            "openedAt": 1_700_000_000.0,
            "closedAt": 1_700_000_600.0,
            "feesPaid": 0.0,
        }
    ]
    try:
        snap = build_performance_snapshot(STORE, cfg=RiskConfig(), min_sample=1, source="paper")
        ov = snap["overview"]
        assert ov["capitalBasis"] == "paper_default"
        assert ov["initialCapital"] == 10_000.0
        assert ov["roi"] is not None
        assert snap["config"]["capitalBasis"] == "paper_default"
        assert snap["config"]["initialCapital"] == 10_000.0
    finally:
        STORE.paper = original_paper
