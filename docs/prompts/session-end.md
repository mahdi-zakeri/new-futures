# Session end

Run this before the chat is discarded. Do not write a novel.

1. **Diff is the record.** If nothing merged, say so in `recent-changes.md` only if the work is still the active focus.
2. **Append** one bullet to `docs/working-memory/recent-changes.md` (date, what, why, paths). Drop the oldest if >10.
3. **Focus** — update `current-focus.md` only if the sprint item changed status.
4. **Bugs** — add/resolve a line in `known-issues.md`.
5. **Errors** — new user-facing `detail` / log signature → `docs/knowledge/error-catalog.md`.
6. **Modules** — new package or public function → one row in `code-map.md` / `dependency-map.md`.
7. **Decisions** — if you chose among alternatives, ADR via `docs/prompts/architecture-decision.md`. Never leave the decision only in chat.
8. **Tests** — `cd apps/api && pytest -q` for backend; say what was not browser-verified for UI.

Do not rewrite working-memory files. Do not update architecture docs for a local bugfix.
