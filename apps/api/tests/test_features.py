from app.analytics.alerts import emit_alerts
from app.analytics.engine import rsi, score_universe


def test_rsi_bounds():
    up = list(range(1, 40))
    down = list(range(40, 0, -1))
    assert rsi([float(x) for x in up]) > 70
    assert rsi([float(x) for x in down]) < 30


def test_tags_and_reasons_on_btw():
    btw = {
        "symbol": "BTW_USDT",
        "lastPrice": 0.37,
        "bid1": 0.369,
        "ask1": 0.371,
        "high24Price": 0.69,
        "lower24Price": 0.26,
        "riseFallRate": -0.3,
        "volume24": 1e6,
        "amount24": 4e7,
        "holdVol": 10,
        "fundingRate": 0.002,
        "indexPrice": 0.37,
        "fairPrice": 0.37,
        "riseFallRates": {"r7": 0.7, "r30": 4.0},
    }
    quiet = {
        "symbol": "QQQ_USDT",
        "lastPrice": 1,
        "bid1": 1,
        "ask1": 1.0001,
        "high24Price": 1.001,
        "lower24Price": 0.999,
        "riseFallRate": 0.001,
        "volume24": 10,
        "amount24": 10,
        "holdVol": 1,
        "fundingRate": 0.0001,
        "indexPrice": 1,
        "fairPrice": 1,
        "riseFallRates": {"r7": 0.0, "r30": 0.0},
    }
    ranked = score_universe([btw, quiet])
    row = next(x for x in ranked if x.symbol == "BTW_USDT")
    assert "HIGH_VOLATILITY" in row.tags
    assert row.reasons["positive"]
    assert row.overall_score == row.opportunity_score
    alerts = emit_alerts(
        [
            {
                "symbol": "BTW_USDT",
                "flags": {"unusualVol": True, "fundingExtreme": True},
                "scores": {"volatility": 91, "overall": 80, "volume": 40, "momentum": 40, "trend": 40},
                "tags": ["HIGH_VOLATILITY"],
                "reasons": {"positive": ["range"]},
                "marketRegime": "high_vol_trend",
            }
        ],
        1,
    )
    assert any(a["rule"] == "VOLATILITY_SPIKE" for a in alerts)
    assert alerts[0]["status"] == "open"
    assert alerts[0]["id"]
