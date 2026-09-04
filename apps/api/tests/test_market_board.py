"""Unified /market board: composes Activity + Vol-Expansion + Flow's already-computed rows by
symbol, without duplicating any scoring formula (see app/trading/market.py). Covers: correct
union `total`, sorting by a column from each of the three lenses (asc + desc), field
de-duplication (relativeVolume/volatilityRatio/oiChange shown once, not once per lens), and
graceful handling of a symbol present in only one or two of the three lenses."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.storage.memory import STORE
from app.trading.market import build_rows, filter_rows, sort_rows


def _ve_row(symbol: str, *, score: float) -> dict:
    return {
        "symbol": symbol,
        "timeframe": "15m",
        "timestamp": 1_735_900_000_000,
        "price": 1.23,
        "change24h": 0.01,
        "mtfChanges": {},
        "volatilityRatio": 1.5,
        "volatilityAcceleration": 0.1,
        "directionalEfficiency": 0.5,
        "volumeRatio": 1.2,
        "oiChange": 0.01,
        "signalScore": score,
        "signalState": "NORMAL",
        "direction": "NEUTRAL",
        "coverage": "FULL",
        "dataFreshness": "LIVE",
    }


def _activity_row(symbol: str, *, score: float) -> dict:
    return {
        "symbol": symbol,
        "timeframe": "15m",
        "activityScore": score,
        "state": "NORMAL",
        "direction": "BULLISH",
        "category": "MEDIUM",
        "relativeVolume": 9.9,  # deliberately different from vol-expansion's volumeRatio,
        "volatilityRatio": 9.9,  # to prove these duplicate fields are dropped, not merged in.
        "oiChange": 9.9,
        "activityAcceleration": True,
        "activityBreakout": False,
        "pattern": "SPIKE",
        "coverage": "FULL",
        "components": {},
    }


def _flow_row(symbol: str, *, score: float) -> dict:
    return {
        "symbol": symbol,
        "timeframe": "15m",
        "capitalFlowScore": score,
        "confidence": 60.0,
        "flowState": "NEUTRAL",
        "flowBias": "NEUTRAL",
        "relativeVolume": 8.8,
        "oiChange": 8.8,
        "leveragePressure": "LOW",
        "dataQuality": "MEDIUM",
        "chaseRisk": False,
        "priceOiHypothesis": "INCONCLUSIVE",
    }


def _reset_store():
    STORE.vol_expansion = {}
    STORE.vol_expansion_scan = {}
    STORE.activity = {}
    STORE.activity_scan = {}
    STORE.flow = {}
    STORE.flow_scan = {}


def test_build_rows_merges_by_symbol_and_drops_duplicate_fields():
    _reset_store()
    STORE.vol_expansion = {"AAA_USDT": {"15m": _ve_row("AAA_USDT", score=50)}}
    STORE.activity = {"AAA_USDT": {"15m": _activity_row("AAA_USDT", score=70)}}
    STORE.flow = {"AAA_USDT": {"15m": _flow_row("AAA_USDT", score=30)}}

    rows = build_rows(STORE, timeframe="15m")
    assert len(rows) == 1
    row = rows[0]
    assert row["signalScore"] == 50
    assert row["activityScore"] == 70
    assert row["capitalFlowScore"] == 30
    # Canonical shared fields come from vol-expansion only — activity's/flow's duplicate
    # relativeVolume/volatilityRatio/oiChange (9.9/8.8 sentinels) must not leak through.
    assert row["volumeRatio"] == 1.2
    assert row["volatilityRatio"] == 1.5
    assert row["oiChange"] == 0.01
    assert "relativeVolume" not in row


def test_build_rows_handles_symbol_present_in_only_one_lens():
    _reset_store()
    STORE.vol_expansion = {"ONLYVE_USDT": {"15m": _ve_row("ONLYVE_USDT", score=50)}}
    STORE.activity = {"ONLYACT_USDT": {"15m": _activity_row("ONLYACT_USDT", score=70)}}
    STORE.flow = {"ONLYFLOW_USDT": {"15m": _flow_row("ONLYFLOW_USDT", score=30)}}

    rows = build_rows(STORE, timeframe="15m")
    by_symbol = {r["symbol"]: r for r in rows}
    assert set(by_symbol) == {"ONLYVE_USDT", "ONLYACT_USDT", "ONLYFLOW_USDT"}
    assert by_symbol["ONLYVE_USDT"]["hasVolExpansion"] is True
    assert by_symbol["ONLYVE_USDT"]["hasActivity"] is False
    assert by_symbol["ONLYACT_USDT"]["activityScore"] == 70
    assert by_symbol["ONLYACT_USDT"].get("signalScore") is None
    assert by_symbol["ONLYFLOW_USDT"]["capitalFlowScore"] == 30


def test_sort_rows_by_each_lens_asc_and_desc():
    rows = [
        {"symbol": "A", "signalScore": 10, "activityScore": 90, "capitalFlowScore": 50},
        {"symbol": "B", "signalScore": 90, "activityScore": 10, "capitalFlowScore": 10},
        {"symbol": "C", "signalScore": 50, "activityScore": 50, "capitalFlowScore": 90},
    ]

    def order(sort, dir):
        return [r["symbol"] for r in sort_rows([dict(r) for r in rows], sort=sort, dir=dir)]

    assert order("signalScore", "desc") == ["B", "C", "A"]
    assert order("signalScore", "asc") == ["A", "C", "B"]
    assert order("activityScore", "desc") == ["A", "C", "B"]
    assert order("activityScore", "asc") == ["B", "C", "A"]
    assert order("capitalFlowScore", "desc") == ["C", "A", "B"]
    assert order("capitalFlowScore", "asc") == ["B", "A", "C"]


def test_filter_rows_min_score_and_q():
    rows = [
        {"symbol": "AAA_USDT", "signalScore": 80, "direction": "LONG_BIAS", "signalState": "NORMAL"},
        {"symbol": "BBB_USDT", "signalScore": 10, "direction": "NOISE", "signalState": "NORMAL"},
    ]
    assert [r["symbol"] for r in filter_rows(rows, min_score=50)] == ["AAA_USDT"]
    assert [r["symbol"] for r in filter_rows(rows, q="bbb")] == ["BBB_USDT"]
    assert [r["symbol"] for r in filter_rows(rows, direction="LONG_BIAS")] == ["AAA_USDT"]


def test_filter_rows_vol_expansion_thresholds_exclude_missing_lens():
    """min_vol_ratio / min_volume_ratio / min_oi_change match rank_board: missing → 0, oiChange uses abs()."""
    rows = [
        {
            "symbol": "VE_USDT",
            "hasVolExpansion": True,
            "volatilityRatio": 2.0,
            "volumeRatio": 1.8,
            "oiChange": -0.12,
            "signalScore": 40,
        },
        {
            "symbol": "VE_LOW_USDT",
            "hasVolExpansion": True,
            "volatilityRatio": 1.1,
            "volumeRatio": 0.9,
            "oiChange": 0.01,
            "signalScore": 40,
        },
        {
            "symbol": "ACTONLY_USDT",
            "hasVolExpansion": False,
            "hasActivity": True,
            "activityScore": 90,
            "signalScore": None,
        },
        {
            "symbol": "FLOWONLY_USDT",
            "hasVolExpansion": False,
            "hasFlow": True,
            "capitalFlowScore": 80,
        },
    ]
    assert [r["symbol"] for r in filter_rows(rows, min_vol_ratio=1.5)] == ["VE_USDT"]
    assert [r["symbol"] for r in filter_rows(rows, min_volume_ratio=1.5)] == ["VE_USDT"]
    assert [r["symbol"] for r in filter_rows(rows, min_oi_change=0.10)] == ["VE_USDT"]
    # Omitting the new filters must not drop activity/flow-only rows (today's behavior).
    untouched = [r["symbol"] for r in filter_rows(rows)]
    assert untouched == ["VE_USDT", "VE_LOW_USDT", "ACTONLY_USDT", "FLOWONLY_USDT"]
    assert [r["symbol"] for r in filter_rows(rows, min_score=30)] == ["VE_USDT", "VE_LOW_USDT"]


def test_market_endpoint_reports_union_total_and_respects_dir():
    _reset_store()
    # All rows carry a real signalScore here (single-lens for this check, like
    # test_vol_expansion_coverage.py's own integration test) so ascending sort is unambiguous —
    # a row from a lens that never contributes signalScore (e.g. activity-only) would fall back
    # to 0 and sort before any real low score, which is a separate, correctly-handled case
    # already covered by test_build_rows_handles_symbol_present_in_only_one_lens above.
    for i in range(50):
        sym = f"VE{i}_USDT"
        STORE.vol_expansion[sym] = {"15m": _ve_row(sym, score=100 + i)}
    # One symbol only in the scan tier (never made the detailed cut) — must still surface, and
    # is the true minimum score in this set.
    STORE.vol_expansion_scan = {"SCANONLY_USDT": {"15m": _ve_row("SCANONLY_USDT", score=1.0)}}
    # One activity-only symbol — contributes to `total` but not to this signalScore sort check.
    STORE.activity = {"ACTONLY_USDT": {"15m": _activity_row("ACTONLY_USDT", score=42)}}

    from app.main import app

    with TestClient(app) as client:
        r = client.get("/api/v1/trading/market?timeframe=15m&sort=signalScore&dir=asc&limit=5")
        assert r.status_code == 200
        body = r.json()
        # 50 VE + 1 scan-only + 1 activity-only = 52
        assert body["total"] == 52
        assert body["dir"] == "asc"
        returned = [it["symbol"] for it in body["items"]]
        # SCANONLY_USDT (score 1.0) is the lowest *real* signalScore; ACTONLY_USDT falls back
        # to 0 (no signalScore of its own) and is expected to sort ahead of it — both must be
        # visible in the top of the ascending order, proving neither the scan tier nor the
        # activity-only symbol was silently dropped.
        assert "SCANONLY_USDT" in returned
        assert "ACTONLY_USDT" in returned
    # This test is the only one here that populates the real STORE singleton (the others use
    # build_rows/filter_rows/sort_rows directly on an isolated dict) — reset it so a later
    # test file collected after this one (alphabetical pytest order) doesn't inherit
    # vol_expansion_scan/activity leftovers, mirroring the same STORE-mutation pattern already
    # used by test_vol_expansion_coverage.py's own endpoint test.
    _reset_store()
