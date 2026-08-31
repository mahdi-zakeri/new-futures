"""Symbol drill-down funnel: orchestration only — reuses activity/strategies/pipeline/replay."""

from __future__ import annotations

import copy
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.analytics.engine import Klines
from app.main import app
from app.storage.memory import STORE
from app.trading.funnel.engine import (
    _candidate_strategies,
    _near_miss,
    run_funnel,
    stage1_eligibility,
    stage2_activity,
    stage3_coherence,
    stage4_routing,
    stage5_gates,
)
from app.trading.strategies import STRATEGIES


def _trend_kl(interval: str, n: int, *, start: float = 100.0, drift: float = 0.004, vol: float = 1000.0, vol_last: float | None = None) -> Klines:
    close = []
    px = start
    for i in range(n):
        px *= 1.0 + drift
        close.append(px)
    high = [c * 1.003 for c in close]
    low = [c * 0.997 for c in close]
    opn = [close[0]] + close[:-1]
    vols = [vol] * n
    if vol_last is not None:
        vols[-1] = vol_last
    step_ms = {"Min15": 900_000, "Min60": 3_600_000, "Hour4": 14_400_000}.get(interval, 900_000)
    base = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    ts = [base + i * step_ms for i in range(n)]
    return Klines(interval, ts, opn, high, low, close, vols, vols)


def _seed_trending_symbol(sym: str, *, n15: int = 100, n60: int = 100, vol_ratio: float | None = None) -> None:
    vol_last = 1000.0 * vol_ratio if vol_ratio is not None else None
    STORE.klines[sym] = {
        "Min15": _trend_kl("Min15", n15, vol_last=vol_last),
        "Min60": _trend_kl("Min60", n60),
    }


@pytest.fixture(autouse=True)
def _clean_store():
    STORE.klines.clear()
    STORE.activity.clear()
    STORE.vol_expansion.clear()
    yield
    STORE.klines.clear()
    STORE.activity.clear()
    STORE.vol_expansion.clear()


# ---- Stage 1 ----------------------------------------------------------------


def test_stage1_is_activity_keys():
    """STORE.activity, not STORE.klines: found live that the API process's own STORE.klines
    is always empty (only summary/derived fields cross the Persistence cache), while
    STORE.activity is synced via the existing hydrate_store()/intel:trading path."""
    STORE.activity["AAA_USDT"] = {"15m": {"weight": 1.0}}
    STORE.activity["BBB_USDT"] = {"15m": {"weight": 1.0}}
    assert stage1_eligibility(STORE) == ["AAA_USDT", "BBB_USDT"]


# ---- Stage 2 ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_stage2_ranks_by_weight_and_respects_top_k():
    for sym, w in [("HIGH_USDT", 3.0), ("MID_USDT", 2.0), ("LOW_USDT", 0.5)]:
        STORE.klines[sym] = {"Min15": _trend_kl("Min15", 50)}
        STORE.activity.setdefault(sym, {})["15m"] = {"weight": w, "activityScore": 80.0}
    out = await stage2_activity(STORE, None, list(STORE.klines.keys()), timeframe="15m", top_k=2, min_activity_score=None, min_weight=None, eliminated_sample=10)
    assert [r["symbol"] for r in out["survivors"]] == ["HIGH_USDT", "MID_USDT"]
    assert any(r["symbol"] == "LOW_USDT" and "top_k" in r["reason"] for r in out["eliminatedSample"])


@pytest.mark.asyncio
async def test_stage2_never_includes_a_symbol_excluded_at_stage1():
    """Monotonic narrowing: Stage 2 must respect the eligible set it's given as a hard
    boundary, even when STORE.activity happens to also carry a weight for something outside
    it (e.g. a symbol mid-way through dropping out of the worker's admitted set)."""
    STORE.activity["REAL_USDT"] = {"15m": {"weight": 5.0, "activityScore": 90.0}}
    STORE.activity["GHOST_USDT"] = {"15m": {"weight": 99.0, "activityScore": 99.0}}
    eligible = ["REAL_USDT"]  # GHOST_USDT deliberately excluded, as if Stage 1 had dropped it
    out = await stage2_activity(STORE, None, eligible, timeframe="15m", top_k=50, min_activity_score=None, min_weight=None, eliminated_sample=10)
    assert [r["symbol"] for r in out["survivors"]] == ["REAL_USDT"]


@pytest.mark.asyncio
async def test_stage2_min_weight_and_min_activity_score_filters():
    STORE.klines["A_USDT"] = {"Min15": _trend_kl("Min15", 10)}
    STORE.activity.setdefault("A_USDT", {})["15m"] = {"weight": 0.2, "activityScore": 10.0}
    out = await stage2_activity(STORE, None, ["A_USDT"], timeframe="15m", top_k=50, min_activity_score=None, min_weight=1.0, eliminated_sample=10)
    assert out["survivors"] == []
    assert "min_weight" in out["eliminatedSample"][0]["reason"]


