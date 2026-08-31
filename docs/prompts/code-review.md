# Prompt: Code Review

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Review code changes in the Ourbit Intelligence project for correctness, security, and adherence to project conventions.

## Instructions

1. **Review checklist** — For every change, verify:

   **Safety**
   - [ ] `write_paths_denied` is not bypassed or weakened
   - [ ] No Ourbit private order endpoints are called (submit, cancel, leverage, etc.)
   - [ ] Exchange client usage is read-only
   - [ ] No secrets or API keys are logged or committed

   **Architecture**
   - [ ] No LLM calls in `trading/strategies.py`, `trading/risk.py`, or `analytics/engine.py`
   - [ ] AI code stays in `ai/` directory — never leaks into trading path
   - [ ] Data flows through `STORE` → `persist` → Redis correctly
   - [ ] `online_scope()` wraps all Ourbit API calls

   **Code quality**
   - [ ] Python: `from __future__ import annotations`, type hints, `orjson` not `json`
   - [ ] TypeScript: proper types, no `any`, use `lib/api.ts` for API calls
   - [ ] Error handling: specific exceptions, no bare `except:`
   - [ ] Logging: uses `logging.getLogger("ourbit.*")`, no `print()`

   **Frontend**
   - [ ] Pages use App Router (`app/*/page.tsx`)
   - [ ] API calls go through `api<T>()` from `lib/api.ts`
   - [ ] No direct exchange API calls from browser
   - [ ] Vanilla CSS only — no new UI libraries
   - [ ] Nav updated in `layout.tsx` for new pages

   **Performance**
   - [ ] No N+1 queries or API calls in loops
   - [ ] Redis writes batched, not per-symbol
   - [ ] No blocking calls in async code
   - [ ] No high-cardinality Prometheus labels

   **Data integrity**
   - [ ] New Redis keys have TTL
   - [ ] ClickHouse writes guarded by `clickhouse_enabled`
   - [ ] `hydrate_store()` reads are consistent with `cache_*()` writes

2. **Review process**:
   - Read the changed files in context (before and after)
   - Trace the call chain to understand impact
   - Check `storage/memory.py` for STORE field changes
   - Verify `storage/persist.py` hydration is updated if STORE schema changed
   - Check `main.py` lifespan for new worker startup/cleanup

3. **Severity levels**:
   - **Critical**: Safety boundary violation, data loss risk, security issue
   - **High**: Incorrect behavior, missing error handling, performance regression
   - **Medium**: Style violation, missing types, incomplete documentation
   - **Low**: Suggestions, naming, minor improvements

## Constraints
- Be specific — cite file paths and line numbers
- Suggest fixes, not just problems
- Distinguish between blocking issues and nice-to-haves
- Preserve all existing Prometheus metrics
