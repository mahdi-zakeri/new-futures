# Playbook: AI session (Ourbit Intelligence)

How a human or agent starts and ends work without loading the documentation tree.

## Start

1. New chat. One sentence task. Optional: `Role: docs/prompts/agents/{role}.md`.
2. Do not paste `AGENTS.md` — it is already always-on.
3. If blocked on “where is X”, use Codebase Memory `project=home-mahdi-w-futures`, not a folder dump.
4. If the task is a known procedure, attach **one** file from `docs/prompts/` (see `docs/prompts/README.md`).

## During

- Prefer `StrReplace` over rewrite.
- If you need a second domain (e.g. SQL + React), finish one side, session-end, new chat.
- Product invariants: no LLM in strategies/risk; no Ourbit writes; Activity/Vol expansion are not directional signals.

## End

Follow `docs/prompts/session-end.md`. Then close the chat.

## Failures

| Symptom | Fix |
|---------|-----|
| Agent rereads AGENTS.md | Kernel already forbids it; start a new chat |
| `project not found` | Use `home-mahdi-w-futures` |
| Empty live UI after worker change | Overlay must sync Redis `intel:trading` |
| Token spiral | Stop; write ADR or known-issue; new chat |
