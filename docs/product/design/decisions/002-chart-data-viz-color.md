# ADR-002 — Chart / data-viz gets real hue; chrome stays monochrome

**Date:** 2026-08-30
**Status:** Superseded by [ADR-003](003-primary-secondary-unification.md) (2026-08-30, same day). Kept for
history — the reasoning about *which* hues (teal/amber, not red/green) still holds and ADR-003
reuses it verbatim; only the "chrome stays monochrome" boundary changed.

## Context

`COLOR_SYSTEM.md` documents a strict monochrome rule ("no green/red... DESIGN.md has no profit/loss hues") and, until this ADR, that rule was applied uniformly everywhere — including `apps/web/lib/chartTheme.ts`, where candlestick `up`/`down` rendered as literal `#ffffff` vs. `#9497a9` (white vs. grey, no hue at all). Separately, `ADR-001-design-system-contract.md`'s own "Reason" section already describes the intended visual language as "dark, dense, hairline, **teal/red/amber**" — a visual language that was never actually implemented; `DESIGN.md` and `COLOR_SYSTEM.md` shipped fully monochrome instead. This ADR did not invent a new direction; it resolves a gap between ADR-001's own stated intent and what was actually built.

A design review (this session, prompted by user feedback that the current palette is "not suitable for analysis and charts") also found `sessions/page.tsx`'s heatmap already used a hardcoded, non-tokenized `rgba(62, 224, 197, ...)` — a teal, disconnected from any design token — meaning a previous author had already independently reached for a teal-family color to make a heatmap legible, without it ever being formalized.

## Problem

A trading chart's entire job is fast visual pattern-matching. White-vs-grey candles and a pure-opacity heatmap ask the reader to distinguish direction/intensity by brightness alone, which is slower to scan than hue, and — combined with the codebase's existing `rgba(62,224,197,...)` drift — was already quietly breaking the "no raw hex, tokens only" rule in practice.

## Decision

Split the color system into two scopes:

- **Chrome** (KPI text, table cells, chips, buttons, borders) — unchanged. Still monochrome. Still `--color-positive`/`--color-negative` = text/muted, always paired with a sign or word. `COLOR_SYSTEM.md`'s existing rule stands here.
- **Chart / data-viz** (candlesticks, heatmap cells, signed magnitude bars) — new tokens `--color-chart-up: #5fbdb0` (teal) / `--color-chart-down: #d98e5c` (amber), dark theme; `#2f9e90` / `#c97a3f`, light theme (deepened for contrast on white — first pass, not yet visually verified against the running app). Deliberately teal/amber, not red/green: avoids the colorblind-hostile cliché pair (~8% of men have red-green deficiency) while still giving real hue separation.

Applied to: `chartTheme.ts` (candles), `sessions/page.tsx`'s `heatBg()` (now reads the token instead of a hardcoded rgba), `.abar-fill.up`/`.abar-fill.down` in `globals.css` (signed/magnitude bars in `AnalyticBars`, used by activity/flow/vol-expansion boards).

Not applied to: `.up`/`.down` text-color utility classes, `.chip.up`/`.chip.down`, KPI `<strong>` values — these stay on `--color-positive`/`--color-negative` (unchanged monochrome), since the chrome/data-viz split is the point, not a blanket recolor.

## Alternatives

- **Keep pure monochrome for everything** (rejected): validated by the user as the trigger for this ADR — genuinely too little contrast for fast chart-scanning, and already contradicted by ADR-001's own "teal/red/amber" language.
- **Literal red/green** (rejected): the obvious default, and exactly what `COLOR_SYSTEM.md` already forbade for a reason — colorblind accessibility, and avoiding the "hue signals profit" trap this system was built to prevent for text. Chart hue is about pattern-legibility, not encoding a profit judgment, so it doesn't need to reuse the profit/loss-avoidance logic that governs chrome text.
- **One new hue only, keep existing grey for "down"** (considered as "Option C" during design review, shown to the user alongside this option): smaller change, but weaker contrast than a real dual-hue pair; user picked the two-hue option.

## Reason

Resolves a real, evidenced legibility problem (verified in `chartTheme.ts`, not assumed) without abandoning the monochrome chrome that the rest of `VISUAL_LANGUAGE.md`/`UX_PRINCIPLES.md` correctly argues for. Reconciles `COLOR_SYSTEM.md` with ADR-001's own original intent instead of leaving the contradiction in place.

## Impact

- **Tokens:** `--color-chart-up`, `--color-chart-down`, `--color-chart-neutral` added to `globals.css` (both themes) and `DESIGN.md`.
- **Code:** `apps/web/lib/chartTheme.ts`, `apps/web/app/sessions/page.tsx` (`heatBg`), `apps/web/app/globals.css` (`.abar-fill.up`/`.down`).
- **Docs:** `COLOR_SYSTEM.md` gets a new "Chart / data-viz" section; `DESIGN_DEBT.md` gets the light-theme-contrast-unverified caveat as an open item.
- **Not touched:** `--color-positive`/`--color-negative` definitions, any KPI/table/chip text rendering, backend, API contracts.
- **Backward compatibility:** additive only — no existing token was renamed or removed, so nothing that already worked can break; pages not yet migrated to `AnalyticBars`/`chartTheme.ts`/`heatBg` are unaffected either way.
