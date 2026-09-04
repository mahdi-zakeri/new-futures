"""Volatility expansion metrics and scoring — no invented market data; synthetic closed bars only."""

from __future__ import annotations

from app.analytics.engine import Klines
from app.storage.memory import STORE
from app.trading.features import compute_features
from app.trading.vol_expansion.metrics import (
    avg_absolute_change,
    directional_efficiency,
    mtf_direction_agreement,
    volatility_ratio,
)
from app.trading.vol_expansion.rank import rank_board
from app.trading.vol_expansion.score import classify_direction, classify_state, score_breakdown
from app.trading.vol_expansion.engine import analysis_payload, atr_by_timeframe, refresh_vol_expansion, score_symbol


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


def test_score_symbol_atr_percentage_matches_compute_features():
    """Scanner atrPercentage is the same ATR_percentage compute_features already returns — not a second ATR."""
    kl = _klines(80, expand=True)
    expected = compute_features("ATRCOL_USDT", "15m", kl, kl.time[-1])["values"]["ATR_percentage"]
    STORE.vol_expansion = {}
    STORE.klines = {"ATRCOL_USDT": {"Min15": kl}}
    STORE.tickers["ATRCOL_USDT"] = {"symbol": "ATRCOL_USDT", "lastPrice": kl.close[-1]}
    row = score_symbol(STORE, "ATRCOL_USDT", timeframe="15m")
    assert row is not None
    assert row["atrPercentage"] == expected
    assert expected > 0


def _klines_priced(start: float, n: int = 80, *, rel_move: float) -> Klines:
    """Closed bars whose range scales with price so ATR% tracks rel_move, not the quote."""
    o, h, low, c, v, t = [], [], [], [], [], []
    price = start
    base = 1_700_000_000_000
    for i in range(n):
        o.append(price)
        nxt = price * (1.0 + rel_move)
        c.append(nxt)
        h.append(max(price, nxt) * (1.0 + rel_move * 0.5))
        low.append(min(price, nxt) * (1.0 - rel_move * 0.5))
        v.append(1000.0)
        t.append(base + i * 900_000)
        price = nxt
    return Klines(interval="Min15", open=o, high=h, low=low, close=c, vol=v, amount=list(v), time=t)


def test_atr_percentage_normalizes_across_price_levels():
    """A cheap, jumpy name must show a higher ATR% than a high-priced quiet name (the column's point)."""
    btc = _klines_priced(100_000.0, rel_move=0.001)
    alt = _klines_priced(0.04, rel_move=0.02)
    STORE.vol_expansion = {}
    STORE.klines = {"BTC_USDT": {"Min15": btc}, "PEPE_USDT": {"Min15": alt}}
    STORE.tickers["BTC_USDT"] = {"symbol": "BTC_USDT", "lastPrice": btc.close[-1]}
    STORE.tickers["PEPE_USDT"] = {"symbol": "PEPE_USDT", "lastPrice": alt.close[-1]}
    btc_row = score_symbol(STORE, "BTC_USDT", timeframe="15m")
    alt_row = score_symbol(STORE, "PEPE_USDT", timeframe="15m")
    assert btc_row is not None and alt_row is not None
    assert alt_row["atrPercentage"] > btc_row["atrPercentage"] * 5
    STORE.vol_expansion = {
        "BTC_USDT": {"15m": btc_row},
        "PEPE_USDT": {"15m": alt_row},
    }
    ranked = rank_board(STORE, timeframe="15m", sort="atrPercentage", dir="desc")
    assert [r["symbol"] for r in ranked] == ["PEPE_USDT", "BTC_USDT"]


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


def test_atr_by_timeframe_matches_compute_features_per_tf():
    from dataclasses import replace

    kl = _klines(80, expand=False)
    ts = 2_000_000_000_000
    STORE.klines["ATFMTF_USDT"] = {
        "Min5": replace(kl, interval="Min5"),
        "Min15": replace(kl, interval="Min15"),
        "Min60": replace(kl, interval="Min60"),
        "Hour4": replace(kl, interval="Hour4"),
        "Day1": replace(kl, interval="Day1"),
    }
    STORE.tickers["ATFMTF_USDT"] = {"symbol": "ATFMTF_USDT", "lastPrice": kl.close[-1]}
    STORE.vol_expansion = {}
    got = atr_by_timeframe(STORE, "ATFMTF_USDT", ts)
    feat_tf = {"5m": "5m", "15m": "15m", "1h": "1h", "4h": "4h", "24h": "1d"}
    ourbit = {"5m": "Min5", "15m": "Min15", "1h": "Min60", "4h": "Hour4", "24h": "Day1"}
    for display, ftf in feat_tf.items():
        expected = compute_features("ATFMTF_USDT", ftf, STORE.klines["ATFMTF_USDT"][ourbit[display]], ts)["values"]
        assert got[display]["status"] == "AVAILABLE"
        assert got[display]["atr"] == expected["ATR"]
        assert got[display]["atrPercentage"] == expected["ATR_percentage"]
    row = score_symbol(STORE, "ATFMTF_USDT", timeframe="15m", ts_ms=ts)
    assert row is not None
    STORE.vol_expansion["ATFMTF_USDT"] = {"15m": row}
    payload = analysis_payload(STORE, "ATFMTF_USDT", "15m")
    assert payload is not None
    assert "atrByTimeframe" in payload
    assert payload["atrByTimeframe"]["15m"]["atr"] == got["15m"]["atr"]
