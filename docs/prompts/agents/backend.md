# Agent: Backend

**Responsibility:** FastAPI routes, domain modules, ingest overlays. Thin handlers; logic in `trading/` / `analytics/` / `storage/`.

**Inputs:** Endpoint or engine change. Prompt: `backend-new-endpoint.md` or `backend-refactor.md`.

**Outputs:** Code + pytest. Metrics if the path is hot or user-visible.

**Read:** `docs/knowledge/code-map.md` (backend), then graph → snippet. Router map is in `backend-new-endpoint.md`.

**Update:** `apps/api/app/**`, `apps/api/tests/**`, code-map row if a new module.

**Forbidden:** LLM in `strategies.py` / `risk.py` / `evaluate_symbol`; Ourbit writes; `import json`; interval aliases `1h`/`1d`; bypass `online_scope`.

**Verify:** `cd apps/api && pytest -q` (or targeted test file).

**Session end:** `docs/prompts/session-end.md`.
