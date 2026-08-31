# Prompt: Database Migration

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Create or modify database schemas across PostgreSQL, Redis, or ClickHouse for the Ourbit Intelligence project.

## Instructions

### PostgreSQL
1. Schema bootstrap lives at `infra/postgres/init.sql`
2. Tables: `contracts`, `scores`, `alerts`, `users`, `audit`
3. Access via raw SQL through `asyncpg` — no ORM
4. Connection string: `database_url` in `Settings` (`postgresql+asyncpg://ourbit:ourbit@localhost:5432/ourbit`)
5. For new tables, add the `CREATE TABLE` to `infra/postgres/init.sql` and add a migration note in `docs/data/`
6. Add any new query functions to `storage/persist.py` or a new `storage/postgres.py` if the file grows large

### ClickHouse
1. Schema bootstrap lives at `infra/clickhouse/init.sql`
2. Tables: `ourbit.klines`, `ourbit.ticker_snapshots`
3. Access via `clickhouse_connect` client in `Persistence`
4. For new tables, add `CREATE TABLE` to `infra/clickhouse/init.sql`
5. Guard with `settings.clickhouse_enabled` — ClickHouse is optional

### Redis
1. Key patterns documented in `docs/data/redis-schema.md` (if it exists)
2. Keys: `intel:universe`, `intel:alerts`, `intel:trading`, `ticker:{symbol}`
3. All values are `orjson.dumps()` serialized, with 300s TTL
4. Pub/Sub channel: `intel` — publishes `"updated"` on write
5. Changes to Redis keys require updating both `persist.py` (write) and `memory.py` (hydrate)

## Schema Design Rules
- Use `BIGSERIAL` for PostgreSQL primary keys
- Add `created_at` / `updated_at` columns with `DEFAULT NOW()`
- Index columns used in `WHERE` clauses and `JOIN` conditions
- Keep ClickHouse tables append-only (MergeTree family)
- Use `Nullable()` only when the column genuinely may be absent

## Constraints
- Never drop tables without documenting the migration path
- Never add NOT NULL columns to existing tables without a default
- Keep schema compatible with `MEMORY_STORE=true` mode (in-memory dicts)
- Document Redis key changes in both `persist.py` and the hydration path

## Anti-Patterns
- Using ORM migrations (Alembic) when the project uses raw SQL
- Adding foreign key constraints to ClickHouse
- Storing large JSON blobs in PostgreSQL columns (use JSONB sparingly)
- Creating Redis keys without TTL
- Adding ClickHouse-specific features without guarding with `clickhouse_enabled`
