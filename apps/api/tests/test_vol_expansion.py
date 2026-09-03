"""Volatility expansion metrics and scoring — no invented market data; synthetic closed bars only."""

from __future__ import annotations

from app.analytics.engine import Klines
from app.storage.memory import STORE
from app.trading.vol_expansion.metrics import (
    avg_absolute_change,
    directional_efficiency,
    mtf_direction_agreement,
    volatility_ratio,
)
from app.trading.vol_expansion.rank import rank_board
from app.trading.vol_expansion.score import classify_direction, classify_state, score_breakdown
from app.trading.vol_expansion.engine import refresh_vol_expansion, score_symbol


def _klines(n: int = 80, *, expand: bool = False) -> Klines:
    """Synthetic OHLC. expand=True → recent abs moves much larger than early baseline."""
    o, h, low, c, v, t = [], [], [], [], [], []
    price = 100.0
    base = 1_700_000_000_000
    for i in range(n):
        move = 0.002
        if expand and i > n - 12:
            move = 0.025
        elif expand and i > n - 24:
            move = 0.01
        o.append(price)
        nxt = price * (1.0 + move)
        c.append(nxt)
        h.append(max(price, nxt) * 1.001)
        low.append(min(price, nxt) * 0.999)
        v.append(1000.0 + (500.0 if expand and i > n - 12 else 0.0))
        t.append(base + i * 900_000)  # 15m
        price = nxt
    return Klines(interval="Min15", open=o, high=h, low=low, close=c, vol=v, amount=list(v), time=t)


def test_directional_efficiency_high_on_trend():
    kl = _klines(40, expand=False)
    eff = directional_efficiency(kl, n=20)
    assert eff["status"] == "AVAILABLE"
    assert eff["efficiency"] is not None
    assert eff["efficiency"] > 0.5


def test_volatility_ratio_detects_expansion():
    quiet = _klines(80, expand=False)
    loud = _klines(80, expand=True)
    base = avg_absolute_change(quiet, 40)
    cur = avg_absolute_change(loud, 8)
    r = volatility_ratio(cur, base)
    assert r is not None and r > 1.5


def test_score_not_buy_from_vol_alone():
    br = score_breakdown(
        vol_ratio=3.0,
        accelerating=False,
        accel_value=0.0,
        mtf_agreement=0.3,
        mtf_bias="NEUTRAL",
        efficiency=0.1,
        volume_ratio=1.0,
        oi_change=None,
        liquidity_ok=True,
    )
    assert br["score"] < 100
    assert br["breakdown"]["directionalEfficiency"]["status"] == "AVAILABLE"


def test_noise_direction_when_low_efficiency():
    assert classify_direction(mtf_bias="LONG_BIAS", efficiency=0.1, signed_primary=0.05) == "NOISE"


def test_state_early_then_confirmed():
    s1 = classify_state(prev="NORMAL", vol_ratio=1.5, accelerating=True, efficiency=0.3, score=50, volume_ratio=1.2)
    assert s1 == "EARLY_EXPANSION"
    s2 = classify_state(prev=s1, vol_ratio=2.0, accelerating=True, efficiency=0.4, score=70, volume_ratio=2.0)
    assert s2 == "CONFIRMED_EXPANSION"


def test_mtf_agreement():
    m = mtf_direction_agreement({"5m": 0.01, "15m": 0.02, "1h": 0.03, "4h": -0.001})
    assert m["bias"] == "LONG_BIAS"


def test_engine_on_store():
    STORE.vol_expansion = {}
    STORE.klines = {
        "BTW_USDT": {
            "Min15": _klines(100, expand=True).__dict__,
            "Min5": _klines(100, expand=True).__dict__ | {"interval": "Min5"},
            "Min60": _klines(100, expand=True).__dict__ | {"interval": "Min60"},
            "Hour4": _klines(40, expand=True).__dict__ | {"interval": "Hour4"},
            "Day1": _klines(30, expand=False).__dict__ | {"interval": "Day1"},
        }
    }
    # Klines.from_api expects API shape — put real Klines objects
    STORE.klines["BTW_USDT"] = {
        "Min15": _klines(100, expand=True),
        "Min5": _klines(120, expand=True),
        "Min60": _klines(80, expand=True),
        "Hour4": _klines(40, expand=True),
        "Day1": _klines(30, expand=False),
    }
    STORE.tickers["BTW_USDT"] = {"symbol": "BTW_USDT", "lastPrice": 120.0, "riseFallRate": 0.1, "holdVol": 1000}
    STORE.intel = [{"symbol": "BTW_USDT", "flags": {"liquidityOk": True}, "spreadBps": 5}]
    rows = refresh_vol_expansion(STORE, symbols=["BTW_USDT"], timeframes=("15m",))
    assert rows
    row = score_symbol(STORE, "BTW_USDT", timeframe="15m")
    assert row is not None
    assert row["signalScore"] is not None
    assert "scoreBreakdown" in row
    assert row["mtfChanges"]["12h"]["source"] == "derived_min60"
    ranked = rank_board(STORE, timeframe="15m", sort="signalScore", limit=10)
    assert ranked and ranked[0]["symbol"] == "BTW_USDT"


