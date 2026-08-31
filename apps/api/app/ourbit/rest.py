from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.config import Settings
from app.ourbit.signing import contract_sign, sorted_query_string

log = logging.getLogger("ourbit.rest")

WRITE_DENIED = "REFUSED: dashboard never sends Ourbit trading or withdrawal requests"


class OurbitDeniedError(RuntimeError):
    pass


class OurbitHttpError(RuntimeError):
    def __init__(self, status: int, body: str, url: str):
        super().__init__(f"Ourbit HTTP {status} {url}")
        self.status = status
        self.body = body
        self.url = url


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return f"{key[:4]}…{key[-4:]}"


class OurbitClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self._client = httpx.AsyncClient(
            base_url=settings.ourbit_contract_rest_url.rstrip("/"),
            timeout=httpx.Timeout(20.0, connect=10.0),
            headers={"User-Agent": "ourbit-intel-dashboard/1.0"},
            transport=transport,
        )
        self._spot = httpx.AsyncClient(
            base_url=settings.ourbit_spot_rest_url.rstrip("/"),
            timeout=httpx.Timeout(20.0, connect=10.0),
            headers={"User-Agent": "ourbit-intel-dashboard/1.0"},
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()
        await self._spot.aclose()

    def _deny_write(self, path: str) -> None:
        normalized = path.split("?")[0]
        for denied in self.settings.write_paths_denied:
            if normalized.endswith(denied) or denied in normalized:
                raise OurbitDeniedError(WRITE_DENIED)

    def _note_traffic(
        self,
        decision: dict[str, Any],
        *,
        status: str | None = None,
        nbytes: int = 0,
        seconds: float = 0.0,
        error_kind: str | None = None,
    ) -> None:
        """Feature-level Ourbit traffic attribution. No-op unless traffic_metrics_enabled."""
        if not self.settings.traffic_metrics_enabled:
            return
        from app.observability.metrics import (
            ourbit_api_errors_total,
            ourbit_api_request_latency,
            ourbit_api_requests_total,
            ourbit_bytes_total,
        )
        from app.storage.memory import STORE

        feature = str(decision.get("feature") or "unscoped")
        source = str(decision.get("source") or "ourbit")
        if error_kind:
            ourbit_api_errors_total.labels(feature=feature, kind=error_kind).inc()
            return
        ourbit_api_requests_total.labels(feature=feature, status=status or "").inc()
        ourbit_api_request_latency.labels(feature=feature).observe(seconds)
        ourbit_bytes_total.labels(feature=feature, source=source).inc(max(0, nbytes))
        row = STORE.traffic_rollup.setdefault(
            feature, {"requests": 0, "bytes": 0, "errors": 0, "lastStatus": None, "lastAt": None}
        )
        row["requests"] += 1
        row["bytes"] += max(0, nbytes)
        row["lastStatus"] = status or ""
        row["lastAt"] = time.time()

    async def public_get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self._deny_write(path)
        from app.online.gate import authorize, note_response

        decision = authorize(path=path, symbol=(params or {}).get("symbol"), timeframe=(params or {}).get("interval"))
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        t0 = time.perf_counter()
        try:
            r = await self._client.get(path, params=clean)
        except Exception as exc:
            self._note_traffic(decision, error_kind=type(exc).__name__)
            raise
        nbytes = len(r.content or b"")
        note_response(decision, nbytes)
        self._note_traffic(decision, status=str(r.status_code), nbytes=nbytes, seconds=time.perf_counter() - t0)
        return self._parse(r, path)

    async def private_get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self._deny_write(path)
        from app.online.gate import authorize, note_response

        decision = authorize(path=path, symbol=(params or {}).get("symbol"))
        if not self.settings.ourbit_api_key or not self.settings.ourbit_api_secret:
            raise OurbitDeniedError("Ourbit API credentials not configured")
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        ts = str(int((await self.server_time_ms())))
        query = sorted_query_string({k: str(v) for k, v in clean.items()})
        sig = contract_sign(self.settings.ourbit_api_key, self.settings.ourbit_api_secret, ts, query)
        headers = {
            "ApiKey": self.settings.ourbit_api_key,
            "Request-Time": ts,
            "Signature": sig,
            "Content-Type": "application/json",
            "Recv-Window": str(max(1, self.settings.ourbit_recv_window_ms // 1000)),
        }
        t0 = time.perf_counter()
        try:
            r = await self._client.get(path, params=clean, headers=headers)
        except Exception as exc:
            self._note_traffic(decision, error_kind=type(exc).__name__)
            raise
        # never log headers
        nbytes = len(r.content or b"")
        note_response(decision, nbytes)
        self._note_traffic(decision, status=str(r.status_code), nbytes=nbytes, seconds=time.perf_counter() - t0)
        return self._parse(r, path)

    async def server_time_ms(self) -> int:
        data = await self.public_get("/api/v1/contract/ping")
        return int(data)

    def _parse(self, response: httpx.Response, path: str) -> Any:
        text = response.text
        if response.status_code == 429:
            retry = response.headers.get("Retry-After")
            log.warning("ourbit 429 path=%s retry_after=%s", path, retry)
            raise OurbitHttpError(429, text[:500], path)
        if response.status_code >= 500:
            log.warning("ourbit 5xx path=%s status=%s (execution unknown per spot docs; GET treated as retryable)", path, response.status_code)
            raise OurbitHttpError(response.status_code, text[:500], path)
        if response.status_code >= 400:
            raise OurbitHttpError(response.status_code, text[:500], path)
        payload = response.json()
        if isinstance(payload, dict) and payload.get("success") is False:
            raise OurbitHttpError(payload.get("code") or 400, str(payload.get("message") or payload)[:500], path)
        if isinstance(payload, dict) and "data" in payload:
            return payload["data"]
        return payload

    async def ping(self) -> int:
        return await self.server_time_ms()

    async def contract_detail(self, symbol: str | None = None) -> Any:
        params = {"symbol": symbol} if symbol else None
        return await self.public_get("/api/v1/contract/detail", params)

    async def support_currencies(self) -> Any:
        return await self.public_get("/api/v1/contract/support_currencies")

    async def ticker(self, symbol: str | None = None) -> Any:
        params = {"symbol": symbol} if symbol else None
        return await self.public_get("/api/v1/contract/ticker", params)

    async def depth(self, symbol: str, limit: int | None = None) -> Any:
        params = {"limit": limit} if limit else None
        return await self.public_get(f"/api/v1/contract/depth/{symbol}", params)

    async def index_price(self, symbol: str) -> Any:
        return await self.public_get(f"/api/v1/contract/index_price/{symbol}")

    async def fair_price(self, symbol: str) -> Any:
        return await self.public_get(f"/api/v1/contract/fair_price/{symbol}")

    async def funding_rate(self, symbol: str) -> Any:
        return await self.public_get(f"/api/v1/contract/funding_rate/{symbol}")

    async def kline(self, symbol: str, interval: str, start: int | None = None, end: int | None = None) -> Any:
        if interval not in self.settings.kline_allowlist:
            raise ValueError(f"unsupported contract interval {interval}")
        params = {"interval": interval, "start": start, "end": end}
        return await self.public_get(f"/api/v1/contract/kline/{symbol}", params)

    async def deals(self, symbol: str, limit: int = 100) -> Any:
        return await self.public_get(f"/api/v1/contract/deals/{symbol}", {"limit": min(limit, 100)})

    async def risk_reverse(self) -> Any:
        return await self.public_get("/api/v1/contract/risk_reverse")

    async def funding_history(self, symbol: str, page_num: int = 1, page_size: int = 50) -> Any:
        return await self.public_get(
            "/api/v1/contract/funding_rate/history",
            {"symbol": symbol, "page_num": page_num, "page_size": min(page_size, 100)},
        )

    async def assets(self) -> Any:
        return await self.private_get("/api/v1/private/account/assets")

    async def open_positions(self, symbol: str | None = None) -> Any:
        params = {"symbol": symbol} if symbol else None
        return await self.private_get("/api/v1/private/position/open_positions", params)

    async def history_positions(self, **params: Any) -> Any:
        return await self.private_get("/api/v1/private/position/list/history_positions", params)

    async def funding_records(self, **params: Any) -> Any:
        return await self.private_get("/api/v1/private/position/funding_records", params)

    async def open_orders(self, symbol: str, page_num: int = 1, page_size: int = 20) -> Any:
        return await self.private_get(
            f"/api/v1/private/order/list/open_orders/{symbol}",
            {"page_num": page_num, "page_size": page_size},
        )

    async def history_orders(self, **params: Any) -> Any:
        return await self.private_get("/api/v1/private/order/list/history_orders", params)

    async def order_deals(self, **params: Any) -> Any:
        return await self.private_get("/api/v1/private/order/list/order_deals", params)

    async def transfer_record(self, **params: Any) -> Any:
        return await self.private_get("/api/v1/private/account/transfer_record", params)

    get_exchange_info = contract_detail
    get_symbols = contract_detail
    get_ticker = ticker
    get_klines = kline
    get_order_book = depth
    get_trades = deals
    get_funding_rate = funding_rate
    get_funding_history = funding_history
    get_index_price = index_price
    get_fair_price = fair_price
    get_risk_reverse = risk_reverse
    get_assets = assets
    get_positions = open_positions
    get_orders = open_orders
    get_account = assets
