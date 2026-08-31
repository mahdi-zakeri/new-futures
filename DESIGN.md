<design-context>
---
version: "1.0"
name: Ourbit Intelligence
description: "Calm, dense, professional trading-analytics UI. Two-hue accent system (teal/amber) carries meaning across chrome and charts alike — positive/negative, risk, selection, CTA — never decoration."
sourceUrl: "https://pro.kraken.com/"
status: "Canonical. Implemented in apps/web/app/globals.css. Full component/UX guidance lives in docs/product/design/ — this file is tokens only."

colors:
  dark:
    text: "#ffffff"
    accent: "#22232d"
    border: "#22232d"
    primary: "#5fbdb0"
    secondary: "#d98e5c"
    background: "#000000"
    on-primary: "#0a1614"
    on-secondary: "#0a1614"
    text-muted: "#9497a9"
    surface: "#22232d"
  light:
    text: "#000000"
    accent: "#22232d"
    border: "#22232d"
    primary: "#2f9e90"
    secondary: "#c97a3f"
    background: "#ffffff"
    on-primary: "#ffffff"
    on-secondary: "#ffffff"
    text-muted: "#9497a9"
    surface: "#ffffff"

semantic-colors:
  positive: "--primary (teal, both themes) — always pair with sign/label, hue is reinforcement not the only signal"
  negative: "--secondary (amber, both themes) — always pair with sign/label, hue is reinforcement not the only signal"
  warning: "--secondary (amber)"
  critical: "--text (full-weight, both themes) — stays monochrome, one step above ordinary negative"
  neutral: "--text-muted (#9497a9) — this is the old --primary grey, repurposed"
  note: "Superseded 2026-08-30 by ADR-003 (docs/product/design/decisions/003-primary-secondary-unification.md): chrome text/chips/buttons and chart/data-viz now share one teal/amber accent system instead of chrome staying monochrome. ADR-002 is kept for history but no longer describes current behavior."

chart-data-viz-colors:
  note: "Same tokens as primary/secondary above — --color-chart-up/--color-chart-down are now plain aliases of --primary/--secondary (see ADR-003). Kept as separate names only because chartTheme.ts reads them by this name."
  up:
    dark: "#5fbdb0"
    light: "#2f9e90"
  down:
    dark: "#d98e5c"
    light: "#c97a3f"
  applies-to: "Everything: apps/web/lib/chartTheme.ts (candles), globals.css .abar-fill.up/.down (signed bars), heatmap intensity, buttons, chips, focus rings, KPI text, table +/- cells"
  does-not-apply-to: "Nothing carved out anymore — critical/disabled/neutral states stay on --text / --text-muted per the semantic-colors table above"

typography:
  display:
    fontFamily: "Kraken-Product, IBM Plex Sans, Helvetica, Arial, sans-serif"
    fontSize: 20px
    fontWeight: 400
    lineHeight: 1.4
    use: "KPI value"
  heading:
    fontFamily: "Kraken-Product, IBM Plex Sans, Helvetica, Arial, sans-serif"
    fontSize: 17px
    fontWeight: 600
    lineHeight: 1.4
    use: "Page title, card h2/h3 is smaller — see COMPONENTS.md"
  body:
    fontFamily: "Kraken-Product, IBM Plex Sans, Helvetica, Arial, sans-serif"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.43
    use: "Table cells, paragraph text"
  meta:
    fontSize: 12px
    fontWeight: 600
    use: "Chip / card label / kicker — always uppercase, letter-spacing 0.05-0.06em"
  numerics: "font-variant-numeric: tabular-nums on all figures (KPI values, table cells, clocks) — never proportional digits in a number column"

spacing:
  base: 1px
  scale: [1, 2, 4, 6, 8, 10, 12, 16, 24]
  note: "16 added 2026-08-30 — the single most common raw magic-number spacing value found in apps/web/app before this token existed (22 occurrences). Canonized, not fought. See docs/product/design/SPACING.md and DESIGN_DEBT.md."

radius:
  sm: 6px
  md: 8px
  pill: 9999px

shadows:
  card: "rgba(0, 0, 0, 0.03) 0px 4px 24px 0px"
  elevated: "rgba(0, 0, 0, 0.03) 0px 4px 24px 0px"
  note: "Card and elevated are currently identical. Intentional — this UI does not use elevation to convey hierarchy, borders + spacing do (see VISUAL_LANGUAGE.md). Do not add a third shadow tier without a reason."

motion:
  duration-fast: 150ms
  duration-base: 150ms
  duration-slow: 150ms
  easing: "cubic-bezier(0, 0, 0.2, 1)"
  note: "Near-none by design — see ANIMATION.md. All three durations are currently identical; kept as three named tokens for future differentiation, not because they differ today."

breakpoints:
  mobile: "< 768px — single column, nav collapses to menu button"
  tablet: "769-1024px — KPI 6-col grids drop to 3, .grid2 stacks to 1"
  desktop: ">= 1024px — full multi-column layout"
  note: "2026-08-30: the previous version of this file listed 22 breakpoints (425/450/480/640/641/768/769/1024/1040/1080/1170/1234/1252/1264/1279/1320/1392/1460/1536/1560/2350/4700px) inherited from a raw Kraken Pro scrape. A repo-wide check of apps/web found only 768px and 1024px are actually used anywhere in globals.css or page code. The other 20 values were noise — removed rather than left as false documentation. If a real need for an intermediate breakpoint shows up, add it here with the page/component that needs it."
---

## Rationale

Originally seeded from design tokens measured on https://pro.kraken.com/ (a reference for the monochrome, information-dense aesthetic this product wants — not a literal brand to imitate). Revised 2026-08-30 after a UI/UX audit of the live implementation (`apps/web/app/globals.css` + a sample of `apps/web/app/*/page.tsx`) found real drift between this file and both the documented system in `docs/product/design/` and actual usage in code:

1. The spacing scale was missing a step (16px) that the codebase had already organically standardized on more than any other single value — added rather than fighting it.
2. This file only ever documented the dark palette; `globals.css` has always shipped a full light-theme override (`html[data-theme="light"]`) that was invisible here — added.
3. The breakpoints list was 22 values copied from a raw scrape; only 2 are real. Cut to what's true.
4. `.grid4` in `globals.css` rendered 3 columns, not 4 — a naming bug, fixed in code, unrelated to this file's tokens but recorded here for anyone diffing this revision.

This file is the **token source of truth** — component patterns, page layout rules, accessibility, and per-feature UX guidance live in `docs/product/design/` (start at `DESIGN_SYSTEM.md`) and are not duplicated here. `docs/product/design/DESIGN_DEBT.md` tracks known gaps between this spec and the live app; it is not empty, and should not be treated as if it were.

</design-context>

Use the design tokens above for all UI you generate. For component patterns, responsive rules, and per-page UX guidance beyond raw tokens, read `docs/product/design/DESIGN_SYSTEM.md` first — this file intentionally does not repeat that content.
