"""Optional contract WebSocket.

Ourbit HTML/Postman do not document contract WS. Enable only after ops confirm
`OURBIT_CONTRACT_WS_URL` (default wss://futures.ourbit.com/edge) accepts the
`{"method":"ping"}` handshake. REST ingest remains the source of truth.
"""

from __future__ import annotations

import asyncio
import json
import logging

from app.config import Settings

log = logging.getLogger("ourbit.ws")

PING = json.dumps({"method": "ping"})


class ContractSocket:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.enabled = settings.ourbit_contract_ws_enabled

    async def run(self) -> None:
        if not self.enabled:
            log.info("contract ws disabled (undocumented on Ourbit; REST ingest active)")
            return
        from app.online.exceptions import OnlineDeniedError
        from app.online.gate import authorize
        from app.online.scope import online_scope

        try:
            with online_scope("market_ws", data_type="ticker", refresh="websocket"):
                authorize()
        except OnlineDeniedError as exc:
            log.info("contract ws skipped (%s)", exc.code)
            return
        try:
            import websockets
        except ImportError:
            log.warning("websockets extra missing")
            return
        url = self.settings.ourbit_contract_ws_url
        backoff = 1.0
        while True:
            try:
                async with websockets.connect(url, ping_interval=None) as ws:
                    backoff = 1.0
                    await ws.send(json.dumps({"method": "sub.tickers", "param": {}}))
                    asyncio.create_task(self._ping(ws))
                    async for raw in ws:
                        _ = raw
            except Exception as exc:
                log.warning("ws reconnect in %.0fs err=%s", backoff, type(exc).__name__)
                await asyncio.sleep(backoff)
                backoff = min(60.0, backoff * 2)

    async def _ping(self, ws) -> None:
        while True:
            await asyncio.sleep(15)
            await ws.send(PING)
