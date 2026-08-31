# ADR-003 — Unify chrome primary/secondary with chart accent colors

**Date:** 2026-08-30
**Status:** Accepted
**Supersedes:** [ADR-002](002-chart-data-viz-color.md) (chrome/data-viz split), same day.

## Context

ADR-002 (earlier the same day) introduced `--color-chart-up` (teal) / `--color-chart-down` (amber)
scoped strictly to charts/heatmaps/signed-bars, deliberately leaving chrome (`--primary`, buttons,
chips, focus rings, KPI text) on the existing monochrome grey `#9497a9`. Immediately after that
shipped, the user reviewed the result and asked for the app's `--primary`/`--secondary` accent
colors to become the same teal/amber pair, then move on to the next feature — i.e. to stop treating
chart hue as a carve-out and make it the app's one accent system.

## Problem

Two independent accent systems (a grey `--primary` for chrome, a teal/amber pair for charts only)
is more visual vocabulary than the product needs and reads as unfinished — a button, a focus ring,
and a candlestick now belong to unrelated palettes for no product reason. `--primary` was also only
ever a placeholder grey with no brand identity; teal/amber already existed, was already designed for
contrast and colorblind-safety, and had no reason not to generalize.

## Decision

Retire the chrome/data-viz split from ADR-002. One accent system, both scopes:

- `--primary` (was `#9497a9` grey) → teal, `#5fbdb0` dark / `#2f9e90` light. Drives `button.primary`,
  focus rings, `.sess-open`, `.chip.up` border, `--color-positive`, `--color-info`,
  `--color-selected`, and (via alias) `--color-chart-up`.
- New `--secondary` → amber, `#d98e5c` dark / `#c97a3f` light. Drives new `button.secondary`,
  `.chip.down`/`.warn` border, `--color-negative`, `--color-warning`, `--down`, and (via alias)
  `--color-chart-down`.
- New `--on-primary`/`--on-secondary` dark-theme values (`#0a1614`, both) — the old white-on-grey
  pairing doesn't have enough contrast against a light-medium teal/amber background; light theme
  keeps white-on-primary/secondary since those colors are deepened/more saturated there.
- `--color-critical` stays on `--text` (unchanged, monochrome) — kept as the one true escalation
  step above ordinary negative, so "critical" doesn't collapse into the same amber as a routine loss.
- `--color-disabled`/`--color-neutral`/`--text-muted` stay on the old grey `#9497a9` — it isn't gone,
  it's repurposed from "the accent" to "the quiet tone."
- `--color-chart-up`/`--color-chart-down` become plain aliases of `--primary`/`--secondary` (single
  source of truth); kept as separate names only because `chartTheme.ts` reads them by name.

## Alternatives

- **Keep the ADR-002 split** (rejected): explicitly rejected by the user after seeing it in context —
  two unrelated accent systems side by side read as inconsistent, not deliberate.
- **Recolor chrome but leave `--color-positive`/`--color-negative` (KPI/table text) monochrome,
  only touch interactive chrome (buttons/focus/chips border)** (considered): would have preserved
  more of ADR-002's original "text stays neutral" argument, but produces the same problem ADR-002
  was fixing for charts — white-vs-grey KPI text is slower to scan than hue — and leaves an odd seam
  where a chip's border is teal/amber but its text isn't. Rejected in favor of full unification.
- **Give critical/negative both amber, drop the critical/negative distinction** (rejected): loses a
  real escalation signal (a critical alert should outrank an ordinary loss) for no benefit.

## Reason

The user's own framing — "the UI task is done, now make primary/secondary the same blue/orange as
the chart" — is a coherent next step, not scope creep: once real hue was accepted as legible and
colorblind-safe for charts, there's no remaining argument for keeping chrome on an unrelated grey.
Full unification is simpler for future contributors (one accent pair, one rule) than a scope-split
that has to be remembered and re-explained per component.

## Impact

- **Tokens:** `globals.css` — `--ds-primary` value changed (grey → teal), `--ds-secondary` added
  (amber), `--ds-on-primary`/`--ds-on-secondary` added for dark theme; light theme `--primary`/new
  `--secondary`/new `--on-secondary` added. `--up`/`--down`/`--warn`/`--color-positive`/
  `--color-negative`/`--color-warning`/`--color-info`/`--color-selected` re-pointed from
  `--ds-text`/`--ds-primary` (old grey) to `--ds-primary`/`--ds-secondary` (new teal/amber).
  `--color-chart-up`/`--color-chart-down` changed from independent hex to aliases.
- **Code:** `apps/web/app/globals.css` only — `button.primary`/new `.secondary` variant,
  `.chip.up`/`.down`/`.warn` border-color, `.abar-fill.warn` (grey→amber, opacity 0.55→0.7 for
  visibility against the new hue). No `.tsx` changes required — everything else already consumed
  these tokens by name and cascades automatically. `chartTheme.ts` untouched (still reads
  `--color-chart-up`/`--color-chart-down`, which now resolve to the same values via alias).
- **Docs:** `DESIGN.md` (color/semantic-colors/chart-data-viz-colors blocks rewritten),
  `COLOR_SYSTEM.md` (rewritten to describe one system, ADR-002 section reframed as historical),
  `DESIGN_DEBT.md` (D15 — the "bar and its label are different hue families by design" row —
  should be re-read; it's now stale since chrome and bars share hue again, see follow-up note there).
- **Not touched:** `apps/api` (backend), any API contract, `--color-critical`, `--color-disabled`,
  `--text-muted`.
- **Backward compatibility:** token *values* changed but no token was renamed or removed — any code
  reading `--primary`/`--color-positive`/etc. by name still works, it just renders a different hue.
  This is a visual-only change with no API/schema/contract impact.
