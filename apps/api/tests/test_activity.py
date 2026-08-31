"""Market activity engine. Leakage, missing≠zero, ranking, optional strategy gates."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.analytics.engine import Klines
from app.main import app
from app.storage.memory import STORE
from app.trading.activity.engine import matrix_for, refresh_activity, sync_weight_zsets
from app.trading.activity.rank import rank_board
from app.trading.activity.score import score_timeframe
from app.trading.features import compute_features
from app.trading.mtf import head
from app.trading.regime import ema_trend
from app.trading.strategies import evaluate_all


def _kl(n: int = 80, spike: bool = False) -> Klines:
    close = []
    px = 100.0
    for i in range(n):
        px *= 1.001 if i > n // 3 else 1.0001
        close.append(px)
    high = [x * 1.004 for x in close]
    low = [x * 0.996 for x in close]
    opn = [close[0]] + close[:-1]
    vol = [1000.0 for _ in range(n)]
    if spike:
        high[-1] = close[-1] * 1.08
        close[-1] = high[-1] * 0.99
        opn[-1] = close[-2]
        vol[-1] = 9000.0
    base = int(datetime(2024, 6, 1, tzinfo=timezone.utc).timestamp() * 1000)
    ts = [base + i * 900_000 for i in range(n)]
    return Klines("Min15", ts, opn, high, low, close, vol, vol)


def test_future_bar_cannot_change_historical_activity():
    quiet = _kl(70, spike=False)
    spiked = _kl(71, spike=True)
    t = quiet.time[-1]
    a = score_timeframe("AAA_USDT", "15m", quiet, t)
    b = score_timeframe("AAA_USDT", "15m", head(spiked, 70), t)
    assert a and b
    assert a["activityScore"] == b["activityScore"]
    assert a["relativeVolume"] == b["relativeVolume"]
    assert a["absoluteActivityScore"] == b["absoluteActivityScore"]
    later = score_timeframe("AAA_USDT", "15m", spiked, spiked.time[-1])
    assert later
    assert later["relativeVolume"] != a["relativeVolume"] or later["activityScore"] != a["activityScore"]


def test_missing_components_are_unavailable_not_zero():
    kl = _kl(40)
    row = score_timeframe("AAA_USDT", "15m", kl, kl.time[-1])
    assert row
    assert row["components"]["liquidation_activity"]["status"] == "NOT_SUPPORTED"
    assert row["components"]["trade_activity"]["status"] == "UNAVAILABLE"
    assert row["components"]["oi_activity"]["status"] == "UNAVAILABLE"
    assert row["components"]["trade_activity"]["score"] is None
    assert row["breakdown"]["liquidation_activity"]["points"] is None


def test_rank_two_symbols_and_boards():
    STORE.activity.clear()
    STORE.klines["HOT_USDT"] = {"Min15": _kl(80, spike=True)}
    STORE.klines["COLD_USDT"] = {"Min15": _kl(80, spike=False)}
    refresh_activity(STORE, symbols=["HOT_USDT", "COLD_USDT"], timeframes=("15m",))
    rows = rank_board(STORE, timeframe="15m", board="activity")
    assert len(rows) >= 2
    assert rows[0]["rank"] == 1
    assert rows[0]["symbol"] in {"HOT_USDT", "COLD_USDT"}
    vol = rank_board(STORE, timeframe="15m", board="volume_anomaly")
    assert vol
    assert vol[0]["boardScore"] is not None


def test_activity_gate_absent_does_not_change_strategy():
    kl = _kl(80)
    v = compute_features("AAA_USDT", "15m", kl, kl.time[-1])["values"]
    snap = {
        "symbol": "AAA_USDT",
        "values": v,
        "mtf": {"perTimeframe": {"15m": "TREND_UP", "1h": "TREND_UP"}, "alignmentScore": 100},
        "sessions": ["LONDON"],
        "liquidityScore": 80,
        "now": datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc),
    }
    plain = evaluate_all(snap, only_ids=["momentum_breakout_long"])
    gated = evaluate_all(snap, only_ids=["momentum_breakout_long"], config_override={"min_activity_score": 99})
    assert "reasons" in plain[0]
    assert gated[0]["pass"] is False
    assert any("activityScore" in x for x in gated[0]["reasons"]["failed"])


def test_activity_api_lists():
    STORE.klines["HOT_USDT"] = {"Min15": _kl(80, spike=True)}
    refresh_activity(STORE, symbols=["HOT_USDT"], timeframes=("15m",))
    with TestClient(app) as client:
        r = client.get("/api/v1/trading/activity?timeframe=15m")
        assert r.status_code == 200
        m = client.get("/api/v1/trading/activity/matrix")
        assert m.status_code == 200
        d = client.get("/api/v1/trading/activity/HOT_USDT?timeframe=15m")
        assert d.status_code == 200
        assert "breakdown" in d.json()
        e = client.get("/api/v1/trading/activity/events")
        assert e.status_code == 200


def test_replay_as_of_and_strategy_gate_ignore_future_volume():
    from app.trading.mtf import slice_completed
    from app.trading.pipeline import build_snapshot

    quiet = _kl(70, spike=False)
    spiked = _kl(71, spike=True)
    t = quiet.time[-1] + 900_000  # last quiet bar has closed
    s1 = build_snapshot("AAA_USDT", {"Min15": quiet}, None, None, t)
    s2 = build_snapshot("AAA_USDT", slice_completed({"Min15": spiked}, t), None, None, t)
    assert s1 and s2 and s1.get("activity") and s2.get("activity")
    assert s1["activity"]["activityScore"] == s2["activity"]["activityScore"]
    assert s1["activity"]["relativeVolume"] == s2["activity"]["relativeVolume"]
    a = evaluate_all(s1, only_ids=["momentum_breakout_long"], config_override={"min_activity_score": 1})
    b = evaluate_all(s2, only_ids=["momentum_breakout_long"], config_override={"min_activity_score": 1})
    assert a[0]["pass"] == b[0]["pass"]


class _FakeRedis:
    """Minimal in-memory stand-in for redis.asyncio, just enough for sync_weight_zsets."""

    def __init__(self) -> None:
        self.zsets: dict[str, dict[str, float]] = {}
        self.expiries: dict[str, int] = {}

    async def zadd(self, key: str, mapping: dict[str, float]) -> None:
        self.zsets.setdefault(key, {}).update(mapping)

    async def zrem(self, key: str, *members: str) -> None:
        z = self.zsets.get(key) or {}
        for m in members:
            z.pop(m, None)

    async def expire(self, key: str, seconds: int) -> None:
        self.expiries[key] = seconds

    async def zrange(self, key: str, start: int, end: int):
        items = sorted((self.zsets.get(key) or {}).items(), key=lambda kv: kv[1])
        stop = None if end == -1 else end + 1
        return [k for k, _ in items[start:stop]]

    async def zrevrange(self, key: str, start: int, end: int, withscores: bool = False):
        items = sorted((self.zsets.get(key) or {}).items(), key=lambda kv: kv[1], reverse=True)
        stop = None if end == -1 else end + 1
        sliced = items[start:stop]
        return sliced if withscores else [k for k, _ in sliced]


def test_score_timeframe_regime_type_matches_ema_trend():
    kl = _kl(80, spike=True)
    v = compute_features("AAA_USDT", "15m", kl, kl.time[-1])["values"]
    row = score_timeframe("AAA_USDT", "15m", kl, kl.time[-1])
    assert row is not None
    assert row["regimeType"] == ema_trend(v)
    assert row["regimeType"] in ("TREND_UP", "TREND_DOWN", "RANGE")
    assert row["weight"] is None  # only refresh_activity() merges weight from vol_expansion


def test_refresh_activity_merges_weight_from_vol_expansion():
    STORE.activity.clear()
    STORE.vol_expansion.clear()
    STORE.klines["WEIGHTED_USDT"] = {"Min15": _kl(80, spike=True)}
    STORE.vol_expansion["WEIGHTED_USDT"] = {"15m": {"volatilityRatio": 2.0, "volumeRatio": 1.4}}
    updated = refresh_activity(STORE, symbols=["WEIGHTED_USDT"], timeframes=("15m",))
    assert updated and updated[0]["weight"] == pytest.approx(min(2.0, 1.4))


def test_refresh_activity_maps_1d_to_vol_expansions_24h_label():
    """Regression: found live. vol_expansion stores its daily bar under key '24h', Activity
    under '1d' — same Day1 interval, different label — the merge must translate, not miss."""
    STORE.activity.clear()
    STORE.vol_expansion.clear()
    STORE.klines["DAILY_USDT"] = {"Day1": _kl(80, spike=True)}
    STORE.vol_expansion["DAILY_USDT"] = {"24h": {"volatilityRatio": 1.6, "volumeRatio": 2.1}}
    updated = refresh_activity(STORE, symbols=["DAILY_USDT"], timeframes=("1d",))
    assert updated and updated[0]["weight"] == pytest.approx(min(1.6, 2.1))


def test_refresh_activity_weight_none_when_vol_expansion_missing():
    STORE.activity.clear()
    STORE.vol_expansion.clear()
    STORE.klines["UNWEIGHTED_USDT"] = {"Min15": _kl(80)}
    updated = refresh_activity(STORE, symbols=["UNWEIGHTED_USDT"], timeframes=("15m",))
    assert updated and updated[0]["weight"] is None


def test_matrix_for_includes_regime_weight_and_best_weight():
    STORE.activity.clear()
    STORE.vol_expansion.clear()
    STORE.klines["MTXA_USDT"] = {"Min15": _kl(80, spike=True)}
    STORE.vol_expansion["MTXA_USDT"] = {"15m": {"volatilityRatio": 1.8, "volumeRatio": 2.2}}
    refresh_activity(STORE, symbols=["MTXA_USDT"], timeframes=("15m",))
    rows = matrix_for(STORE, ["MTXA_USDT"])
    assert rows and rows[0]["symbol"] == "MTXA_USDT"
    cell = rows[0]["15m"]
    assert cell["weight"] == pytest.approx(1.8)
    assert cell["regimeType"] in ("TREND_UP", "TREND_DOWN", "RANGE")
    assert rows[0]["bestWeight"] == pytest.approx(1.8)


@pytest.mark.asyncio
async def test_sync_weight_zsets_pushes_and_prunes_stale_members():
    redis = _FakeRedis()
    rows = [
        {"symbol": "A_USDT", "timeframe": "15m", "weight": 2.0},
        {"symbol": "B_USDT", "timeframe": "15m", "weight": 1.0},
        {"symbol": "A_USDT", "timeframe": "1h", "weight": 0.5},
    ]
    await sync_weight_zsets(redis, rows)
    assert redis.zsets["activity:weight:15m"] == {"A_USDT": 2.0, "B_USDT": 1.0}
    assert redis.zsets["activity:weight:best"] == {"A_USDT": 2.0, "B_USDT": 1.0}
    assert redis.expiries["activity:weight:15m"] == 600

    # next cycle: B_USDT drops out (no longer scored) — must be pruned, not linger forever.
    await sync_weight_zsets(redis, [{"symbol": "A_USDT", "timeframe": "15m", "weight": 3.0}])
    assert redis.zsets["activity:weight:15m"] == {"A_USDT": 3.0}


@pytest.mark.asyncio
async def test_sync_weight_zsets_prunes_pre_existing_redis_members_on_first_call():
    """Regression: found live against the real running stack. Redis persists across process
    restarts but the process's own in-memory state doesn't — a symbol scored hours ago by a
    prior process must not linger forever just because the fresh process never tracked it."""
    redis = _FakeRedis()
    redis.zsets["activity:weight:15m"] = {"GHOST_USDT": 9.9}  # simulates data from before restart
    await sync_weight_zsets(redis, [{"symbol": "A_USDT", "timeframe": "15m", "weight": 1.0}])
    assert redis.zsets["activity:weight:15m"] == {"A_USDT": 1.0}
    assert "GHOST_USDT" not in redis.zsets["activity:weight:15m"]


@pytest.mark.asyncio
async def test_sync_weight_zsets_noop_without_redis():
    await sync_weight_zsets(None, [{"symbol": "A_USDT", "timeframe": "15m", "weight": 1.0}])  # must not raise


def test_non_admitted_symbol_never_appears_in_weight_ranking():
    """A symbol with no STORE.klines entry (never admitted) must never be scored, never get a
    weight, and never appear in the ZSET-sync input — the whole point of Tier A's cheapness."""
    STORE.activity.clear()
    STORE.vol_expansion.clear()
    STORE.klines.pop("NEVER_ADMITTED_USDT", None)
    STORE.vol_expansion["NEVER_ADMITTED_USDT"] = {"15m": {"volatilityRatio": 9.0, "volumeRatio": 9.0}}
    updated = refresh_activity(STORE, symbols=["NEVER_ADMITTED_USDT"], timeframes=("15m",))
    assert updated == []
    assert "NEVER_ADMITTED_USDT" not in STORE.activity


def test_ranking_at_t_uses_only_universe_at_t():
    STORE.activity.clear()
    STORE.klines["HOT_USDT"] = {"Min15": _kl(80, spike=True)}
    STORE.klines["COLD_USDT"] = {"Min15": _kl(80, spike=False)}
    refresh_activity(STORE, symbols=["HOT_USDT", "COLD_USDT"], timeframes=("15m",))
    before = [r["symbol"] for r in rank_board(STORE, timeframe="15m")]
    STORE.klines["FUTURE_USDT"] = {"Min15": _kl(80, spike=True)}
    after = [r["symbol"] for r in rank_board(STORE, timeframe="15m")]
    assert after == before
    assert "FUTURE_USDT" not in after

