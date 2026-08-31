# Architecture

> **DEPRECATED as SSOT (August 2026).** Redis key layout and Postgres persist claims are stale. Use [architecture/overview.md](architecture/overview.md), [data/data-model.md](data/data-model.md), [data/redis-schema.md](data/redis-schema.md) (still incomplete on activity/AI), and [docs/README.md](README.md).

Ourbit Trading Intelligence Dashboard. Public market monitor first. Private account intelligence optional and read-only.

## Runtime topology

```
Browser (Next.js)
    |
    | HTTPS + httpOnly session cookie
    v
FastAPI (apps/api)
    |-- Market Service     -> Ourbit public REST (+ optional WS)
    |-- Analytics Service  -> Feature Engine
    |-- Account Service    -> Ourbit private REST (read-only)
    |
    +-- PostgreSQL  contracts, scores, alerts, users, audit
    +-- Redis       hot ticker/score cache, rate-limit, pub/sub
    +-- ClickHouse  klines, ticker snapshots, trades, funding
```

Browser never calls Ourbit. Secrets never leave the API process.

## Processes

| Process | Role |
| --- | --- |
| `api` | HTTP + dashboard WebSocket gateway |
| `worker` | ingest loop + score loop |
| `web` | Next.js UI |

Same image for `api` and `worker` (`APP_ROLE=api|worker`).

## Data flow

1. Worker `GET /api/v1/contract/ticker` (all symbols).
2. Normalize → Redis `ticker:{symbol}` + ClickHouse `ticker_snapshots`.
3. Feature engine scores universe from ticker + cached klines/depth/deals.
4. Persist scores Postgres + Redis `intel:universe`.
5. Alerts if thresholds fire (vol z, multi-horizon persistence, funding cap, etc.).
6. UI polls `/v1/intel/rankings` and `/v1/intel/alerts`; optional SSE `/v1/intel/stream`.

Heavy paths (klines, depth, deals) only for: top-N by opportunity, currently alerting names, and user-opened symbols.

## Modules

- `app/ourbit` — HTTP, signing, hard-deny writes, backoff
- `app/analytics` — scores, regime, explanations (pure functions)
- `app/workers` — scheduling, fan-out, budgeted concurrency
- `app/api` — auth, intel, market, account
- `app/storage` — PG / Redis / CH with memory fallback for tests

## Failure modes

- Ourbit 429: honor Retry-After, token-bucket pause
- Ourbit 5xx: unknown; retry GET market; never assume private write (we issue none)
- CH down: scores still compute from Redis; history queries degrade
- PG down: API read-only from Redis until recovery
- Missing klines: ticker-only features, `coverage` flag on the payload
