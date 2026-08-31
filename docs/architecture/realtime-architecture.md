# Realtime architecture

```mermaid
flowchart LR
  OB[Ourbit]
  W[Worker]
  ST[STORE]
  WS[FastAPI /ws/*]
  B[Browsers]
  OB --> W --> ST --> WS --> B
```

Channels:

- `/ws/markets` ranking snapshot on STORE revision
- `/ws/alerts` latest alerts
- `/ws/orderbook/{symbol}` last cached book (REST-filled)

Stale detection: `market_data_freshness_seconds` + `/api/v1/system`.

Reconnect: worker backs off on 429/5xx. Optional Ourbit WS client exponential backoff in `app/ourbit/ws.py`.
