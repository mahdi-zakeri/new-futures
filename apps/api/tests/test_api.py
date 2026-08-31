from fastapi.testclient import TestClient

from app.analytics.engine import intel_to_dict, score_universe
from app.main import app
from app.storage.memory import STORE


def test_health_and_rankings():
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
        h = client.get("/health")
        assert h.status_code == 200
        r = client.get("/v1/intel/rankings")
        assert r.status_code == 200
        items = r.json()["items"]
        assert items[0]["symbol"] == "BTW_USDT"
        d = client.get("/v1/intel/symbols/BTW_USDT")
        assert d.status_code == 200
        assert "answers" in d.json()
