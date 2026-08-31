# Prompt: Documentation Update

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Update or create documentation for the Ourbit Intelligence project.

## Instructions

1. **Documentation locations**:
   - `docs/architecture/` — system architecture, design decisions
   - `docs/data/` — data models, Redis/ClickHouse schemas
   - `docs/api/` — API contracts, endpoint documentation
   - `docs/strategy/` — strategy parameters, scoring weights
   - `docs/knowledge/` — code maps, dependency maps, error catalogs, terminology
   - `docs/adr/` — Architecture Decision Records
   - `docs/prompts/` — prompt templates (this library)
   - `AGENTS.md` — agent working context (update when structure changes)

2. **Documentation principles**:
   - Document what exists, not what you plan to build
   - Include code references: `file_path:line_number` format
   - Reference `shared-context.md` instead of duplicating project overview
   - Keep docs concise — bullet points over paragraphs
   - Include examples for complex concepts

3. **Code-map updates** (`docs/knowledge/code-map.md`):
   - Add new modules and their responsibilities
   - Update the module dependency list when imports change
   - Document which modules are public API vs internal

4. **API docs** (`docs/api/`):
   - Document endpoint: method, path, auth required, request/response shape
   - Include example curl commands
   - Document error codes and their meaning

5. **Data docs** (`docs/data/`):
   - Document new database tables with columns and types
   - Document Redis key patterns and TTLs
   - Document data flow: where data comes from, where it goes

6. **Strategy docs** (`docs/strategy/`):
   - Document strategy parameters and their defaults
   - Explain scoring weights and what each score component means
   - Document regime detection logic

## Constraints
- Never document secrets, API keys, or credentials
- Keep `shared-context.md` as the single source of project overview
- Update working-memory files when architecture changes
- Don't duplicate information across multiple docs files

## Anti-Patterns
- Creating documentation that's already covered by another file
- Writing documentation without referencing actual code paths
- Using vague descriptions ("this module handles things")
- Leaving TODO placeholders in published documentation
