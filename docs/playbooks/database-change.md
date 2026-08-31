# Playbook: Database Schema Changes

> Step-by-step for modifying PostgreSQL or ClickHouse schemas.

## Prerequisites

- Change is clearly defined (what tables, what columns)
- Migration strategy decided (apply before deploy, or with deploy)
- Impact on `docs/architecture/data-contracts.md` assessed

## PostgreSQL Changes

### 1. Modify Init SQL
**File**: `infra/postgres/init.sql`

Add or modify table definitions:
```sql
CREATE TABLE IF NOT EXISTS new_table (
  id TEXT PRIMARY KEY,
  symbol TEXT NOT NULL,
  data JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

**Rules**:
- Always use `CREATE TABLE IF NOT EXISTS` for idempotency
- Always include `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
- Use `TEXT` for IDs (not UUID — simpler, no generation needed)
- Use `JSONB` for flexible payloads
- Use `TIMESTAMPTZ` for all timestamps (never `TIMESTAMP`)

### 2. Update Persistence Layer
**File**: `apps/api/app/storage/persist.py`

Add insert/read methods:
```python
async def save_new_table(self, row: dict[str, Any]) -> None:
    if not self.pg:
        return
    await self.pg.execute(
        "INSERT INTO new_table (id, symbol, data) VALUES ($1, $2, $3) "
        "ON CONFLICT (id) DO UPDATE SET data = $3",
        row["id"], row["symbol"], orjson.dumps(row["data"])
    )
```

**Rules**:
- Always check `if not self.pg: return` — app runs without PG
- Use parameterized queries (never string interpolation)
- Use `ON CONFLICT ... DO UPDATE` for upserts
- Wrap in try/except — PG failures must not crash the app

### 3. Update Data Contracts
**File**: `docs/architecture/data-contracts.md`

Add table to the PostgreSQL section with columns and purpose.

### 4. Handle in MemoryStore (if needed)
**File**: `apps/api/app/storage/memory.py`

If the data needs to be in the hot path, add attribute and hydrate logic.

## ClickHouse Changes

### 1. Modify Init SQL
**File**: `infra/clickhouse/init.sql`

```sql
CREATE TABLE IF NOT EXISTS ourbit.new_table
(
    ts DateTime64(3),
    symbol LowCardinality(String),
    value Float64
)
ENGINE = MergeTree
PARTITION BY toDate(ts)
ORDER BY (symbol, ts)
TTL toDate(ts) + INTERVAL 30 DAY;
```

**Rules**:
- Always use `CREATE TABLE IF NOT EXISTS`
- Always include TTL (prevent unbounded growth)
- Use `LowCardinality(String)` for repeated string values
- Use `MergeTree` for append-only, `ReplacingMergeTree` for dedup
- Partition by date for efficient pruning

### 2. Update Persistence Layer
**File**: `apps/api/app/storage/persist.py`

Add insert method:
```python
def insert_new_table(self, rows: list[dict[str, Any]], ts_ms: int) -> None:
    if not self.ch or not rows:
        return
    try:
        payload = [[ts_ms / 1000, r["symbol"], float(r["value"])] for r in rows]
        self.ch.insert(
            "ourbit.new_table",
            payload,
            column_names=["ts", "symbol", "value"],
        )
    except Exception as exc:
        log.debug("ch new_table skip %s", type(exc).__name__)
```

**Rules**:
- Always check `if not self.ch: return` — CH is optional
- Always wrap in try/except — CH failures must not crash the app
- Use `log.debug()` not `log.error()` — CH is supplementary

### 3. Update Data Contracts
**File**: `docs/architecture/data-contracts.md`

Add table to the ClickHouse section with columns and engine details.

## Deployment Steps

1. Update `infra/postgres/init.sql` and/or `infra/clickhouse/init.sql`
2. For existing deployments: run migration manually or restart containers
3. New deployments: schemas apply automatically on container start

```bash
# Apply PostgreSQL changes to running instance
docker compose exec postgres psql -U ourbit -d ourbit -f /docker-entrypoint-initdb.d/init.sql

# Verify ClickHouse table
docker compose exec clickhouse clickhouse-client -d ourbit -q "SHOW TABLES"
```

## Verification

```bash
# Test persistence layer
cd apps/api && pytest tests/ -v

# Verify schema applied
docker compose exec postgres psql -U ourbit -d ourbit -c "\dt"
```

## Last Updated

2026-08-26 | @mahdi
