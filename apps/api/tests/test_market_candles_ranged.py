"""GET /markets/{symbol}/candles start/end params (historical window for the "View on chart"
trade overlay). Default (no start/end) behavior must be byte-identical to before this feature —
including the STORE.klines cache write, since that cache is read by the normal live-browsing
chart's OnlineDeniedError fallback AND by unrelated trading/backtest/strategy code
(app/api/trading.py, app/ai/runtime.py, app/trading/funnel/engine.py) as the shared "latest live
window". A start/end-ranged (historical) fetch must never write into it."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.security.deps import get_client
from app.storage.memory import STORE


class _FakeClient:
    def __init__(self):
        self.calls: list[dict] = []

    async def kline(self, symbol: str, interval: str, start=None, end=None):
        self.calls.append({"symbol": symbol, "interval": interval, "start": start, "end": end})
        return {"time": [1, 2], "open": [1.0, 1.0], "high": [1.0, 1.0], "low": [1.0, 1.0], "close": [1.0, 1.0], "vol": [1.0, 1.0]}


def _client():
    fake = _FakeClient()
    app.dependency_overrides[get_client] = lambda: fake
    return fake


def _teardown():
    app.dependency_overrides.pop(get_client, None)
    STORE.klines.pop("BTC_USDT", None)


def test_default_no_start_end_unchanged_and_writes_cache():
    fake = _client()
    STORE.klines.pop("BTC_USDT", None)
    try:
        with TestClient(app) as tc:
            r = tc.get("/api/v1/markets/BTC_USDT/candles?interval=Min60")
            assert r.status_code == 200
            assert r.json()["data"]["time"] == [1, 2]
        assert fake.calls == [{"symbol": "BTC_USDT", "interval": "Min60", "start": None, "end": None}]
        assert STORE.klines.get("BTC_USDT", {}).get("Min60") is not None
    finally:
        _teardown()


def test_ranged_start_end_passed_through_and_does_not_touch_cache():
    fake = _client()
    STORE.klines.pop("BTC_USDT", None)
    try:
        with TestClient(app) as tc:
            r = tc.get("/api/v1/markets/BTC_USDT/candles?interval=Min60&start=1000&end=2000")
            assert r.status_code == 200
            assert r.json()["data"]["time"] == [1, 2]
        assert fake.calls == [{"symbol": "BTC_USDT", "interval": "Min60", "start": 1000, "end": 2000}]
        # The historical fetch must NOT have written to the shared STORE.klines cache.
        assert STORE.klines.get("BTC_USDT") is None
    finally:
        _teardown()


def test_ranged_does_not_corrupt_a_preexisting_cache_entry():
    """A prior live-browsing fetch already cached a "latest window" — a subsequent historical
    (start/end) fetch for the same symbol+interval must leave that cached entry untouched."""
    _client()
    STORE.klines.pop("BTC_USDT", None)
    STORE.put_kline("BTC_USDT", "Min60", {"time": ["latest-window-sentinel"]})
    try:
        with TestClient(app) as tc:
            r = tc.get("/api/v1/markets/BTC_USDT/candles?interval=Min60&start=1000&end=2000")
            assert r.status_code == 200
        assert STORE.klines["BTC_USDT"]["Min60"] == {"time": ["latest-window-sentinel"]}
    finally:
        _teardown()


def test_only_one_of_start_end_falls_back_to_default_unranged_call():
    fake = _client()
    STORE.klines.pop("BTC_USDT", None)
    try:
        with TestClient(app) as tc:
            r = tc.get("/api/v1/markets/BTC_USDT/candles?interval=Min60&start=1000")
            assert r.status_code == 200
        # Both start and end are required to switch into ranged mode — a lone `start` behaves
        # exactly like today (the default path, cache written).
        assert fake.calls == [{"symbol": "BTC_USDT", "interval": "Min60", "start": None, "end": None}]
        assert STORE.klines.get("BTC_USDT", {}).get("Min60") is not None
    finally:
        _teardown()
