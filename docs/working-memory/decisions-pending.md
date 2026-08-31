# Decisions Pending

> Architecture decisions not yet made. Each entry blocks future work.

## D-001: Historical Data Retention Policy

**Question**: How long should ClickHouse retain ticker snapshots and klines?

**Options considered**:
1. 30-day TTL for tickers, 180-day for klines (current in `infra/clickhouse/init.sql:19,36`)
2. 7-day tickers, 365-day klines (cheaper storage, longer trend analysis)
3. Tiered: hot (7d) → warm (90d) → cold (S3 export)

**Tradeoffs**:
- Option 1 is current default. Balances storage vs utility.
- Option 2 reduces storage 75% but limits micro-structure analysis.
- Option 3 is most flexible but adds infrastructure complexity.

**Deadline**: Before enabling ClickHouse in production
**Owner**: @mahdi
**Status**: deferred

## D-002: Frontend State Management

**Question**: Should the Next.js frontend move from client-side fetch + local state to a proper state management library?

**Options considered**:
1. Keep current pattern: `fetch()` in `useEffect` + `useState` (current)
2. Add SWR/React Query for deduplication and caching
3. Zustand for global state

**Tradeoffs**:
- Current pattern is simple but leads to waterfalls and stale data.
- SWR adds ~4KB but solves dedup, retry, and cache automatically.
- Zustand adds complexity and is overkill for this read-heavy dashboard.

**Deadline**: Before adding more real-time pages
**Owner**: @mahdi
**Status**: leaning toward SWR

## D-003: ClickHouse Materialized Views

**Question**: Should we add materialized views in ClickHouse for pre-aggregated analytics?

**Options considered**:
1. No materialized views — query raw tables directly
2. Add hourly aggregation materialized views
3. Add both hourly and daily aggregation views

**Tradeoffs**:
- MVs reduce query latency significantly for dashboards.
- MVs add write amplification and schema management overhead.
- Current dashboard doesn't need sub-second historical queries yet.

**Deadline**: When ClickHouse is enabled and dashboard needs historical analytics
**Owner**: @mahdi
**Status**: deferred

## D-004: Deployment Architecture

**Question**: Should the VPS deployment use Docker Compose or migrate to something like Kubernetes?

**Options considered**:
1. Docker Compose with VPS profile (`docker-compose.vps.yml`)
2. Docker Swarm
3. Kubernetes

**Tradeoffs**:
- Compose is simplest, already works, fits single-VPS topology.
- Swarm adds clustering but minimal operational benefit for single node.
- Kubernetes is overkill for this deployment scale.

**Deadline**: Not urgent — Compose works for current scale
**Owner**: @mahdi
**Status**: leaning toward Compose with VPS profile

## Last Updated

2026-08-26 | @mahdi
