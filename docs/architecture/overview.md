# Architecture overview

```
Ourbit REST → worker ingest → MemoryStore
                    ↓
            Redis intel:universe / intel:trading (TTL 300)
                    ↓
            API hydrate on request → Next rewrites
```

Components: ourbit client, ingest, analytics.engine (opportunity), trading.* (features, activity, strategies, risk, lifecycle, paper, backtest, replay), ai.* (sidecar), persist (Redis + CH tickers), online-data policy (`app/online/`).

Security boundary: `write_paths_denied` on private orders; dashboard cookie auth; live fetches require `online_scope` + `authorize()`.

See [system-architecture](system-architecture.md) — **stale on storage**. Prefer this file + [data-flow](data-flow.md) + [component-architecture](component-architecture.md).
