# Strategy versioning

**Status:** PARTIALLY_IMPLEMENTED.

- Catalog `version` strings (e.g. `v1.2`, `continuation:v1.0`) and `STRATEGY_CATALOG_VERSION`.
- Backtest result stores `strategyId`, `strategyVersion`, `feature`/`risk`/`lifecycle` versions.
- Postgres `strategies` / `strategy_versions` — **no runtime INSERT**.
- Custom strategies: last-write in memory, no immutable snapshot table.
- Workflow DRAFT → TESTING → VALIDATED → PRODUCTION → DEPRECATED: **MISSING**.

A backtest is reproducible only if the in-process catalog and config JSON still match. After a code change to `evaluate()`, old backtest rows are not automatically invalidated.
