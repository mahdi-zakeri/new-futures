<!-- Updated: 2026-08-29 -->

# Decisions — index, not a parallel log

**This file intentionally does not restate decisions.** The project already has a canonical, append-only decision log at [`docs/adr/`](../adr/), and [ADR 005](../adr/005-ai-engineering-os.md) explicitly decided against duplicating the same facts across multiple AI-facing documents ("one fact, one file... increases tokens without increasing truth"). When you're about to record a new architectural decision, write a new ADR under `docs/adr/` using [`docs/adr/000-template.md`](../adr/000-template.md) — do not add it here.

This file exists only to answer, for an agent that lands on `docs/ai/` first: *where are the real decisions, and what has been proposed here that is explicitly NOT yet a decision.*

## Existing decisions (canonical — see `docs/adr/` for full text)

| ADR | Decision | Status |
|---|---|---|
| [001](../adr/001-architecture-decisions.md) | FastAPI over Django/Flask for the backend | Accepted, 2026-08-01 |
| [002](../adr/002-data-storage-strategy.md) | Redis (hot cache) + ClickHouse (historical analytics) + PostgreSQL (transactional) split | Accepted, 2026-08-05 |
| [003](../adr/003-ai-sidecar-pattern.md) | AI (LangChain/OpenRouter) runs as an async sidecar, never in the scoring/signal/risk path | Accepted, 2026-08-10 |
| [004](../adr/004-write-paths-denied.md) | All Ourbit order/position-write endpoints hard-blocked at the adapter layer | Accepted, 2026-08-15 |
| [005](../adr/005-ai-engineering-os.md) | Repo-as-memory: invariants in `AGENTS.md`, decisions in `docs/adr/`, maps in `docs/knowledge/` — don't duplicate | Accepted, 2026-08-26 |

## What this documentation pass did NOT decide

Everything introduced in [`PROJECT_BRAIN.md`](PROJECT_BRAIN.md) — the "Trading Data Decision Maker" framing, the six-category opportunity taxonomy, the data-lifecycle/on-demand-acquisition model, the cost/value measurement framework, the future-feature contract — is marked `[WORKING MODEL]` or `[HYPOTHESIS]` there, not `[DECISION]`. None of it should be treated as approved architecture. If and when any of it is actually decided, it gets its own ADR under `docs/adr/`, following the existing numbering (next would be `006-...`), and this table gets one more row.

## Format for a new ADR

Use the project's existing template ([`docs/adr/000-template.md`](../adr/000-template.md)), not a different format — do not introduce a second decision-record schema into this repo.