def test_bootstrap_with_few_bars():
    STORE.vol_expansion = {}
    STORE.klines = {
        "BOOT_USDT": {
            "Min15": _klines(5, expand=True),
            "Min5": _klines(5, expand=True),
        }
    }
    STORE.tickers["BOOT_USDT"] = {"symbol": "BOOT_USDT", "lastPrice": 1.0, "riseFallRate": 0.01}
    row = score_symbol(STORE, "BOOT_USDT", timeframe="15m")
    assert row is not None
    assert row["coverage"] == "BOOTSTRAP"


def test_ensure_vol_expansion_from_klines():
    STORE.vol_expansion = {}
    STORE.klines = {"ZZZ_USDT": {"Min15": _klines(90, expand=True), "Min5": _klines(90, expand=True)}}
    STORE.tickers["ZZZ_USDT"] = {"symbol": "ZZZ_USDT", "lastPrice": 2.0}
    from app.trading.vol_expansion.engine import ensure_vol_expansion

    n = ensure_vol_expansion(STORE, min_board=5)
    assert n >= 1
    assert "ZZZ_USDT" in STORE.vol_expansion
    from fastapi.testclient import TestClient

    from app.main import app

    STORE.klines["AAA_USDT"] = {
        "Min15": _klines(90, expand=True),
        "Min5": _klines(90, expand=True),
        "Min60": _klines(80, expand=True),
        "Hour4": _klines(40, expand=True),
        "Day1": _klines(20, expand=False),
    }
    STORE.tickers["AAA_USDT"] = {"symbol": "AAA_USDT", "lastPrice": 10.0, "riseFallRate": 0.05, "holdVol": 50}
    refresh_vol_expansion(STORE, symbols=["AAA_USDT"], timeframes=("15m",))
    with TestClient(app) as client:
        r = client.get("/api/v1/trading/vol-expansion?timeframe=15m&limit=20")
        assert r.status_code == 200
        body = r.json()
        assert "items" in body
        assert "freshness" in body
        s = client.get("/api/v1/trading/vol-expansion/AAA_USDT?timeframe=15m")
        assert s.status_code == 200
        item = s.json()["item"]
        assert item["symbol"] == "AAA_USDT"
        assert "scoreBreakdown" in item
        for key in (
            "signalScore",
            "signalState",
            "volatilityRatio",
            "accelerationLadder",
            "scoreBreakdown",
            "direction",
            "coverage",
            "dataFreshness",
            "mtfChanges",
            "timeline",
        ):
            assert key in item
        assert "accelerationComposite" in item
        assert "leverageTier" in item
        assert "maxLeverage" in item
        assert "minRelevantRangePct" in item
        h = client.get("/api/v1/trading/vol-expansion/heatmap")
        assert h.status_code == 200
        v = client.get("/api/v1/trading/vol-expansion/AAA_USDT/volatility")
        assert v.status_code == 200
        assert "volatilityRatio" in v.json()
        assert "accelerationComposite" in v.json()
        mf = client.get("/api/v1/trading/vol-expansion/AAA_USDT/momentum-flow")
        assert mf.status_code == 200
        body_mf = mf.json()
        assert "items" in body_mf
        assert "freshness" in body_mf
        assert body_mf["freshness"] in ("LIVE", "DELAYED", "STALE", "NO_DATA")
        if body_mf["items"]:
            assert "timestamp" in body_mf["items"][0]
            assert "momentumFlowPct" in body_mf["items"][0]
            assert "state" in body_mf["items"][0]
