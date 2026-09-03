"""Full-universe coverage fix + sort direction for the Volatility Expansion scanner.

Regression coverage for the bug where `_vol_expansion_payload()` trimmed to the top
`redis_cache_max_vol_expansion_symbols` symbols BY signalScore before writing to Redis,
silently hiding a high-1h-mover-but-low-score symbol from the API process in the real
(separate worker/API process) topology — regardless of what column the user asked to
sort by. Fix: a lightweight full-universe "scan" tier alongside the existing detailed
top-N tier (see app/storage/persist.py::_vol_expansion_payload, app/trading/vol_expansion/
rank.py::_universe). No scoring formula, gate threshold, or ranking value is changed here —
only coverage and sort direction.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import get_settings
from app.storage.memory import STORE
from app.storage.persist import Persistence
from app.trading.vol_expansion.rank import rank_board


def _row(symbol: str, *, score: float, change1h: float, tf: str = "15m") -> dict:
    """Minimal but realistically-shaped score_symbol() output."""
    return {
        "symbol": symbol,
        "exchange": "Ourbit",
        "timeframe": tf,
        "timestamp": 1_735_900_000_000,
        "price": 1.23,
        "change24h": 0.01,
        "mtfChanges": {
            "5m": {"signedChange": 0.001, "avgAbsoluteChange": 0.001, "status": "AVAILABLE"},
            "15m": {"signedChange": 0.002, "avgAbsoluteChange": 0.002, "status": "AVAILABLE"},
            "1h": {"signedChange": change1h, "avgAbsoluteChange": abs(change1h), "status": "AVAILABLE"},
            "4h": {"signedChange": 0.01, "avgAbsoluteChange": 0.01, "status": "AVAILABLE"},
            "24h": {"signedChange": 0.02, "avgAbsoluteChange": 0.02, "status": "AVAILABLE"},
            "12h": {"signedChange": 0.015, "avgAbsoluteChange": 0.015, "status": "AVAILABLE"},
        },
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
        "scoreBreakdown": {"score": score},
    }


class _Store:
    """Bare object mirroring only what rank_board / persist need — avoids depending on
    MemoryStore's full surface for these focused unit tests."""

    def __init__(self):
        self.vol_expansion: dict = {}
        self.vol_expansion_scan: dict = {}
        self.vol_exp_timeline: dict = {}
        self.vol_exp_oi_prev: dict = {}
        self.vol_exp_oi_hist: dict = {}
        self.vol_exp_events: list = []


def test_rank_board_dir_desc_and_asc_reversed_signalScore():
    store = _Store()
    store.vol_expansion = {
        "A_USDT": {"15m": _row("A_USDT", score=10, change1h=0.01)},
        "B_USDT": {"15m": _row("B_USDT", score=50, change1h=-0.02)},
        "C_USDT": {"15m": _row("C_USDT", score=90, change1h=0.05)},
    }
    desc = [r["symbol"] for r in rank_board(store, sort="signalScore", dir="desc")]
    asc = [r["symbol"] for r in rank_board(store, sort="signalScore", dir="asc")]
    assert desc == ["C_USDT", "B_USDT", "A_USDT"]
    assert asc == list(reversed(desc))


def test_rank_board_dir_desc_and_asc_reversed_change1h():
    store = _Store()
    store.vol_expansion = {
        "A_USDT": {"15m": _row("A_USDT", score=10, change1h=0.01)},
        "B_USDT": {"15m": _row("B_USDT", score=50, change1h=-0.02)},
        "C_USDT": {"15m": _row("C_USDT", score=90, change1h=0.05)},
    }
    desc = [r["symbol"] for r in rank_board(store, sort="change1h", dir="desc")]
    asc = [r["symbol"] for r in rank_board(store, sort="change1h", dir="asc")]
    assert desc == ["C_USDT", "A_USDT", "B_USDT"]
    assert asc == list(reversed(desc))


def test_dir_defaults_to_desc_matching_pre_change_behavior():
    store = _Store()
    store.vol_expansion = {
        "A_USDT": {"15m": _row("A_USDT", score=10, change1h=0.01)},
        "B_USDT": {"15m": _row("B_USDT", score=90, change1h=0.05)},
    }
    default = [r["symbol"] for r in rank_board(store, sort="signalScore")]
    explicit_desc = [r["symbol"] for r in rank_board(store, sort="signalScore", dir="desc")]
    assert default == explicit_desc == ["B_USDT", "A_USDT"]


def test_vol_expansion_payload_coverage_regression():
    """The actual bug: a low-signalScore-but-high-1h-mover symbol must survive into the
    cached payload even though it would never make the old top-120-by-score cut."""
    store = _Store()
    max_ve = get_settings().redis_cache_max_vol_expansion_symbols
    assert max_ve == 120, "test assumes the documented default; update if config.py changes"

    # 150 high-score filler symbols — comfortably more than the old 120 cap.
    for i in range(150):
        sym = f"FILL{i}_USDT"
        store.vol_expansion[sym] = {"15m": _row(sym, score=200 + i, change1h=0.001)}

    # The regression case: unremarkable score, huge 1h move.
    store.vol_expansion["MOVER_USDT"] = {"15m": _row("MOVER_USDT", score=1.0, change1h=0.35)}

    persist = Persistence(get_settings())
    payload = persist._vol_expansion_payload(store)

    # Old behavior preserved: detailed tier is still trimmed to top-N by signalScore, and
    # the low-score mover is (correctly, as before) excluded from it.
    assert len(payload["volExpansion"]) == max_ve
    assert "MOVER_USDT" not in payload["volExpansion"]

    # The fix: the lightweight full-universe scan tier does carry it, with the sortable
    # fields intact (this is what rank_board() now scans/sorts over).
    assert "MOVER_USDT" in payload["volExpansionScan"]
    scan_row = payload["volExpansionScan"]["MOVER_USDT"]["15m"]
    assert scan_row["change1h"] == 0.35
    assert scan_row["signalScore"] == 1.0
    # Full universe present, not just the detailed subset.
    assert len(payload["volExpansionScan"]) == 151


