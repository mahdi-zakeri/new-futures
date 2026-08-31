# Prompt: Backend Refactor

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Refactor backend code in the Ourbit Intelligence project while preserving all existing behavior.

## Instructions

1. **Identify the target** — Locate the code to refactor using the module map in `shared-context.md`. Common refactor targets:
   - `analytics/engine.py` — scoring logic
   - `trading/strategies.py` — strategy evaluation
   - `trading/risk.py` — risk validation
   - `workers/ingest.py` — data pipeline
   - `api/v1.py` — route handlers growing too large

2. **Preserve invariants** — Before refactoring, identify:
   - Which `STORE` fields are read/written
   - Which Redis keys are affected
   - Which Prometheus metrics are emitted
   - Which `online_scope()` calls exist
   - Auth requirements (`require_user`)

3. **Refactoring strategies**:
   - Extract functions from large methods
   - Move business logic from route handlers to domain modules
   - Replace duplicate code with shared utilities
   - Split large files into focused modules
   - Replace dicts with dataclasses/Pydantic models where types are unclear

4. **Module boundaries**:
   - `trading/` — signal generation, risk, strategies, paper
   - `analytics/` — scoring engine, alerts
   - `ai/` — LLM integration (isolated from trading logic)
   - `news/` — RSS fetch, sentiment, entity extraction
   - `online/` — data policy, gating
   - `ourbit/` — exchange client only
   - `storage/` — persistence layer
   - `security/` — auth, dependencies

5. **Update imports** — After moving code, update all import paths. Check `main.py`, `worker_main.py`, and test files.

6. **Run checks** — Verify with `python -m py_compile apps/api/app/{module}.py` and run any existing tests.

## Constraints
- **Never** add LLM calls to `trading/strategies.py`, `trading/risk.py`, or `analytics/engine.py`
- **Never** change the `STORE` public API without updating `storage/persist.py` hydration
- **Never** remove Prometheus metrics — you can rename or restructure them
- Keep `write_paths_denied` intact in `config.py`
- Preserve the `OnlineDeniedError` → HTTP 503 mapping

## Anti-Patterns
- Refactoring without understanding the data flow through `STORE` → Redis → frontend
- Breaking the `IngestWorker.cycle()` → `STORE.put_*()` → `persist.cache_*()` pipeline
- Introducing heavy dependencies (SQLAlchemy, ORMs) when raw asyncpg is used
- Changing function signatures that are called from multiple modules
