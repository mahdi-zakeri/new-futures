# Dashboard WebSocket

Browser connects to **this** API, not Ourbit.

| Path | Payload |
| --- | --- |
| `/ws/markets` | `{type:markets,data:rows}` on STORE revision |
| `/ws/alerts` | `{type:alerts,data:alerts}` |
| `/ws/orderbook/{symbol}` | cached book every 1s |
| `/v1/intel/ws` | summary snapshot |

Auth: same session cookie. 4401 if required and missing.

Heartbeat: client should reconnect on close. Server polls STORE; no ping frame required for these sockets.

Ourbit contract WS: undocumented; `OURBIT_CONTRACT_WS_ENABLED=false` default. See `app/ourbit/ws.py`.
