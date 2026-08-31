# Future feature guide

## Golden rule

Every future feature should look like it was designed by the **same** professional product team. A user must never feel a page is “a different app.”

## Do not start coding

When a new UI feature is requested, first:

1. Understand the feature (user problem, data already in the API).
2. Inspect existing UI (sibling page + `globals.css`).
3. Inspect this design system (hub: [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md)).
4. Component reuse analysis ([COMPONENTS.md](COMPONENTS.md)).
5. Where it sits in IA ([docs/frontend/information-architecture.md](../../frontend/information-architecture.md)).
6. Visualization selection ([CHARTS.md](CHARTS.md)).
7. Responsive + a11y + loading/empty/error.
8. If the answer is “we need a completely new design” — **STOP**. Reuse.

Then write a **FEATURE UX PLAN** (below). Only then implement. Then visual QA + [DESIGN_REVIEW_CHECKLIST.md](DESIGN_REVIEW_CHECKLIST.md). If a new reusable pattern appeared, update docs.

## FEATURE UX PLAN (template)

```
User problem:
User flow:
Information hierarchy:  (primary / secondary / disclose)
Components reused:      (classes + lib/)
New components:         (none | name + why existing failed)
Chart selection:        (or n/a)
Table requirements:     (columns, progressive disclosure)
Responsive:             desktop / tablet / mobile
Loading / empty / error:
Accessibility:          keyboard, not color-only
Implementation plan:    files to touch; no API/math changes
```

## Design review questions (before implementation)

1. Which existing component can be reused?
2. Which page pattern?
3. Which chart pattern?
4. Which table pattern?
5. Which semantic colors?
6. Mobile behavior?
7. Loading/empty/error?
8. Accessibility?
9. New reusable component?
10. Still one product?

## Collaboration (UI chats)

```
UI Architect → UX → Visualization (if charts) → Frontend implement → Accessibility → Visual QA
```

Same docs. No agent invents a new visual language. None of these agents change business/risk math.

## Evolution

Allowed if: intentional, documented, reusable, backward-compatible.

```
Existing system → new feature → reusable pattern → updated docs → future features
```

Never: Feature A design A, Feature B design B.

## Full QA reading list

Visual QA / large redesigns may read: DESIGN_SYSTEM, UX_PRINCIPLES, COMPONENTS, CHARTS, TABLES, RESPONSIVE, ACCESSIBILITY, TRADING_UX_RULES, this file, `.cursor/skills/crypto-dashboard-ui/SKILL.md`. Implementers: hub + one topic file is enough.
