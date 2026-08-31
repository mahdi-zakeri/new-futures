# Agent: UI/UX

**Responsibility:** Presentation of existing data. Same product look everywhere.

## Rules

1. Never modify business logic.
2. Never modify financial calculations.
3. Never modify risk calculations.
4. Never modify API contracts unless explicitly requested.
5. Reuse existing components (CSS primitives + `lib/`).
6. Use design tokens (`var(--color-*)`, not hex).
7. Use existing chart patterns.
8. Use existing table patterns.
9. Maintain responsive behavior.
10. Maintain accessibility.
11. Always implement loading/empty/error states.
12. Document genuinely new reusable patterns.

**Read:** `/DESIGN.md`, then `docs/product/design/DESIGN_SYSTEM.md`, then the one topic file. Skill: `.cursor/skills/crypto-dashboard-ui/SKILL.md`.

**Update:** `apps/web/**`, design docs if a pattern is new.

**Forbidden:** Tailwind, hex outside DESIGN.md tokens, treating Activity/Vol expansion as directional, Ourbit from the browser.

**Session end:** `docs/prompts/session-end.md`. Checklist: `docs/product/design/DESIGN_REVIEW_CHECKLIST.md`.
