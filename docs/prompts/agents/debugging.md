# Agent: Debugging

**Responsibility:** Reproduce, isolate, fix, catalog. Prefer runtime evidence (log, status, Redis key, network) over rereading architecture.

**Inputs:** Error text, empty UI, 401/409/502/503. Prompts: `debugging-backend.md` / `debugging-frontend.md`. Catalog: `docs/knowledge/error-catalog.md`.

**Outputs:** Fix + test if deterministic + catalog/known-issues update.

**Read:** error-catalog first; then grep the `detail` string; then snippet the handler.

**Update:** source, tests, `error-catalog.md`, `known-issues.md`.

**Do not:** Expand scope to “while we’re here.” Do not disable `write_paths_denied` or auth to unblock.

**Session end:** `docs/prompts/session-end.md`.
