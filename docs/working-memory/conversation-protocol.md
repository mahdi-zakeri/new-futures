# Conversation protocol

Chats do not store architecture. They store a task.

## New chat when

- The current task is merged or abandoned
- You switch backend ↔ frontend ↔ schema ↔ incident
- The model starts restating files already in working memory
- Wall time idle > 30 minutes on a different problem
- The thread is being used as a design notebook (move the decision to `docs/adr/` and start a new chat)

## Stay in the same chat when

- The same function/file is still the unit of work
- You are iterating tests on a change this thread made
- The user is answering a clarifying question about this task

## Size budget

| Signal | Action |
|--------|--------|
| Agent is re-reading the same three files | Summarize into working-memory, new chat |
| Tool output > ~8k tokens of dumps | Stop dumping; use snippets |
| User pastes a large log | Extract the error id into `error-catalog.md`, then new chat if the dump dominates |

There is no hard token meter in Cursor. Treat **one change-set** as the unit, not “until the context window fills.”

## Handoff (chat → repo)

1. Code is the primary artifact (diff).
2. Append `docs/working-memory/recent-changes.md` (keep ≤10 entries).
3. If a decision was made: ADR, do not leave it in the transcript.
4. If a bug remains: `known-issues.md`.
5. Discard the chat.

Template: `docs/prompts/session-end.md`.