def test_apply_vol_expansion_round_trip_full_universe_sortable():
    """End-to-end: persist a full universe, hydrate a fresh store from that payload exactly
    like the API process does, and confirm the low-score mover is now sortable/visible via
    rank_board(sort="change1h") — the actual user-facing fix."""
    worker_store = _Store()
    for i in range(150):
        sym = f"FILL{i}_USDT"
        worker_store.vol_expansion[sym] = {"15m": _row(sym, score=200 + i, change1h=0.001)}
    worker_store.vol_expansion["MOVER_USDT"] = {"15m": _row("MOVER_USDT", score=1.0, change1h=0.35)}

    persist = Persistence(get_settings())
    payload = persist._vol_expansion_payload(worker_store)

    api_store = _Store()
    persist._apply_vol_expansion(api_store, payload)

    assert "MOVER_USDT" not in api_store.vol_expansion  # detailed tier: unchanged, still trimmed
    assert "MOVER_USDT" in api_store.vol_expansion_scan  # scan tier: covered

    ranked = rank_board(api_store, sort="change1h", dir="desc", limit=5)
    assert ranked[0]["symbol"] == "MOVER_USDT"


def test_apply_vol_expansion_missing_scan_key_is_graceful_not_an_error():
    """Backward compatibility: a stale cached blob from before this change (or a rolling
    deploy where an old worker wrote last) has no volExpansionScan key at all. Hydrating it
    must not crash and must leave the scan tier simply absent/empty, not raise."""
    store = _Store()
    old_shape_payload = {
        "volExpansion": {"X_USDT": {"15m": _row("X_USDT", score=42, change1h=0.01)}},
        "volExpEvents": [],
        "volExpTimeline": {},
        "volExpOiPrev": {},
        "volExpOiHist": {},
        # no "volExpansionScan" key at all — pre-this-change shape
    }
    persist = Persistence(get_settings())
    persist._apply_vol_expansion(store, old_shape_payload)  # must not raise
    assert store.vol_expansion["X_USDT"]["15m"]["signalScore"] == 42
    assert store.vol_expansion_scan == {}


def test_apply_vol_expansion_malformed_scan_entry_skipped_not_erroring():
    store = _Store()
    payload = {
        "volExpansion": {},
        "volExpansionScan": {
            "GOOD_USDT": {"15m": _row("GOOD_USDT", score=5, change1h=0.02)},
            "BAD_USDT": "not-a-dict",  # malformed — must be skipped, not raise
        },
    }
    persist = Persistence(get_settings())
    persist._apply_vol_expansion(store, payload)  # must not raise
    assert "GOOD_USDT" in store.vol_expansion_scan
    assert "BAD_USDT" not in store.vol_expansion_scan


def test_symbol_detail_page_graceful_404_for_scan_only_symbol():
    """A symbol covered only by the new full-universe scan tier (not the detailed top-N, and
    with no local klines — the real API-process topology) must not crash the detail page,
    heatmap, or signals endpoints. Today this is a clean 404 for the detail page (unchanged
    by this task — those endpoints still read only the detailed tier); this test guards that
    adding vol_expansion_scan doesn't turn that clean 404 into a 500."""
    STORE.vol_expansion = {}
    STORE.vol_expansion_scan = {"SCANONLY_USDT": {"15m": _row("SCANONLY_USDT", score=3, change1h=0.4)}}
    STORE.klines.pop("SCANONLY_USDT", None)

    from app.main import app

    with TestClient(app) as client:
        r = client.get("/api/v1/trading/vol-expansion/SCANONLY_USDT?timeframe=15m")
        assert r.status_code == 404  # graceful — not a 500

        h = client.get("/api/v1/trading/vol-expansion/heatmap")
        assert h.status_code == 200

        sig = client.get("/api/v1/trading/vol-expansion/signals?limit=20&min_score=50")
        assert sig.status_code == 200


def test_scanner_endpoint_reports_total_universe_and_respects_dir():
    """Integration: the /vol-expansion endpoint exposes `total` (full-universe count, not
    just the truncated `items`) and honors `dir=asc`."""
    STORE.vol_expansion = {}
    for i in range(150):
        sym = f"UFILL{i}_USDT"
        STORE.vol_expansion[sym] = {"15m": _row(sym, score=200 + i, change1h=0.001)}
    # Low score, huge move, present ONLY in the scan tier — never made the detailed cut.
    STORE.vol_expansion_scan = {"UMOVER_USDT": {"15m": _row("UMOVER_USDT", score=1.0, change1h=-0.5)}}

    from app.main import app

    with TestClient(app) as client:
        r = client.get("/api/v1/trading/vol-expansion?timeframe=15m&sort=change1h&dir=asc&limit=5")
        assert r.status_code == 200
        body = r.json()
        assert body["total"] >= 151
        assert body["items"][0]["symbol"] == "UMOVER_USDT"
        assert body["dir"] == "asc"
