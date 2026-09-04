from fastapi.testclient import TestClient

from app.analytics.engine import intel_to_dict, score_universe
from app.main import app
from app.storage.memory import STORE


def test_api_v1_markets_and_metrics():
    STORE.put_tickers(
        [
            {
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
                "fundingRate": 0.0003,
                "indexPrice": 0.37,
                "fairPrice": 0.37,
                "riseFallRates": {"r7": 0.7, "r30": 4.0},
            }
        ]
    )
    rows = score_universe(STORE.ticker_list())
    STORE.put_intel([intel_to_dict(x) for x in rows], [])
    with TestClient(app) as client:
        r = client.get("/api/v1/markets")
        assert r.status_code == 200
        assert r.json()["items"][0]["symbol"] == "BTW_USDT"
        s = client.get("/api/v1/markets/BTW_USDT/scores")
        assert s.status_code == 200
        assert "reasons" in s.json()
        w = client.get("/api/v1/settings/scoring")
        assert w.status_code == 200
        assert "volatility" in w.json()["defaults"]
        h = client.get("/health/ready")
        assert h.status_code == 200
        m = client.get("/metrics")
        assert m.status_code == 200
        assert b"ourbit_api_requests_total" in m.content or b"python_info" in m.content
        wl = client.get("/api/v1/watchlists")
        assert "My Favorites" in wl.json()["items"]
        ov = client.get("/api/v1/trading/overview")
        assert ov.status_code == 200
        body_ov = ov.json()
        assert body_ov["provider"] == "RuleBasedIntelligenceProvider"
        assert "totalVolume24hUsdt" in body_ov
        assert "tickerCount" in body_ov
        assert body_ov["tickerCount"] >= 1
        assert body_ov["totalVolume24hUsdt"] >= 4e7
        st = client.get("/api/v1/trading/strategies")
        assert any(x["id"] == "momentum_breakout_long" for x in st.json()["items"])
        se = client.get("/api/v1/trading/sessions")
        assert se.status_code == 200
        hm = client.get("/api/v1/trading/sessions/heatmap")
        assert hm.status_code == 200
        assert "strategies" in hm.json()
        dash = client.get("/api/v1/trading/sessions/dashboard")
        assert dash.status_code == 200
        body = dash.json()
        assert "overlaps" in body and "timeline" in body
        assert "compare" in body
        pol = client.get("/api/v1/trading/lifecycle/policy")
        assert pol.status_code == 200
        assert pol.json()["version"].startswith("lifecycle:")
        lc = client.get("/api/v1/trading/lifecycle/metrics")
        assert lc.status_code == 200
        sys = client.get("/api/v1/system")
        assert sys.status_code == 200
        body = sys.json()
        assert body["api"] == "up"
        assert "cpuCount" in body["host"]
        assert "memory" in body["host"]
        assert body["databases"]["redis"]["name"] == "redis"
        assert body["databases"]["postgres"]["name"] == "postgres"
        assert body["usage"]["universe"] >= 1
        assert "signals" in body["usage"]
        alias = client.get("/api/v1/system/stats")
        assert alias.status_code == 200
        assert alias.json()["host"]["hostname"]
