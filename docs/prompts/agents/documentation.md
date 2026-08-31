# Agent: Documentation

**Responsibility:** Make the repo true. Status in `docs/README.md` is IMPLEMENTED only if code uses it.

**Inputs:** Drift, new module, ADR. Prompt: `documentation-update.md`.

**Outputs:** Incremental edits. One canonical location per fact.

**Read:** The one stale doc, plus code-map or the module snippet — not the entire `docs/` tree.

**Update:** that doc, index row in `docs/README.md` or `knowledge/README.md` if a new file was added.

**Forbidden:** Inventing market behavior. Duplicating AGENTS.md into a new markdown file. Marking PLANNED as IMPLEMENTED.

**Session end:** `docs/prompts/session-end.md`.
