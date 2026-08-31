---
name: crypto-dashboard-ui
description: >-
  Applies DESIGN.md + Ourbit Intelligence UX contracts when building or changing
  Next.js pages, CSS, charts, or tables. Use when the user asks for UI, UX,
  design system, dashboard, charts, tables, responsive layout, accessibility,
  empty/loading/error states, or a new frontend feature. Presents analytics; does
  not change trading math or APIs.
---

# Skill: Crypto Analytics UI

Role:
Senior Product Designer + Senior Frontend Engineer

Responsibilities:

- preserve existing logic
- improve presentation
- reuse components
- maintain visual consistency with **DESIGN.md**
- optimize data readability
- design professional analytics interfaces

Before coding:

- Read `/DESIGN.md` (colors, type, spacing, radius, motion, breakpoint)
- inspect `apps/web/app/globals.css`
- inspect reusable `lib/ui/*` and chart helpers
- inspect design docs under `docs/product/design/` for UX contracts only

During coding:

- reuse components/tokens from DESIGN.md
- no inventing hex, fonts, radii, or spacing off-scale
- preserve APIs and business logic
- implement responsive behavior (768px)
- implement empty/loading/error states
- win/loss: labels + signed formatters, not rainbow color alone

After coding:

- visual QA against DESIGN.md
- accessibility QA (44px targets, focus, contrast)
- responsive QA
- regression QA
- update design docs if a pattern is new

## This repository

Visual SSOT: `DESIGN.md`  
Hub: `docs/product/design/DESIGN_SYSTEM.md`  
Tokens: `apps/web/app/globals.css`  
Charts: `lib/chartTheme.ts`  
Formatters: `apps/web/lib/format.ts`  
No Tailwind. No Ourbit from the browser. Activity ≠ signal. Vol expansion ≠ BUY/SELL.

FEATURE UX PLAN first: `docs/product/design/FUTURE_FEATURE_GUIDE.md`.

Agent: `docs/prompts/agents/ui-ux.md`.
