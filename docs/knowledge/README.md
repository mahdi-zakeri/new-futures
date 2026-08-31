# Knowledge Management Index

> Central index for all project knowledge sources. Each entry lists the file, its purpose, and how often it should be updated.

## Active Knowledge Sources

| File | Purpose | Update Frequency | Owner |
|------|---------|-----------------|-------|
| `docs/knowledge/code-map.md` | Module responsibilities, entry points, and key functions | On every new module or significant refactor | Any agent |
| `docs/knowledge/dependency-map.md` | What imports what, data flow between modules | On every new cross-module dependency | Any agent |
| `docs/knowledge/terminology.md` | Business term → code location mapping | On every new domain concept or renamed entity | Any agent |
| `docs/knowledge/error-catalog.md` | All error codes, messages, causes, and fixes | On every new error or changed error behavior | Any agent |
| `docs/knowledge/retrieval-protocol.md` | Graph-first discovery; project name; task → first file | When MCP project name or exclusion rules change | Tech Lead |

## Reference Documents (not updated by agents)

| File | Purpose |
|------|---------|
| `docs/architecture/overview.md` | System architecture, runtime topology |
| `docs/architecture/system-architecture.md` | Detailed component interaction |
| `docs/architecture/deployment.md` | Docker, VPS deployment |
| `docs/data/data-model.md` | Canonical data model |
| `docs/data/redis-schema.md` | Redis key layout |
| `docs/data/clickhouse-schema.md` | ClickHouse table definitions |
| `docs/api/backend-api.md` | API endpoint contracts |
| `docs/api/market.md` | Market data endpoints |
| `docs/strategy/overview.md` | Strategy parameter catalog |
| `docs/strategy/strategy-parameters.md` | Detailed parameter documentation |

## Legacy Documents (kept for reference, may be stale)

| File | Known Staleness |
|------|----------------|
| `docs/architecture.md` | Claims Postgres score persist; deprecated as SSOT |
| `docs/scoring.md` | Weights don't match `app/analytics/engine.py` |
| `docs/data/clickhouse-schema.md` | Worker doesn't insert klines yet |
| `docs/data/redis-schema.md` | Omits activity/AI fields in `intel:trading` |

## Update Protocol

When a working-memory file becomes stale:

1. **Detect** — An agent notices a discrepancy between code and docs during a task.
2. **Update** — Edit the relevant section in the working-memory file. Keep the format consistent.
3. **Mark timestamp** — Add `<!-- Updated: YYYY-MM-DD -->` at the top of the changed section.
4. **Do not rewrite the whole file** unless the entire document is outdated.

## Creating New Knowledge Sources

If you need a new knowledge source:

1. Check that no existing file covers the topic.
2. Create it in `docs/knowledge/`.
3. Add it to the table above with purpose and update frequency.
4. Reference it in `AGENTS.md` under the relevant task area in the Working Memory table.
