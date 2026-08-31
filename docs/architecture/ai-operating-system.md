# AI Engineering Operating System (AI-OS)

> Version 2.0 | 2026-08-26 | ADR 005  
> This file is the **spec**. Agents do not load it for product tasks.

This is not a generic “AI coding” guide. It is the operating system for **this** monorepo: FastAPI + Next.js + Redis/PG/optional ClickHouse, read-only Ourbit adapter, deterministic trading path, optional LLM sidecar.

The prompt’s extra stack (Django, Kafka, Elasticsearch, Kubernetes, Shadcn, TanStack) is **out of scope** until it exists in git. Do not generate those layers in prompts.

## 1. Problem v1 did not solve

v1 created rules, prompts, working-memory, ADRs, and playbooks — then **duplicated** invariants across `AGENTS.md`, glob `.mdc` files, `shared-context.md`, and this document. It also:

- Claimed `AGENTS.md` ≈ 200 tokens (it is ~2k, always injected)
- Instructed `project="futures"` (indexed name is `home-mahdi-w-futures`)
- Had no always-on **retrieval kernel**, so chats without matching globs had no protocol except a long AGENTS file

v2 rule: **one fact, one file.** Procedures point; they do not copy.

## 2. Knowledge hierarchy (why each layer)

```
User prompt
    → Cursor glob rules (constraints for files you touch)
    → AGENTS.md (always-on index + invariants)     ~2k tokens, once
    → 00-ai-os.mdc (retrieval + chat hygiene)        ~300 tokens, once
    → One working-memory / knowledge file            ~200–600
    → Codebase Memory graph (code only; docs excluded)
    → Architecture / ADR (only if topology or a decision)
    → Symbol snippet or offset Read
    → StrReplace
    → session-end.md → git
```

| Layer | Exists because | Tradeoff |
|-------|----------------|----------|
| Glob `.mdc` | Patterns belong next to the files they govern | Too fat = tax on every Python/TS edit |
| `AGENTS.md` | Cursor always-applies it; best place for invariants + index | Largest fixed cost — keep it an index |
| Working memory | Sprint truth without re-deriving from git log | Rots if session-end is skipped |
| Knowledge maps | Cheap orientation (`code-map` vs opening 80 py files) | Must update when modules appear |
| ADR | Decisions survive chats; never revise, supersede | People dump design into chat instead |
| Playbooks | Multi-step procedures with checklists | Duplicate of prompts if both grow |
| Prompts | Task procedures, composable | Must not restate invariants |
| Graph | Code discovery independent of repo size | Docs/SQL/MD not indexed here |
| Conversation | Task scratchpad | Disposable; never SSOT |

## 3. Cursor rules

### Always-on (kernel)

| File | Responsibility | Why not more |
|------|----------------|--------------|
| `00-ai-os.mdc` | Retrieval order, fact table, session/agent pointers | Longer kernel duplicates AGENTS.md |

### Glob (loaded when matching files are in play)

| File | Glob / concern | Interacts with |
|------|----------------|----------------|
| `architecture.mdc` | Topology while editing api/web/compose | knowledge code-map |
| `backend.mdc` | FastAPI, STORE, routers | database, security, workers |
| `frontend.mdc` | App Router, `lib/api.ts`, semantic CSS | conventions |
| `database.mdc` | PG / Redis / CH access | backend, persist.py |
| `security.mdc` | Auth, write_paths_denied, browser≠Ourbit | ourbit client, online |
| `testing.mdc` | pytest, MEMORY_STORE | backend |
| `conventions.mdc` | Naming, orjson, intervals | all glob rules |
| `ai-sidecar.mdc` | `app/ai/**` isolation | ADR 003 |
| `workers.mdc` | Ingest cycle, Redis sync | persist, online |
| `observability.mdc` | Metrics, loggers | operations docs |

**Interaction:** Kernel first (how to look). Glob rules second (how to edit this file type). Docs third (schemas, ADRs). Never: kernel + architecture.mdc + shared-context pasted into the user message.

**Maintenance:** Keep each glob rule ≤ ~120 lines. If you add a paragraph of architecture, move it to `docs/` and leave a pointer. Review monthly (Tech Lead).

## 4. Prompt library

Canonical index: `docs/prompts/README.md`.

Shared facts: `docs/prompts/shared-context.md` only. Specialized prompts are procedures (endpoint, page, ADR, debug). Agent contracts: `docs/prompts/agents/*.md` (one per session).

**Token:** v1 “700→200 per prompt” is only true if you stop pasting shared-context into every chat. With AGENTS.md already loaded, paste **task prompt only**.

## 5. Working memory

