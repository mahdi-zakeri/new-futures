# System architecture

## Phase 1 finding

Repository was **not** empty. Existing stack: FastAPI ingest + in-memory scores + Next.js dark terminal + official-API analysis. This revision adds `/api/v1`, tags/explanations, Redis/CH persist, Prometheus, extra pages, worker process.

## Decision: REST-primary ingest

Official English contract WS HTML is missing. Spot WS is documented. Contract REST `GET /api/v1/contract/ticker` returns the **full universe in one call** (714 symbols live). That beats N×REST. Optional contract WS (`OURBIT_CONTRACT_WS_ENABLED`) only after handshake proof.

## Context

```mermaid
flowchart LR
  User[Trader browser]
  Web[Next.js]
  API[FastAPI]
  W[Ingest worker]
  OB[Ourbit futures REST]
  PG[(Postgres)]
  RD[(Redis)]
  CH[(ClickHouse)]
  User --> Web --> API
  W --> OB
  W --> RD
  W --> CH
  W --> PG
  API --> RD
  API --> PG
```

Browser never opens Ourbit sockets. Fan-out: worker → STORE/Redis → `/ws/markets`.

## Containers

- `web` Next.js rewrite proxy to API
- `api` HTTP + optional in-process ingest if worker not split
- `worker` `python -m app.worker_main`
- `postgres` metadata/alerts/watchlists
- `redis` hot intel JSON
- `clickhouse` ticker snapshots + klines TTL
- `prometheus` profile `obs`

## Why not dump high-frequency books into Postgres

Book/trade firehose belongs in ClickHouse with TTL. Postgres holds scores, alerts, users, config.
