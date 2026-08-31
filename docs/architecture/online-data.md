# Online data policy

**Status:** IMPLEMENTED. Package `app/online/`.

Live HTTP/WebSocket/RSS/OpenRouter calls must pass `authorize()` under `online_scope(feature=...)`. Unscoped production calls are denied. Feature enabled does **not** grant online data.

```
Feature enabled  ≠  Online allowed  ≠  Online required
```

Denied fetches must use STORE / Redis / recorded bars. Ingest skips; chart APIs return cache or 503.

## Modes

| Mode | Behavior |
|------|----------|
| `offline` | Master off. No feature fetches. |
| `cached` | No live fetches. Hydrate Redis/STORE only. |
| `selective` | Only `ONLINE_DATA_FEATURES` / overlay `selective` list. |
| `full` | Registry defaults (`default_online`). Activity/flow stay offline (compute-only). |

Env: `ONLINE_DATA_ENABLED`, `ONLINE_DATA_MODE`, symbols, types, sources, min interval, hourly/daily request and byte budgets (0 = unlimited).

Runtime overlay: `PATCH /api/v1/online-data` → `STORE.online_overlay` (in-memory).

## Hierarchy (first deny wins)

1. Global enabled / mode  
2. Feature online flag  
3. Source  
4. Data type  
5. Symbol whitelist/blacklist (whitelist forbids universe ticker dump)  
6. Timeframe  
7. Min interval throttle  
8. Budget — stop, do not continue silently  

## New features

Add a row to `app/online/registry.py`. Wrap every live call:

```python
with online_scope("my_feature", source="ourbit", data_type="candles", symbol=sym):
    await client.kline(sym, iv)
```

Do not call `httpx` or `OurbitClient` outside a scope.

UI: `/online`. Metrics: `online_requests_allowed_total`, `online_requests_denied_total`, `online_bytes_total`.
