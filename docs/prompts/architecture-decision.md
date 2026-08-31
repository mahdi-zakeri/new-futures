# Prompt: Architecture Decision

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Make an architecture decision for the Ourbit Intelligence project. Document the decision using an ADR (Architecture Decision Record).

## Instructions

1. **ADR location** — Create in `docs/adr/` with naming convention: `{NNNN}-{title}.md`

2. **ADR template**:
   ```markdown
   # {Title}
   
   **Date**: YYYY-MM-DD
   **Status**: Proposed | Accepted | Deprecated | Superseded
   **Deciders**: {who was involved}
   
   ## Context
   
   What is the issue that motivates this decision? What forces are at play?
   
   ## Decision
   
   What is the change being proposed or decided?
   
   ## Consequences
   
   ### Positive
   - {benefit 1}
   - {benefit 2}
   
   ### Negative
   - {cost 1}
   - {cost 2}
   
   ### Risks
   - {risk 1}
   
   ## Alternatives Considered
   
   ### {Alternative 1}
   - Pros: ...
   - Cons: ...
   
   ### {Alternative 2}
   - Pros: ...
   - Cons: ...
   
   ## References
   
   - {links to relevant docs, code, or discussions}
   ```

3. **Decision framework** — Consider:
   - **Data flow impact**: How does this affect `IngestWorker` → `STORE` → `persist` → Redis → frontend?
   - **Safety boundary**: Does this affect `write_paths_denied` or exchange write prevention?
   - **AI isolation**: Does this keep LLM calls out of `strategies.py`, `risk.py`, and scoring?
   - **Performance**: What's the impact on ingest cycle latency, scoring, Redis writes?
   - **Operational**: Does this add infrastructure complexity? New services, configs, or processes?
   - **Testing**: How does this work with `MEMORY_STORE=true` mode?

4. **Key architectural boundaries to preserve**:
   - Trading logic (strategies, risk) must remain deterministic — no LLM calls
   - The exchange client is read-only — no order submission
   - The AI layer is a sidecar — optional, budgeted, never in the critical path
   - Redis is the cross-process cache — the API reads what the worker writes
   - Browser never talks to Ourbit directly

5. **Review** — After creating the ADR:
   - Check `docs/adr/` for existing related decisions
   - Update `docs/architecture/overview.md` if the decision changes high-level architecture
   - Update `docs/knowledge/code-map.md` if modules or data flow changes

## Constraints
- Every ADR must state its status clearly
- Superseded ADRs must reference the new decision
- Never make architectural changes that break the safety boundaries above
