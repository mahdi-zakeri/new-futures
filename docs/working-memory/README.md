# Working Memory System

> Persistent, version-controlled memory for AI agents working on Ourbit Intelligence.

## Purpose

Working memory files are read by AI agents at session start to restore context without re-analyzing the codebase. They represent **human-curated truth** about project state — not generated summaries.

## How to Update

| Trigger | Action |
|---------|--------|
| Completing a feature | Update `recent-changes.md` (add entry, remove oldest if >10) |
| Starting work on a new sprint | Update `current-focus.md` and `sprint-context.md` |
| Discovering a bug | Add entry to `known-issues.md` |
| Making an architecture decision | Add ADR in `docs/adr/`, update `decisions-pending.md` if removing |
| Blocked by external dependency | Add to `decisions-pending.md` with deadline |

## When to Read

- **Session start**: Read **one** file from the `AGENTS.md` Working Memory table — not this whole folder. Lead/priority work: `current-focus.md`. Incidents: `known-issues.md`.
- **Before editing code**: Read `recent-changes.md` for last 10 changes
- **Before architecture changes**: Read all files in `docs/adr/`
- **Before database changes**: Read `docs/architecture/data-contracts.md`

## Ownership

| File | Owner | Update Frequency |
|------|-------|-----------------|
| `current-focus.md` | @mahdi | Every sprint start |
| `recent-changes.md` | @mahdi + AI agents | After every merge |
| `known-issues.md` | @mahdi | When discovered |
| `decisions-pending.md` | @mahdi | When a decision is deferred |
| `sprint-context.md` | @mahdi | Every sprint start |
| `conversation-protocol.md` | @mahdi | When chat policy changes |

## File Format Rules

1. Each entry must have a **date** and **author**
2. File paths must be relative to project root: `apps/api/app/...`
3. Severity levels: `P0-critical`, `P1-high`, `P2-medium`, `P3-low`
4. Status values: `active`, `blocked`, `done`, `deferred`
5. No placeholders — every section must contain real content or be omitted

## Last Updated

2026-08-26 | @mahdi
