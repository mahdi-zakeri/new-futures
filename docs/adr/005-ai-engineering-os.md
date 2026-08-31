# ADR 005: Repository as AI memory (AI-OS)

**Date:** 2026-08-26  
**Status:** Accepted  
**Deciders:** Engineering (this repo)

## Context

Agent sessions were accumulating architecture dumps, re-reading `AGENTS.md`, and calling Codebase Memory with `project="futures"` (the indexed name is `home-mahdi-w-futures`). v1 docs claimed ~200-token `AGENTS.md`; the always-on file is ~2k tokens. Duplicating the same invariants in seven fat rules plus `shared-context.md` plus the OS design doc increases tokens without increasing truth.

## Decision

1. **One fact, one file.** Invariants stay in `AGENTS.md`. Procedures stay in `docs/prompts/`. Maps stay in `docs/knowledge/`. Decisions stay in `docs/adr/` (append-only).
2. **Glob rules constrain edits; they do not retell the system.** Always-on kernel is `.cursor/rules/00-ai-os.mdc` (retrieval + hygiene only).
3. **Graph before files.** Docs are excluded from the index — architecture is a targeted `Read`, not `search_graph`.
4. **Conversations are not a knowledge store.** Session end writes working-memory / ADR / code-map, then the chat is discarded.
5. **One specialist agent file per session** under `docs/prompts/agents/`.

## Consequences

### Positive

- New chats start from git, not from a 40-message transcript
- Wrong graph project name is documented in the kernel
- Token cost scales with task size, not with `docs/` size (228+ markdown files)

### Negative

- Agents that ignore the kernel still dump files
- Always-on `AGENTS.md` remains the largest fixed cost; shrinking it is an ongoing job

### Risks

- Working-memory goes stale if session-end is skipped — treat that as a process bug, not a reason to keep long chats

## Alternatives considered

- **Put the full OS in alwaysApply rules** — rejected; doubles the always-on tax
- **Vector-search the whole docs tree every turn** — rejected; uncontrolled recall, duplicates SSOT
- **One mega-prompt per domain** — rejected; copies invariants and rot

## References

- `docs/architecture/ai-operating-system.md`
- `docs/knowledge/retrieval-protocol.md`
- ADR 003 (AI sidecar), ADR 004 (write paths denied)
