<!-- Updated: 2026-08-26 -->

# Retrieval protocol

How an agent finds code without loading the repository into the conversation.

**Graph project name:** `home-mahdi-w-futures` (not `futures`). Docs are excluded from the graph — architecture/ADR/playbooks are file reads, not `search_graph`.

## Priority

| Step | Tool | Use when | Typical tokens |
|------|------|----------|----------------|
| 1 | `get_architecture` | Unknown module boundaries | 100–400 |
| 2 | `search_graph` | Locate a symbol or concept | 50–150 |
| 3 | `trace_path` | Callers/callees before a signature change | 75–200 |
| 4 | `get_code_snippet` | Need the body of one function | 80–250 |
| 5 | `query_graph` | Structural questions (all `validate_*`) | 100–300 |
| 6 | `Read` offset/limit | Non-code docs, or graph miss | 100–500 |
| 7 | `Grep` | String literals, Redis keys, error messages | 50–200 |

Stop when you can name the file and function. Do not open sibling files “for context.”

## Task → first read

| Task | Read (one) | Then graph |
|------|------------|------------|
| Backend feature | `docs/knowledge/code-map.md` | `search_graph` |
| Frontend page | `docs/knowledge/code-map.md` (frontend section) | glob the route |
| Strategy / signal | `docs/knowledge/terminology.md` | `evaluate_all` / lifecycle |
| Schema / Redis / CH | `docs/data/data-model.md` then the matching schema doc | — |
| Bug / 5xx | `docs/knowledge/error-catalog.md` | grep the message |
| Architecture change | `docs/architecture/overview.md` + latest ADR | `get_architecture` |

## Anti-patterns

- Reading `AGENTS.md` a second time in the same session
- Reading all of `docs/working-memory/`
- Reading `docs/architecture/ai-operating-system.md` for a product task
- Pasting Codebase Memory dumps into the user reply
