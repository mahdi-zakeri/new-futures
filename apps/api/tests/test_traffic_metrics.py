from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest

from app.config import Settings
from app.online.scope import online_scope
from app.ourbit.rest import OurbitClient
from app.storage.memory import STORE


def _client(settings: Settings) -> OurbitClient:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"success": True, "data": [{"symbol": "BTC_USDT"}]})

    return OurbitClient(settings, transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def _reset_rollup():
    STORE.traffic_rollup = {}
    yield
    STORE.traffic_rollup = {}


@pytest.mark.asyncio
async def test_disabled_flag_never_touches_counters(monkeypatch):
    mocks = {
        name: MagicMock()
        for name in (
            "ourbit_api_requests_total",
            "ourbit_api_request_latency",
            "ourbit_api_errors_total",
            "ourbit_bytes_total",
        )
    }
    import app.observability.metrics as metrics_mod

    for name, mock in mocks.items():
        monkeypatch.setattr(metrics_mod, name, mock)

    client = _client(Settings(memory_store=True, traffic_metrics_enabled=False))
    with online_scope("ingest_tickers", data_type="ticker", refresh="interval"):
        await client.ticker()
    await client.aclose()

    for mock in mocks.values():
        mock.labels.assert_not_called()
    assert STORE.traffic_rollup == {}


@pytest.mark.asyncio
async def test_enabled_flag_increments_correct_feature_and_bytes(monkeypatch):
    mocks = {
        name: MagicMock()
        for name in (
            "ourbit_api_requests_total",
            "ourbit_api_request_latency",
            "ourbit_api_errors_total",
            "ourbit_bytes_total",
        )
    }
    import app.observability.metrics as metrics_mod

    for name, mock in mocks.items():
        monkeypatch.setattr(metrics_mod, name, mock)

    client = _client(Settings(memory_store=True, traffic_metrics_enabled=True))
    with online_scope("ingest_tickers", data_type="ticker", refresh="interval"):
        await client.ticker()
    await client.aclose()

    mocks["ourbit_api_requests_total"].labels.assert_called_once_with(feature="ingest_tickers", status="200")
    mocks["ourbit_api_requests_total"].labels.return_value.inc.assert_called_once()
    mocks["ourbit_api_request_latency"].labels.assert_called_once_with(feature="ingest_tickers")
    mocks["ourbit_bytes_total"].labels.assert_called_once_with(feature="ingest_tickers", source="ourbit")
    (nbytes,), _ = mocks["ourbit_bytes_total"].labels.return_value.inc.call_args
    assert nbytes == len(httpx.Response(200, json={"success": True, "data": [{"symbol": "BTC_USDT"}]}).content)
    mocks["ourbit_api_errors_total"].labels.assert_not_called()

    assert STORE.traffic_rollup["ingest_tickers"]["requests"] == 1
    assert STORE.traffic_rollup["ingest_tickers"]["bytes"] == nbytes
    assert STORE.traffic_rollup["ingest_tickers"]["lastStatus"] == "200"


@pytest.mark.asyncio
async def test_transport_exception_increments_errors_not_requests(monkeypatch):
    mocks = {
        name: MagicMock()
        for name in (
            "ourbit_api_requests_total",
            "ourbit_api_request_latency",
            "ourbit_api_errors_total",
            "ourbit_bytes_total",
        )
    }
    import app.observability.metrics as metrics_mod

    for name, mock in mocks.items():
        monkeypatch.setattr(metrics_mod, name, mock)

    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    client = OurbitClient(Settings(memory_store=True, traffic_metrics_enabled=True), transport=httpx.MockTransport(boom))
    with pytest.raises(httpx.ConnectError):
        with online_scope("ingest_tickers", data_type="ticker", refresh="interval"):
            await client.ticker()
    await client.aclose()

    mocks["ourbit_api_errors_total"].labels.assert_called_once_with(feature="ingest_tickers", kind="ConnectError")
    mocks["ourbit_api_requests_total"].labels.assert_not_called()
    assert STORE.traffic_rollup == {}


def test_system_traffic_endpoint_shape():
    from fastapi.testclient import TestClient

    from app.main import app

    STORE.traffic_rollup["ingest_tickers"] = {
        "requests": 3,
        "bytes": 900,
        "errors": 0,
        "lastStatus": "200",
        "lastAt": 1_700_000_000.0,
    }
    with TestClient(app) as client:
        r = client.get("/api/v1/system/traffic")
        assert r.status_code == 200
        body = r.json()
        assert "rows" in body and "enabled" in body and "uptimeSeconds" in body
        rows = {row["feature"]: row for row in body["rows"]}
        assert rows["ingest_tickers"]["requests"] == 3
        assert rows["ingest_tickers"]["bytes"] == 900
