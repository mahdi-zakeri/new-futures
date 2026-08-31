"""Online data policy: master switch, scopes, budgets, no unscoped production fetches."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.online.exceptions import OnlineDeniedError
from app.online.gate import authorize
from app.online.policy import allow, filter_symbols, restricted_universe
from app.online.scope import online_scope
from app.storage.memory import STORE


@pytest.fixture(autouse=True)
def _reset_overlay():
    STORE.online_overlay = {}
    yield
    STORE.online_overlay = {}


def test_feature_enabled_does_not_grant_online():
    STORE.online_overlay = {"mode": "full", "features": {"ingest_tickers": {"enabled": True, "online": False}}}
    with pytest.raises(OnlineDeniedError) as exc:
        with online_scope("ingest_tickers", data_type="ticker"):
            authorize()
    assert exc.value.code == "FEATURE_ONLINE_OFF"


def test_global_offline_blocks_all():
    STORE.online_overlay = {"mode": "offline", "enabled": False}
    with pytest.raises(OnlineDeniedError) as exc:
        with online_scope("ingest_tickers", data_type="ticker"):
            authorize()
    assert exc.value.code == "GLOBAL_OFF"


def test_cached_mode_blocks_live_fetch():
    STORE.online_overlay = {"mode": "cached", "enabled": True}
    with pytest.raises(OnlineDeniedError) as exc:
        with online_scope("ingest_klines", data_type="candles", symbol="BTC_USDT"):
            authorize()
    assert exc.value.code == "CACHED_MODE"


def test_selective_allows_only_listed_features():
    STORE.online_overlay = {"mode": "selective", "selective": ["ingest_klines"]}
    with online_scope("ingest_klines", data_type="candles", symbol="BTC_USDT", timeframe="Min15"):
        assert authorize()["allowed"] is True
    with pytest.raises(OnlineDeniedError) as exc:
        with online_scope("ingest_tickers", data_type="ticker"):
            authorize()
    assert exc.value.code == "FEATURE_ONLINE_OFF"


def test_whitelist_rejects_other_symbols_and_universe_dump():
    STORE.online_overlay = {"symbol_mode": "whitelist", "symbols": ["BTC_USDT"]}
    with pytest.raises(OnlineDeniedError) as exc:
        with online_scope("ingest_tickers", data_type="ticker"):
            authorize()
    assert exc.value.code == "SYMBOL"
    with pytest.raises(OnlineDeniedError):
        with online_scope("ingest_tickers", data_type="ticker", symbol="ETH_USDT"):
            authorize()
    with online_scope("ingest_tickers", data_type="ticker", symbol="BTC_USDT"):
        assert authorize()["allowed"] is True
    assert restricted_universe() == ["BTC_USDT"]
    assert filter_symbols(["BTC_USDT", "ETH_USDT"]) == ["BTC_USDT"]


def test_timeframe_and_source_and_type():
    STORE.online_overlay = {"timeframes": ["Min15"], "sources": ["ourbit"]}
    with pytest.raises(OnlineDeniedError) as exc:
        with online_scope("ingest_klines", data_type="candles", symbol="BTC_USDT", timeframe="Min1"):
            authorize()
    assert exc.value.code == "TIMEFRAME"
    with pytest.raises(OnlineDeniedError) as exc2:
        with online_scope("ingest_news", source="rss", data_type="news"):
            authorize()
    assert exc2.value.code == "SOURCE"


def test_unscoped_denied_in_production_settings():
    with pytest.raises(OnlineDeniedError) as exc:
        allow(feature="", source="ourbit", data_type="ticker", settings=Settings(app_env="production", online_data_enabled=True))
    assert exc.value.code == "UNSCOPED"


def test_unknown_feature_denied_in_production():
    with pytest.raises(OnlineDeniedError) as exc:
        allow(
            feature="experimental_xyz",
            source="ourbit",
            data_type="ticker",
            settings=Settings(app_env="production", online_data_enabled=True),
        )
    assert exc.value.code == "UNKNOWN_FEATURE"


def test_budget_stops_consumption():
    from app.online import policy as P

    P._BUDGET.hour = {"requests": 0, "bytes": 0, "reset_at": 9e18}
    P._BUDGET.day = {"requests": 0, "bytes": 0, "reset_at": 9e18}
    s = Settings(app_env="production", online_data_enabled=True, online_data_hourly_requests=1)
    with online_scope("ingest_tickers", data_type="ticker", symbol="BTC_USDT"):
        allow(feature="ingest_tickers", source="ourbit", data_type="ticker", symbol="BTC_USDT", settings=s)
        P._BUDGET.add(requests=1)
        with pytest.raises(OnlineDeniedError) as exc:
            allow(feature="ingest_tickers", source="ourbit", data_type="ticker", symbol="BTC_USDT", settings=s)
        assert exc.value.code == "BUDGET"
    P._BUDGET.hour = {"requests": 0, "bytes": 0, "reset_at": 0}
    P._BUDGET.day = {"requests": 0, "bytes": 0, "reset_at": 0}


def test_online_api_get():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        r = client.get("/api/v1/online-data")
        assert r.status_code == 200
        body = r.json()
        assert "features" in body
        assert body["mode"] in ("offline", "cached", "selective", "full")
        p = client.patch("/api/v1/online-data", json={"mode": "selective", "selective": ["ingest_tickers"]})
        assert p.status_code == 200
        assert p.json()["mode"] == "selective"
