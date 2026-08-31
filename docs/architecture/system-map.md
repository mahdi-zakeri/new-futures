# System Map

> High-level component relationships, data flow, and boundaries.

## Component Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                      Next.js Frontend (:3000)                    │
│  apps/web/ — 25+ pages, WebSocket consumers, cookie auth        │
└─────────────────────┬───────────────────────────────────────────┘
                      │ HTTP + WebSocket
                      ▼
┌─────────────────────────────────────────────────────────────────┐
│                    FastAPI Backend (:8000)                        │
│  apps/api/app/main.py — create_app()                            │
│                                                                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────────┐│
│  │ api/v1   │  │ trading  │  │   ai     │  │ online           ││
│  │ (markets,│  │ (signals,│  │ (runtime,│  │ (gate, policy,   ││
│  │  alerts, │  │  backtest│  │  queue,  │  │  scope)          ││
│  │  watch)  │  │  paper)  │  │  cache)  │  │                  ││
│  └──────────┘  └──────────┘  └──────────┘  └──────────────────┘│
│                                                                  │
│  ┌──────────────────────────────────────────────────────────────┐│
│  │                    Core Modules                              ││
│  │  storage/memory.py (STORE) ←→ storage/persist.py (Redis/CH) ││
│  │  ourbit/rest.py (OurbitClient) ←→ ourbit/signing.py        ││
│  │  workers/ingest.py (IngestWorker)                           ││
│  │  security/auth.py (JWT) + security/deps.py (DI)            ││
│  └──────────────────────────────────────────────────────────────┘│
└───────┬───────────────┬───────────────┬─────────────────────────┘
        │               │               │
        ▼               ▼               ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────────────┐
│  PostgreSQL   │ │    Redis     │ │    ClickHouse         │
│  :5432        │ │    :6379     │ │    :8123              │
│               │ │              │ │                       │
│  signals      │ │ intel:universe│ │ ticker_snapshots     │
│  strategies   │ │ intel:trading │ │ klines               │
│  backtests    │ │ intel:alerts  │ │ (MergeTree/          │
│  ai_* tables  │ │ pubsub:intel  │ │  ReplacingMergeTree) │
│  paper_pos    │ │ (TTL 300s)   │ │ TTL 30-180 days      │
└──────────────┘ └──────────────┘ └──────────────────────┘
        │
        └─────────── reads/writes via asyncpg
                    (non-blocking — app runs without PG)
```

## Data Flow

### Hot Path (every 2s tick)
1. `IngestWorker.cycle()` → Ourbit REST API (tickers)
2. `STORE.put_tickers()` → in-memory update
3. `score_universe()` → compute intel scores
4. `STORE.put_intel()` → update STORE
5. `Persistence.cache_intel()` → write to Redis (`intel:universe`, `intel:alerts`)
6. `Persistence.cache_trading()` → write to Redis (`intel:trading`)
7. WebSocket `_fanout()` → push to connected clients

### Enrichment Path (every 60s)
1. `enrich_klines()` → fetch klines for top N symbols
2. `refresh_activity()` → compute activity scores
3. `refresh_flow()` → compute capital flow
4. `refresh_vol_expansion()` → compute vol expansion signals
5. `cache_trading()` → persist all overlays to Redis

### AI Path (async queue)
1. `on_market_tick()` → `maybe_enqueue_coins()` → `AiQueue`
2. `AiRuntime.run_worker()` → dequeue → `handle_job()`
3. `complete()` → cache check → circuit breaker → budget check → OpenRouter API
4. `store_analysis()` → append to `STORE.ai_analyses`

### Persistence Hydration (every 2s when worker is separate)
1. API reads `intel:universe` and `intel:trading` from Redis
2. Restores `STORE` to match worker state
3. Enables multiple API replicas to serve from shared state

## Process Model

| Process | Startup | Purpose |
|---------|---------|---------|
| `api` | `python -m uvicorn app.main:app` | HTTP + WebSocket server |
| `worker` | `python -m app.worker_main` | Data ingestion + scoring loop |
| `proxy-lan` | `python /fwd.py` | HTTP proxy forwarding to VPN |

## Last Updated

2026-08-26 | @mahdi
