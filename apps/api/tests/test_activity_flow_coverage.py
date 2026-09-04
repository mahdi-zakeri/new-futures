"""Full-universe coverage fix + sort direction for Activity and Flow, mirroring the same fix
already applied to Vol-Expansion (see test_vol_expansion_coverage.py). Regression coverage for
the bug where persist.py::cache_trading() cached `dict(list(store.activity.items())[:80])` —
an arbitrary dict-insertion-order slice, not by any score — silently hiding high-scoring
symbols from the API process regardless of what column the user sorts by. Fix: a lightweight
full-universe scan tier (activityScan/flowScan) alongside the existing detailed top-N tier.
No scoring formula or threshold is changed here — only coverage and sort direction."""

from __future__ import annotations

from app.config import get_settings
from app.storage.persist import Persistence
from app.trading.activity.rank import rank_board as activity_rank_board
from app.trading.flow.rank import rank_board as flow_rank_board


def _activity_row(symbol: str, *, score: float, tf: str = "15m") -> dict:
    return {
        "symbol": symbol,
        "timeframe": tf,
        "activityScore": score,
        "state": "NORMAL",
        "direction": "BULLISH",
        "category": "MEDIUM",
        "movementPct": 1.2,
        "relativeVolume": 1.5,
        "volatilityRatio": 1.1,
        "oiChange": 0.01,
        "activityAcceleration": False,
        "activityBreakout": False,
        "pattern": None,
        "coverage": "FULL",
        "highActivityHighRisk": False,
        "liquidityOk": True,
        "relativePercentile": 50.0,
        "components": {},
    }


def _flow_row(symbol: str, *, score: float, tf: str = "15m") -> dict:
    return {
        "symbol": symbol,
        "timeframe": tf,
        "capitalFlowScore": score,
        "confidence": 60.0,
        "flowState": "NEUTRAL",
        "flowBias": "NEUTRAL",
        "relativeVolume": 1.5,
        "oiChange": 0.01,
        "leveragePressure": "LOW",
        "leverageScore": 10.0,
        "dataQuality": "MEDIUM",
        "chaseRisk": False,
        "priceOiHypothesis": "INCONCLUSIVE",
        "coverage": "FULL",
    }


class _Store:
    """Bare object mirroring only what rank_board / persist need — same minimal-mirror
    approach as test_vol_expansion_coverage.py::_Store."""

    def __init__(self):
        self.activity: dict = {}
        self.activity_scan: dict = {}
        self.flow: dict = {}
        self.flow_scan: dict = {}
        self.flow_events: list = []


def test_activity_payload_coverage_regression():
    """The actual bug: a low-activityScore symbol must survive into the cached payload even
    though it would never make the old top-80-by-insertion-order cut."""
    store = _Store()
    max_activity = get_settings().redis_cache_max_activity_symbols
    for i in range(max_activity + 30):
        sym = f"FILL{i}_USDT"
        store.activity[sym] = {"15m": _activity_row(sym, score=200 + i)}
    store.activity["LOWSCORE_USDT"] = {"15m": _activity_row("LOWSCORE_USDT", score=1.0)}

    persist = Persistence(get_settings())
    payload = persist._activity_payload(store)

    assert len(payload["activity"]) == max_activity
    assert "LOWSCORE_USDT" not in payload["activity"]
    assert "LOWSCORE_USDT" in payload["activityScan"]
    assert payload["activityScan"]["LOWSCORE_USDT"]["15m"]["activityScore"] == 1.0
    assert len(payload["activityScan"]) == max_activity + 31


def test_flow_payload_coverage_regression():
    store = _Store()
    max_activity = get_settings().redis_cache_max_activity_symbols
    for i in range(max_activity + 30):
        sym = f"FILL{i}_USDT"
        store.flow[sym] = {"15m": _flow_row(sym, score=200 + i)}
    store.flow["LOWSCORE_USDT"] = {"15m": _flow_row("LOWSCORE_USDT", score=1.0)}

    persist = Persistence(get_settings())
    payload = persist._flow_payload(store)

    assert len(payload["flow"]) == max_activity
    assert "LOWSCORE_USDT" not in payload["flow"]
    assert "LOWSCORE_USDT" in payload["flowScan"]
    assert payload["flowScan"]["LOWSCORE_USDT"]["15m"]["capitalFlowScore"] == 1.0


def test_apply_activity_flow_scan_round_trip_sortable():
    """End-to-end: persist a full universe, hydrate a fresh store exactly like the API
    process does, and confirm the low-score symbol is now sortable/visible via rank_board()."""
    worker_store = _Store()
    max_activity = get_settings().redis_cache_max_activity_symbols
    for i in range(max_activity + 30):
        sym = f"FILL{i}_USDT"
        worker_store.activity[sym] = {"15m": _activity_row(sym, score=200 + i)}
        worker_store.flow[sym] = {"15m": _flow_row(sym, score=200 + i)}
    worker_store.activity["MOVER_USDT"] = {"15m": _activity_row("MOVER_USDT", score=1.0)}
    worker_store.flow["MOVER_USDT"] = {"15m": _flow_row("MOVER_USDT", score=1.0)}

    persist = Persistence(get_settings())
    payload = {**persist._activity_payload(worker_store), **persist._flow_payload(worker_store)}

    api_store = _Store()
    persist._apply_activity_flow_scan(api_store, payload)
    # Detailed tier round-trips the same way the existing `activity`/`flow` keys already do
    # in hydrate_store() (plain dict assignment) — set it up here to exercise rank_board.
    api_store.activity = payload["activity"]
    api_store.flow = payload["flow"]

    assert "MOVER_USDT" not in api_store.activity
    assert "MOVER_USDT" in api_store.activity_scan

    ranked = activity_rank_board(api_store, sort="activityScore", dir="asc", limit=5)
    assert ranked[0]["symbol"] == "MOVER_USDT"

    ranked_flow = flow_rank_board(api_store, board="flow", dir="asc", limit=5)
    assert ranked_flow[0]["symbol"] == "MOVER_USDT"


def test_apply_activity_flow_scan_missing_key_is_graceful():
    """Backward compatibility: a stale cached blob from before this change has no
    activityScan/flowScan keys. Hydrating it must not crash."""
    store = _Store()
    old_shape_payload = {"activity": {"X_USDT": {"15m": _activity_row("X_USDT", score=42)}}}
    persist = Persistence(get_settings())
    persist._apply_activity_flow_scan(store, old_shape_payload)  # must not raise
    assert store.activity_scan == {}


def test_activity_rank_board_dir_asc_and_desc():
    store = _Store()
    store.activity = {
        "A_USDT": {"15m": _activity_row("A_USDT", score=10)},
        "B_USDT": {"15m": _activity_row("B_USDT", score=90)},
    }
    desc = [r["symbol"] for r in activity_rank_board(store, sort="activityScore", dir="desc")]
    asc = [r["symbol"] for r in activity_rank_board(store, sort="activityScore", dir="asc")]
    assert desc == ["B_USDT", "A_USDT"]
    assert asc == list(reversed(desc))


def test_flow_rank_board_dir_asc_and_desc():
    store = _Store()
    store.flow = {
        "A_USDT": {"15m": _flow_row("A_USDT", score=10)},
        "B_USDT": {"15m": _flow_row("B_USDT", score=90)},
    }
    desc = [r["symbol"] for r in flow_rank_board(store, board="flow", dir="desc")]
    asc = [r["symbol"] for r in flow_rank_board(store, board="flow", dir="asc")]
    assert desc == ["B_USDT", "A_USDT"]
    assert asc == list(reversed(desc))
