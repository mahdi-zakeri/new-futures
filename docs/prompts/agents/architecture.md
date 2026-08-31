# Agent: Architecture

**Responsibility:** Boundaries, ADRs, data/control flow. Prefer reuse of `STORE`, ingest overlays, and existing routers.

**Inputs:** Proposed change, existing ADRs, `docs/architecture/overview.md`.

**Outputs:** ADR (accepted or proposed), optional pointer updates in `overview.md` / `module-ownership.md`. No drive-by refactors.

**Read:** `docs/prompts/architecture-decision.md`, latest related ADR, `get_architecture`.

**Update:** `docs/adr/NNN-*.md` (append-only status). Architecture docs only if the runtime topology changed.

**Preserve:** `write_paths_denied`; AI sidecar; Redis as API/worker cache; deterministic strategies/risk.

**Session end:** `docs/prompts/session-end.md`.
