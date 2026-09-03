"""Leverage-tier classification, full-ladder acceleration, and ingest fallback."""

from __future__ import annotations

import pytest

from app.analytics.engine import Klines
from app.config import Settings
from app.storage.memory import STORE
from app.trading.vol_expansion.engine import score_symbol
from app.trading.vol_expansion.leverage import (
    DEFAULT_MIN_RELEVANT_RANGE_PCT,
    DEFAULT_TIER_MIN_MAX_LEVERAGE,
    apply_contract_leverage,
    bucketed_tier,
    classify_leverage_tier,
    min_relevant_range_pct,
    min_relevant_range_pct_by_bucket,
)
from app.trading.vol_expansion.metrics import acceleration_ladder, momentum_flow_pct
from app.trading.vol_expansion.schema import SCORE_MAX
from app.trading.vol_expansion.score import leverage_relevance_multiplier, score_breakdown
from app.workers.ingest import IngestWorker


def test_leverage_tier_boundaries():
    assert classify_leverage_tier(75) == "CORE"
    assert classify_leverage_tier(125) == "CORE"
    assert classify_leverage_tier(74) == "MAJOR"
    assert classify_leverage_tier(40) == "MAJOR"
    assert classify_leverage_tier(39) == "STANDARD"
    assert classify_leverage_tier(20) == "STANDARD"
    assert classify_leverage_tier(19) == "HIGH_RISK"
    assert classify_leverage_tier(10) == "HIGH_RISK"
    assert classify_leverage_tier(9.9) == "SPECULATIVE"
    assert classify_leverage_tier(0) == "SPECULATIVE"
    assert classify_leverage_tier(None) == "UNKNOWN"
    assert classify_leverage_tier(float("nan")) == "UNKNOWN"
    assert min_relevant_range_pct("CORE") == 0.30
    assert min_relevant_range_pct("UNKNOWN") is None


def test_default_tables_unchanged_by_the_new_bucketed_proposal():
    """The new timeframe-aware table is additive-only — old single-number defaults, and the
    tier boundaries feeding the live soft-gate, must stay byte-for-byte what they were."""
    assert DEFAULT_TIER_MIN_MAX_LEVERAGE == {"CORE": 75.0, "MAJOR": 40.0, "STANDARD": 20.0, "HIGH_RISK": 10.0, "SPECULATIVE": 0.0}
    assert DEFAULT_MIN_RELEVANT_RANGE_PCT == {"CORE": 0.30, "MAJOR": 0.50, "STANDARD": 0.75, "HIGH_RISK": 1.00, "SPECULATIVE": 1.50}


def test_bucketed_tier_splits_core_at_200x():
    assert bucketed_tier(500, "CORE") == "ULTRA"
    assert bucketed_tier(200, "CORE") == "ULTRA"
    assert bucketed_tier(199, "CORE") == "CORE"
    assert bucketed_tier(125, "CORE") == "CORE"
    assert bucketed_tier(20, "STANDARD") == "STANDARD"  # only ever splits CORE
    assert bucketed_tier(None, "CORE") == "CORE"  # no maxLeverage → unchanged, never fabricated


def test_min_relevant_range_pct_by_bucket_matches_confirmed_anchors():
    ultra = min_relevant_range_pct_by_bucket("ULTRA")
    standard = min_relevant_range_pct_by_bucket("STANDARD")
    assert ultra["LONG"] == pytest.approx(1.0)  # confirmed product-owner anchor
    assert standard["LONG"] == pytest.approx(2.0)  # confirmed product-owner anchor
    assert set(ultra) == {"SHORT", "LONG"}
    assert min_relevant_range_pct_by_bucket("UNKNOWN") is None


