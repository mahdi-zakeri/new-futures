# Design system — how to build UI in this product

**Canonical visual tokens:** repository root [`DESIGN.md`](../../../DESIGN.md) (always applied via `.cursor/rules/design-system.mdc`).

This folder adds **product UX contracts** for trading analytics (charts, tables, filters, a11y). Visual values (color, type, spacing, radius, motion, breakpoint) must match `DESIGN.md` — do not invent parallel palettes.

**Philosophy:** Professional crypto **trading analytics**. Dense, calm, precise, trustworthy. Help the trader **think** about performance and risk. Do **not** tell them what to trade.

```
DATA → CLARITY → CONTEXT → RISK VISIBILITY → PERFORMANCE INSIGHT
```

Not: DATA → GUESS → TRADE SIGNAL.

## Before you write code

1. Read [`DESIGN.md`](../../../DESIGN.md).
2. Read this file, then [UX_PRINCIPLES.md](UX_PRINCIPLES.md) and the **one** topic file you need.
3. Inspect a sibling page (`apps/web/app/*/page.tsx`) and `apps/web/app/globals.css`.
4. Write a [FEATURE UX PLAN](FUTURE_FEATURE_GUIDE.md). If the plan is “a completely new design,” **stop** and reuse a pattern.

Do not load the entire `docs/product/design/` folder in one session.

## Visual language (implemented from DESIGN.md)

- **Default (dark):** background `#000000`, text `#ffffff`, muted/primary `#9497a9`, surfaces/borders `#22232d`.
- **Light:** `html[data-theme="light"]` — white background, black text; still only DESIGN.md swatches.
- Fonts: `Kraken-Product`, **IBM Plex Sans**, Helvetica, Arial. Display 20px / heading 17px / body 14px.
- Spacing scale: 1 / 2 / 4 / 6 / 8 / 10 / 12 / 24. Radius: 6 / 8 / pill 9999.
- Shadows: DESIGN.md card/elevated only (subtle).
- Breakpoints: stack at **768px**; denser grids adjust at **1024px**. Motion: **150ms**, `cubic-bezier(0, 0, 0.2, 1)`; respect `prefers-reduced-motion`.
- Semantic meaning (win/loss/warn): **signed formatters + WIN/LOSS labels**; color uses white vs muted gray only (no invented green/red).
- Source of tokens: `apps/web/app/globals.css`. Charts read via `lib/chartTheme.ts`.

## Layout primitives (CSS classes)

| Class | Role |
|-------|------|
| `.shell` | Page width 1440px, padding |
| `.top` / `.brand` / `.nav` | Global header (elevated `#22232d` surface) |
| `.kpis` / `.kpis6` / `.kpi` | Metric strip (inverse surface) |
| `.card` | Section surface; `h2` is uppercase muted label |
| `.toolbar` | Filters, tabs, actions |
| `.grid2` `.grid3` `.grid4` | Multi-column; collapse at 768px |
| `table` | Default dense table |
| `.chip` | Tag / status |
| `.up` `.down` | Signed emphasis (pair with text sign) |
| `.err` | Error copy |
| `.chart-toolbar` | Chart chrome |

React modules: `lib/api.ts`, `lib/format.ts`, `lib/table.tsx`, `lib/AnalyticBars.tsx`, `lib/PriceChart.tsx`, `lib/ui/*`.

## Interactions

- Pages are `"use client"`; poll with `useEffect` + `api()` (`lib/api.ts`). No SWR/TanStack Query.
- Tabs = `.toolbar` buttons; active = `.primary`.
- Links: `next/link`. Symbols `BTC_USDT`.
- Chart: pan/zoom in `PriceChart` — do not steal page scroll (`.chart-wrap`).

## Responsive

`@media (max-width: 768px)` stacks KPI and grids. Mobile is **progressive disclosure**. Risk/PnL must remain visible. [RESPONSIVE.md](RESPONSIVE.md)

## Accessibility

Color is not the only signal. Focusable controls, semantic `main`/`table`/`nav`, `lang` on `html`, 44px min touch targets, focus rings. [ACCESSIBILITY.md](ACCESSIBILITY.md)

## Financial figures

Use `lib/format.ts`. Do not invent 1 vs 1.0 vs 1.00 per screen. [FINANCIAL_DATA_DISPLAY.md](FINANCIAL_DATA_DISPLAY.md)

## Safety (UI agents)

Never change strategy/risk/PnL **calculations** or API contracts unless explicitly asked. Activity ≠ signal. Vol expansion ≠ BUY/SELL. No Ourbit calls from the browser.

## New component

Only if nothing in [COMPONENTS.md](COMPONENTS.md) fits. Then: fit DESIGN.md tokens → reuse → document → checklist.

## After implementation

[DESIGN_REVIEW_CHECKLIST.md](DESIGN_REVIEW_CHECKLIST.md). Browser-verify. Rebuild web image if Docker does not bind-mount source.
