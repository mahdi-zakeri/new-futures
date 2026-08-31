# Prompt: Debugging Backend Issues

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Diagnose and fix a backend issue in the Ourbit Intelligence project.

## Instructions

1. **Reproduce** — Identify the failing path:
   - Which endpoint/worker/function is affected?
   - What input triggers the issue?
   - Is it reproducible in `MEMORY_STORE=true` mode?

2. **Check the data pipeline** — Most issues trace to the ingest → score → cache flow:
   - `IngestWorker.cycle()` → `STORE.put_*()` → `persist.cache_*()`
   - Redis hydration: `persist.hydrate_store()` → `STORE`
   - Frontend reads from `STORE` via API routes

3. **Common failure modes**:
   - **Ourbit API errors**: `OurbitHttpError` (status 429, 5xx), `OurbitDeniedError` (blocked paths)
   - **Online policy**: `OnlineDeniedError` — check `online/data_policy` settings
   - **Redis connection**: `Persistence.__init__` logs warning, continues without cache
   - **ClickHouse connection**: optional, guarded by `clickhouse_enabled`
   - **Stale data**: `DATA_FRESHNESS_S` gauge, check `ticker_poll_seconds`
   - **Auth failures**: cookie expired, `session_secret` mismatch

4. **Debugging tools**:
   - Check `/health` and `/health/ready` for universe/scored counts
   - Check `/metrics` for Prometheus counters (errors, latency)
   - Check Redis keys directly: `intel:universe`, `intel:trading`
   - Check `STORE` state: `STORE.snapshot()` returns current state
   - Check logs: `logging.getLogger("ourbit.*")` namespaces

5. **Log analysis** — Key loggers:
   - `ourbit.api` — FastAPI startup, auth
   - `ourbit.worker` — IngestWorker cycle timing and errors
   - `ourbit.persist` — Redis/ClickHouse connection and writes
   - `ourbit.routes` — API endpoint errors
   - `ourbit.metrics` — metric emission

6. **Fix strategy**:
   - Identify the root cause in the call chain
   - Fix the specific error handling, not the symptom
   - Add logging/metrics for the failure mode if it wasn't visible before
   - Test with `MEMORY_STORE=true` to rule out Redis issues
   - Test with `run_ingest_in_api=true` to rule out worker isolation issues

## Constraints
- Never log API keys or secrets (use `mask_key()` from `ourbit/rest.py`)
- Never bypass `write_paths_denied` to debug exchange connectivity
- Preserve all existing metrics when fixing — don't remove instrumentation

## Anti-Patterns
- Adding `try/except Exception: pass` to suppress errors
- Modifying `write_paths_denied` to test write operations
- Disabling auth (`dashboard_auth_required=false`) in production
- Hardcoding test values in production code paths