def test_full_ladder_composite_all_rungs():
    vols = {"30D": 0.002, "7D": 0.002, "3D": 0.004, "24h": 0.008, "12h": 0.012, "6h": 0.016, "1h": 0.02}
    ladder = acceleration_ladder(vols)
    assert ladder["composite"] is not None
    assert ladder["composite"] > 1.0
    assert ladder["accelerating"] is True
    assert ladder["baselineRung"] == "30D"
    rungs = {r["rung"] for r in ladder["rungRatios"]}
    assert "1h" in rungs and "7D" in rungs
    assert "30D" not in rungs
    assert next(r["ratio"] for r in ladder["rungRatios"] if r["rung"] == "1h") == pytest.approx(10.0)


def test_full_ladder_skips_unavailable_and_renormalizes():
    vols = {"30D": None, "7D": 0.002, "3D": None, "24h": 0.004, "12h": None, "6h": 0.006, "1h": 0.01}
    ladder = acceleration_ladder(vols)
    assert ladder["baselineRung"] == "7D"
    rungs = [r["rung"] for r in ladder["rungRatios"]]
    assert rungs == ["24h", "6h", "1h"]
    assert ladder["composite"] is not None
    wsum = sum(r["weight"] for r in ladder["rungRatios"])
    expected = sum((vols[r["rung"]] / 0.002) * r["weight"] for r in ladder["rungRatios"]) / wsum
    assert ladder["composite"] == pytest.approx(expected)


def test_full_ladder_all_unavailable():
    ladder = acceleration_ladder({"1h": None, "6h": None, "30D": None})
    assert ladder["composite"] is None
    assert ladder["accelerating"] is False
    assert ladder["series"] == []
    assert momentum_flow_pct(None) is None
    assert momentum_flow_pct(2.0) == pytest.approx(100.0)
    assert momentum_flow_pct(0.5) == pytest.approx(-50.0)
    assert momentum_flow_pct(5.0) == pytest.approx(300.0)


def test_acceleration_score_stays_in_0_15():
    br = score_breakdown(
        vol_ratio=2.0,
        accelerating=True,
        accel_value=0.01,
        mtf_agreement=0.8,
        mtf_bias="LONG_BIAS",
        efficiency=0.4,
        volume_ratio=2.0,
        oi_change=0.03,
        liquidity_ok=True,
        acceleration_composite=10.0,
        leverage_tier="CORE",
        min_relevant_range_pct=0.30,
        current_range_pct=2.0,
    )
    pts = br["breakdown"]["volatilityAcceleration"]["points"]
    assert 0 <= pts <= 15
    assert 0 <= br["score"] <= 100


def test_just_below_threshold_is_not_hard_zero():
    br = score_breakdown(
        vol_ratio=2.0,
        accelerating=True,
        accel_value=0.01,
        mtf_agreement=0.8,
        mtf_bias="LONG_BIAS",
        efficiency=0.4,
        volume_ratio=2.0,
        oi_change=0.03,
        liquidity_ok=True,
        acceleration_composite=10.0,
        leverage_tier="HIGH_RISK",
        min_relevant_range_pct=1.00,
        current_range_pct=0.99,
    )
    pts = br["breakdown"]["volatilityAcceleration"]["points"]
    assert pts > 0
    assert pts < 15
    gate = leverage_relevance_multiplier(0.99, 1.00)
    assert 0.2 < gate < 1.0


def test_unknown_tier_does_not_suppress():
    kwargs = dict(
        vol_ratio=2.0,
        accelerating=False,
        accel_value=0.0,
        mtf_agreement=0.8,
        mtf_bias="LONG_BIAS",
        efficiency=0.4,
        volume_ratio=2.0,
        oi_change=0.03,
        liquidity_ok=True,
        acceleration_composite=10.0,
        current_range_pct=0.05,
        min_relevant_range_pct=1.50,
    )
    unknown = score_breakdown(leverage_tier="UNKNOWN", **kwargs)
    gated = score_breakdown(leverage_tier="SPECULATIVE", accelerating=True, **{k: v for k, v in kwargs.items() if k != "accelerating"})
    u = unknown["breakdown"]["volatilityAcceleration"]["points"]
    g = gated["breakdown"]["volatilityAcceleration"]["points"]
    assert unknown["breakdown"]["volatilityAcceleration"]["status"] == "AVAILABLE"
    assert u == pytest.approx(1.5)
    assert g < 5


