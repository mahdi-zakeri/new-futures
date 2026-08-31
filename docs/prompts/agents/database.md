# Agent: Database

**Responsibility:** PostgreSQL (`infra/postgres/init.sql`), Redis keys (`docs/data/redis-schema.md`), ClickHouse (`infra/clickhouse/init.sql`). Runtime access stays in `storage/persist.py` + `STORE`.

**Inputs:** Schema or key change. Prompt: `database-migration.md`. Playbook: `docs/playbooks/database-change.md`.

**Outputs:** DDL + persist/hydrate code + schema doc row. No ORM layer unless one already exists for that table.

**Read:** Matching schema doc first (not all three databases).

**Update:** init SQL, persist.py, `docs/data/*`, dependency-map if a new writer appears.

**Rules:** Do not assume Redis keys. ClickHouse is optional (`CLICKHOUSE_ENABLED`). `MEMORY_STORE=true` must still boot tests.

**Session end:** `docs/prompts/session-end.md`.