| File | Cadence | Owner | Agent reads when |
|------|---------|-------|------------------|
| `current-focus.md` | Sprint | Tech Lead | Lead / unknown priority |
| `recent-changes.md` | After merge | Any | Before overlapping edits |
| `known-issues.md` | On bug | Any | Debugging |
| `decisions-pending.md` | When deferred | Tech Lead | Architecture |
| `sprint-context.md` | Sprint | Tech Lead | Lead |
| `conversation-protocol.md` | Rare | Tech Lead | Chat too long / new chat policy |
| `README.md` | Rare | Tech Lead | Onboarding |

Do not read the folder. Read **one** file from `AGENTS.md` table.

## 6. Codebase Memory workflow

Project: **`home-mahdi-w-futures`**. Re-index after large moves (`index_repository`, persistence on for `.codebase-memory/graph.db.zst`).

| Workflow | Tools in order |
|----------|----------------|
| Feature | `search_graph` → `trace_path` inbound → snippet → playbook `new-feature` → StrReplace |
| Refactor | `trace_path` inbound **before** signature change → edit call sites |
| Debug | error-catalog → grep `detail` → snippet handler → test |
| Architecture | `get_architecture` → ADR template → do not implement in the same chat if the decision is net-new |

Grep is for literals (Redis keys, HTTP details). Graph is for symbols.

## 7. Conversation strategy

See `docs/working-memory/conversation-protocol.md`.

Summaries **must** land in git (recent-changes / ADR / error-catalog). A chat summary that is not a file is lost.

Recommended: **one change-set per chat**, not a token counter. Hard stop when the model rereads the same three files or the user is using chat as a design wiki.

## 8. Multi-agent

Roster: `docs/prompts/agents/README.md`. Agents share **files**, not transcripts.

Session-end is identical: `docs/prompts/session-end.md`.

## 9. Documentation buckets

| Bucket | Location | Lifecycle |
|--------|----------|-----------|
| Stable product/API/data | `docs/api`, `docs/data`, `docs/strategy` | When the contract changes |
| Architecture (as-is) | `docs/architecture/*` except this spec | When topology changes |
| ADR | `docs/adr/` | Append; supersede, don’t rewrite history |
| Knowledge | `docs/knowledge/` | When modules/errors/terms change |
| Working memory | `docs/working-memory/` | Daily / per merge |
| Playbooks | `docs/playbooks/` | When the procedure changes |
| Prompts | `docs/prompts/` | When the workflow changes |
| Stale | listed in `docs/README.md` | Never SSOT |

## 10. Token economics (honest)

Always-on this repo: `AGENTS.md` (~2k) + kernel (~0.3k) ≈ **2.3k / session** before any work.

| Style | Discovery + edit (typical backend task) | vs always-on |
|-------|----------------------------------------|--------------|
| Dump 5 docs + 3 full py files | 12k–25k | wasteful |
| Graph + 2 snippets + 1 schema section | 0.4k–1.5k | target |
| 40-message chat carrying old dumps | 20k–80k | restart |

v1 “90% savings vs 8k” mixed always-on with discovery. **Discovery** is where 90%+ is real (snippet vs 1000-line file). **Always-on** is only reduced by shortening `AGENTS.md` (frontend tree already trimmed) and forbidding duplicate rules.

This scales because `docs/` can grow to hundreds of files without entering context; only the graph + one map file grow with the task.

## 11. Folder structure (AI-OS slice)

```
.cursor/rules/00-ai-os.mdc          # kernel
.cursor/rules/*.{mdc}               # glob specialists
docs/architecture/ai-operating-system.md
docs/adr/000-template.md
docs/adr/005-ai-engineering-os.md
docs/knowledge/retrieval-protocol.md
docs/working-memory/conversation-protocol.md
docs/prompts/README.md
docs/prompts/shared-context.md
docs/prompts/session-end.md
docs/prompts/agents/*.md
docs/playbooks/ai-session.md
AGENTS.md                           # always-on index
```

Existing glob rules, knowledge maps, and task prompts remain; do not fork copies.

## 12. Maintenance

| Cadence | Action |
|---------|--------|
| Per merge | `recent-changes.md`; code-map if new module |
| Weekly | Trim known-issues; confirm current-focus |
| Monthly | AGENTS.md length; glob rule bloat; graph re-index |
| Per release | Stale list in `docs/README.md` |

Ownership: Tech Lead for kernel/AGENTS; specialist agents for their maps; Architecture agent for ADRs.

## 13. Adoption checklist

- [x] Kernel `00-ai-os.mdc`
- [x] Graph project name corrected
- [x] Agent contracts + session-end
- [x] Retrieval + conversation protocols
- [x] ADR 005
- [x] `docs/` excluded from graph — documented
- [ ] Human habit: new chat per task
- [ ] Measure: tasks that still `Read` AGENTS.md (should be zero)