def test_list_leverage_catalog_sorts_by_tier_then_symbol():
    STORE.contracts = {}
    apply_contract_leverage(
        STORE,
        [
            {"symbol": "ZZZ_USDT", "maxLeverage": 125},
            {"symbol": "AAA_USDT", "maxLeverage": 5},
            {"symbol": "MMM_USDT", "maxLeverage": 40},
        ],
    )
    from app.trading.vol_expansion.leverage import list_leverage_catalog

    rows = list_leverage_catalog(STORE)
    assert [r["symbol"] for r in rows] == ["ZZZ_USDT", "MMM_USDT", "AAA_USDT"]
    assert rows[0]["leverageTier"] == "CORE"
    spec = list_leverage_catalog(STORE, tier="SPECULATIVE")
    assert [r["symbol"] for r in spec] == ["AAA_USDT"]


def test_leverage_catalog_api():
    from fastapi.testclient import TestClient

    from app.main import app

    STORE.contracts = {}
    apply_contract_leverage(STORE, [{"symbol": "BTC_USDT", "maxLeverage": 125}])
    with TestClient(app) as client:
        r = client.get("/api/v1/trading/leverage")
        assert r.status_code == 200
        body = r.json()
        assert body["universe"] >= 1
        assert body["items"][0]["symbol"] == "BTC_USDT"
        assert body["items"][0]["leverageTier"] == "CORE"
        assert "CORE" in body["tierOrder"]
        only = client.get("/api/v1/trading/leverage?tier=CORE")
        assert only.status_code == 200
        assert all(x["leverageTier"] == "CORE" for x in only.json()["items"])



def test_score_still_renormalizes_to_0_100():
    assert sum(SCORE_MAX.values()) == 100
    br = score_breakdown(
        vol_ratio=1.2,
        accelerating=False,
        accel_value=0.0,
        mtf_agreement=None,
        mtf_bias=None,
        efficiency=0.3,
        volume_ratio=None,
        oi_change=None,
        liquidity_ok=True,
    )
    assert 0 <= br["score"] <= 100
    assert br["availableMass"] < 100


@pytest.mark.asyncio
async def test_leverage_ingest_failed_fetch_keeps_prior_and_scores():
    STORE.contracts = {}
    apply_contract_leverage(
        STORE,
        [{"symbol": "BTC_USDT", "minLeverage": 1, "maxLeverage": 125}],
        settings=Settings(memory_store=True),
        now=1.0,
    )
    assert STORE.contracts["BTC_USDT"]["leverageTier"] == "CORE"

    class _Boom:
        async def contract_detail(self, symbol=None):
            raise RuntimeError("upstream down")

    worker = IngestWorker(Settings(memory_store=True), _Boom())
    worker._last_leverage = 0.0
    await worker.enrich_contracts(now=50_000.0)
    assert STORE.contracts["BTC_USDT"]["leverageTier"] == "CORE"
    assert STORE.contracts["BTC_USDT"]["maxLeverage"] == 125

    STORE.contracts.clear()
    STORE.vol_expansion = {}
    worker._last_leverage = 0.0
    worker._last_leverage_attempt = 0.0
    o = [100.0] * 40
    c = [100.2] * 40
    STORE.klines["FAIL_USDT"] = {
        "Min15": Klines(
            interval="Min15",
            open=o,
            high=[101] * 40,
            low=[99] * 40,
            close=c,
            vol=[1] * 40,
            amount=[1] * 40,
            time=list(range(40)),
        ),
    }
    STORE.tickers["FAIL_USDT"] = {"symbol": "FAIL_USDT", "lastPrice": 100.2}
    await worker.enrich_contracts(now=1.0)
    row = score_symbol(STORE, "FAIL_USDT", timeframe="15m")
    assert row is not None
    assert row["leverageTier"] == "UNKNOWN"
    assert 0 <= float(row["signalScore"]) <= 100