# ---- Stage 3 ------------------------------------------------------------------


def test_stage3_keeps_only_coherent_patterns():
    STORE.activity.setdefault("SUS_USDT", {})["15m"] = {"pattern": "SUSTAINED"}
    STORE.activity.setdefault("NOISE_USDT", {})["15m"] = {"pattern": "SHORT_EXPLOSION"}
    STORE.activity.setdefault("NONE_USDT", {})["15m"] = {"pattern": None}
    survivors = [{"symbol": "SUS_USDT"}, {"symbol": "NOISE_USDT"}, {"symbol": "NONE_USDT"}]
    out = stage3_coherence(STORE, survivors, patterns=("SUSTAINED", "FULL_EXPANSION", "HTF_EXPANSION"), eliminated_sample=10)
    assert [r["symbol"] for r in out["survivors"]] == ["SUS_USDT"]
    assert {r["symbol"] for r in out["eliminatedSample"]} == {"NOISE_USDT", "NONE_USDT"}


# ---- Stage 4 ------------------------------------------------------------------


def test_candidate_strategies_routing_matches_real_catalog():
    up = set(_candidate_strategies("TREND_UP"))
    down = set(_candidate_strategies("TREND_DOWN"))
    rng = set(_candidate_strategies("RANGE"))
    assert "momentum_breakout_long" in up and "momentum_breakout_long" not in down
    assert "momentum_breakdown_short" in down and "momentum_breakdown_short" not in up
    assert "mtf_trend_continuation" in up and "mtf_trend_continuation" in down
    assert "mean_reversion" in rng and "mean_reversion" not in up and "mean_reversion" not in down
    assert _candidate_strategies(None) == []
    assert _candidate_strategies("UNKNOWN") == []


def test_stage4_eliminates_when_no_strategy_routes():
    STORE.activity.setdefault("FLAT_USDT", {})["15m"] = {"regimeType": None}
    out = stage4_routing(STORE, [{"symbol": "FLAT_USDT"}], entry_timeframe="15m", eliminated_sample=10)
    assert out["survivors"] == []
    assert out["eliminatedSample"][0]["symbol"] == "FLAT_USDT"


# ---- Near-miss (pure unit, exact values per the motivating HNT_USDT case) -----


def test_near_miss_reports_exact_missed_by_for_volume_gate():
    snap = {"values": {"relative_volume": 1.49}, "liquidityScore": 80.0}
    cfg = {"min_relative_volume": 1.50, "min_liquidity_score": 40.0}
    out = _near_miss(snap, cfg)
    vol = next(g for g in out if g["gate"] == "relative_volume")
    assert vol["pass"] is False
    assert vol["missedBy"] == pytest.approx(0.01, abs=1e-9)
    liq = next(g for g in out if g["gate"] == "liquidity")
    assert liq["pass"] is True
    assert liq["missedBy"] == 0.0


def test_near_miss_rsi_band_both_key_naming_conventions():
    # momentum-style keys
    out = _near_miss({"values": {"RSI": 82.0}}, {"rsi_min": 55, "rsi_max": 75})
    band = next(g for g in out if g["gate"] == "rsi_band")
    assert band["pass"] is False and band["comparator"] == "<=" and band["missedBy"] == pytest.approx(7.0)
    # mean-reversion-style keys
    out2 = _near_miss({"values": {"RSI": 40.0}}, {"rsi_os": 30, "rsi_ob": 70})
    band2 = next(g for g in out2 if g["gate"] == "rsi_band")
    assert band2["pass"] is True


def test_near_miss_never_fabricates_when_config_or_value_missing():
    assert _near_miss({"values": {}}, {"min_relative_volume": 1.5}) == []
    assert _near_miss({"values": {"relative_volume": 2.0}}, {}) == []


# ---- Stage 5: real evaluate_all wiring, no-look-ahead, anti-drift -------------


@pytest.mark.asyncio
async def test_stage5_evaluates_via_real_strategy_catalog():
    _seed_trending_symbol("TREND_USDT", vol_ratio=3.0)  # strong uptrend + volume spike
    now_ms = STORE.klines["TREND_USDT"]["Min15"].time[-1] + 900_000
    out = await stage5_gates(STORE, None, [("TREND_USDT", "momentum_breakout_long")], now_ms=now_ms, eliminated_sample=10)
    all_items = out["survivors"] + out["eliminatedSample"]
    assert len(all_items) == 1
    item = all_items[0]
    assert item["symbol"] == "TREND_USDT" and item["strategyId"] == "momentum_breakout_long"
    assert "reasons" in item and "passed" in item["reasons"]


