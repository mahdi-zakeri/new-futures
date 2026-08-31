# ADR 002: Data Storage Strategy

> Why Redis for hot data, ClickHouse for historical, PostgreSQL for transactions.

## Status

**Accepted** — 2026-08-05

## Context

Ourbit Intelligence has three distinct data access patterns:
1. **Hot path**: Every 2 seconds, ingest 700+ tickers, score them, push to dashboard. Latency target: <500ms.
2. **Historical analytics**: Query past ticker snapshots for trend analysis, backtesting, performance charts.
3. **Transactional persistence**: Save signals, strategies, backtest results, audit logs. ACID required.

## Decision

| Store | Purpose | Access Pattern |
|-------|---------|----------------|
| **Redis** | Hot data cache + cross-process sync | Read/write every 2s, TTL 300s |
| **ClickHouse** | Historical time-series analytics | Append-only writes, batch reads |
| **PostgreSQL** | Transactional persistence | CRUD for signals, strategies, AI audit |

## Options Considered

### Option 1: PostgreSQL Only
- Single database for everything
- **Pro**: ACID for all data, single connection pool
- **Con**: Too slow for 700-symbol × 2s ticker writes. No columnar compression for analytics.

### Option 2: Redis Only
- All data in Redis
- **Pro**: Fastest reads, pub/sub for cross-process
- **Con**: No persistence guarantee (except RDB/AOF). No SQL analytics. Memory-expensive for historical data.

### Option 3: Redis + ClickHouse + PostgreSQL (chosen)
- Each store handles what it's best at
- **Pro**: Optimal performance per access pattern
- **Con**: Three databases to maintain. Data flows between them.

## Tradeoffs

| Factor | Redis | ClickHouse | PostgreSQL |
|--------|-------|------------|------------|
| Write speed | 100K+ ops/s | 1M+ rows/s | 1K ops/s |
| Read latency | <1ms | 10-100ms (columnar) | 1-10ms |
| Persistence | Optional (RDB/AOF) | Disk-based | Full ACID |
| Query language | Key/commands | SQL (columnar) | SQL (row-based) |
| Memory cost | High | Low (compressed) | Medium |
|适合场景 | Cache, pub/sub | Analytics, aggregation | Transactions, audit |

## Consequences

1. **Redis is the source of truth for live data** — When ingest runs in worker, API reads from Redis via `hydrate_store()` (`apps/api/app/storage/persist.py:138-193`).
2. **ClickHouse is optional** — Disabled by default (`clickhouse_enabled=false`). Ticker snapshots inserted only when enabled. Schema at `infra/clickhouse/init.sql`.
3. **PostgreSQL is non-blocking** — App starts without PG. Signals, strategies, backtests written to PG but read from STORE+Redis in hot path.
4. **Redis TTL prevents stale data** — `intel:universe` and `intel:trading` expire after 300s. If worker dies, API eventually returns empty data rather than stale data.
5. **Hydrate loop bridges worker → API** — When worker runs as separate process, API polls Redis every 2s to rebuild STORE.

## Data Flow

```
IngestWorker → STORE (memory) → Persistence → Redis (cache)
                                                    ↓
                                              API hydrate_store()
                                                    ↓
                                               STORE (memory)
                                                    ↓
                                              HTTP Response
ClickHouse ← Persistence.insert_tickers() (append-only)
PostgreSQL ← Direct writes for signals, backtests, AI audit
```

## References

- Redis key schema: `docs/architecture/data-contracts.md`
- ClickHouse schema: `infra/clickhouse/init.sql`
- PostgreSQL schema: `infra/postgres/init.sql`
- Persistence layer: `apps/api/app/storage/persist.py`
- Memory store: `apps/api/app/storage/memory.py`

## Last Updated

2026-08-26 | @mahdi
