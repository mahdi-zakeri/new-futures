# Prompt library

Reusable task prompts. **Do not duplicate** `shared-context.md` into other files — reference it.

## Composition

```
docs/prompts/shared-context.md     # facts (once)
+ docs/prompts/agents/{role}.md    # who you are this session
+ docs/prompts/{task}.md           # how to do this kind of work
+ docs/prompts/session-end.md      # how to leave memory in the repo
```

Paste **only the task prompt** into a new chat if `AGENTS.md` + `00-ai-os.mdc` are already loaded. Shared context is for humans and for agents that skipped the kernel.

## Index

| File | Use |
|------|-----|
| `shared-context.md` | Canonical facts (paths, DBs, invariants) |
| `session-end.md` | Close a session |
| `agents/` | Role contracts |
| `backend-new-endpoint.md` | New FastAPI route |
| `backend-new-worker.md` | Ingest/overlay work |
| `backend-refactor.md` | Incremental refactor |
| `database-migration.md` | PG / Redis / CH |
| `frontend-new-page.md` | App Router page |
| `frontend-new-component.md` | Shared UI |
| *(UI contract)* | `docs/product/design/DESIGN_SYSTEM.md` — required for any new web UI |
| `monitoring-setup.md` | Metrics / alerts |
| `debugging-backend.md` | API / worker incidents |
| `debugging-frontend.md` | UI / data wiring |
| `performance-optimization.md` | Latency / allocations |
| `architecture-decision.md` | ADR |
| `documentation-update.md` | Docs only |
| `code-review.md` | Review a diff |
| `test-writing.md` | pytest |

## Rules

- A prompt is a procedure, not a second architecture doc.
- If a fact changes, edit `shared-context.md` only.
- Max ~80 lines per specialized prompt. If it grows, split or link a playbook.