@pytest.mark.asyncio
async def test_stage5_no_look_ahead():
    _seed_trending_symbol("NLA_USDT", vol_ratio=1.0)
    kl = STORE.klines["NLA_USDT"]["Min15"]
    now_ms = kl.time[-2] + 900_000  # pretend "now" is one bar before the series end

    async def _eval():
        out = await stage5_gates(STORE, None, [("NLA_USDT", "momentum_breakout_long")], now_ms=now_ms, eliminated_sample=10)
        return (out["survivors"] + out["eliminatedSample"])[0]

    before = await _eval()
    # Append an extreme "future" bar after `now_ms` — must not change the evaluation at `now_ms`.
    kl.time.append(kl.time[-1] + 900_000)
    kl.open.append(kl.close[-1])
    kl.high.append(kl.close[-1] * 5)
    kl.low.append(kl.close[-1] * 0.01)
    kl.close.append(kl.close[-1] * 5)
    kl.vol.append(999999.0)
    kl.amount.append(999999.0)
    after = await _eval()
    assert before["reasons"] == after["reasons"]
    assert before["pass"] == after["pass"]


@pytest.mark.asyncio
async def test_stage5_anti_drift_reflects_live_strategy_config():
    """Mutate an existing strategy's threshold and confirm Stage 5's output changes — proving
    it truly calls the shared, live gate logic rather than a stale/duplicated copy."""
    _seed_trending_symbol("DRIFT_USDT", vol_ratio=1.0)  # ~1.0x relative volume, below default 1.5x
    now_ms = STORE.klines["DRIFT_USDT"]["Min15"].time[-1] + 900_000
    original_cfg = copy.deepcopy(STRATEGIES["momentum_breakout_long"]["config"])
    try:
        before = await stage5_gates(STORE, None, [("DRIFT_USDT", "momentum_breakout_long")], now_ms=now_ms, eliminated_sample=10)
        before_item = (before["survivors"] + before["eliminatedSample"])[0]
        assert any("relative volume" in f for f in before_item["reasons"]["failed"])

        STRATEGIES["momentum_breakout_long"]["config"]["min_relative_volume"] = 0.01  # drastically loosen
        after = await stage5_gates(STORE, None, [("DRIFT_USDT", "momentum_breakout_long")], now_ms=now_ms, eliminated_sample=10)
        after_item = (after["survivors"] + after["eliminatedSample"])[0]
        assert not any("relative volume" in f for f in after_item["reasons"]["failed"])
    finally:
        STRATEGIES["momentum_breakout_long"]["config"] = original_cfg


@pytest.mark.asyncio
async def test_stage5_insufficient_data_never_crashes_or_fabricates():
    out = await stage5_gates(STORE, None, [("NO_DATA_USDT", "momentum_breakout_long")], now_ms=1, eliminated_sample=10)
    assert out["survivors"] == []
    assert out["eliminatedSample"][0]["reason"].startswith("insufficient data")


# ---- Determinism + full orchestration + API round-trip -----------------------


@pytest.mark.asyncio
async def test_determinism_same_store_same_output():
    _seed_trending_symbol("DET_USDT", vol_ratio=2.0)
    STORE.activity.setdefault("DET_USDT", {})["15m"] = {"weight": 2.0, "activityScore": 90.0, "pattern": "SUSTAINED", "regimeType": "TREND_UP"}
    r1 = await run_funnel(STORE, None, timeframe="15m", top_k=10)
    r2 = await run_funnel(STORE, None, timeframe="15m", top_k=10)
    for s1, s2 in zip(r1["stages"], r2["stages"]):
        assert s1["survivors"] == s2["survivors"]
        assert s1["eliminatedSample"] == s2["eliminatedSample"]


@pytest.mark.asyncio
async def test_run_funnel_end_to_end_shape():
    _seed_trending_symbol("E2E_USDT", vol_ratio=2.5)
    STORE.activity.setdefault("E2E_USDT", {})["15m"] = {"weight": 2.5, "activityScore": 92.0, "pattern": "SUSTAINED", "regimeType": "TREND_UP"}
    result = await run_funnel(STORE, None, timeframe="15m", top_k=10)
    assert [s["stage"] for s in result["stages"]] == [1, 2, 3, 4, 5]
    assert result["stages"][0]["outputCount"] == 1
    assert "timingsMs" in result and "total" in result["timingsMs"]


def test_funnel_api_round_trip():
    with TestClient(app) as client:
        r = client.get("/api/v1/trading/funnel?timeframe=15m&top_k=5")
        assert r.status_code == 200
        body = r.json()
        assert len(body["stages"]) == 5
        assert body["config"]["timeframe"] == "15m"
