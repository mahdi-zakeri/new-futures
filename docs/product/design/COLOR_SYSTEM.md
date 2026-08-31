# Color system

Colors carry **meaning**. Components use **semantic tokens**, not raw hex in JSX.

Canonical swatches: [`DESIGN.md`](../../../DESIGN.md). Mapped in `apps/web/app/globals.css`.

As of [ADR-003](decisions/003-primary-secondary-unification.md) (2026-08-30), the app has one
two-hue accent system — teal `--primary` / amber `--secondary` — used consistently across chrome
(buttons, chips, focus rings, KPI text) **and** charts/heatmaps. This supersedes ADR-002's
chrome-stays-monochrome split; ADR-002 is kept for history only.

| Semantic | Token | Dark value | Light value | Use |
|----------|-------|------------|-------------|-----|
| POSITIVE | `--color-positive` | `#5fbdb0` (teal, = `--primary`) | `#2f9e90` | Profit emphasis (with `+` / WIN label) |
| NEGATIVE | `--color-negative` | `#d98e5c` (amber, = `--secondary`) | `#c97a3f` | Loss emphasis (with `−` / LOSS label) |
| WARNING | `--color-warning` | `#d98e5c` (= `--secondary`) | `#c97a3f` | Caution |
| CRITICAL | `--color-critical` | `#ffffff` | `#000000` | Highest attention + weight — stays monochrome, one step above ordinary negative |
| NEUTRAL | `--color-neutral` | `#9497a9` | `#9497a9` | Labels, idle chip — the old grey `--primary`, repurposed |
| INFO / SELECTED | `--color-info` / `--color-selected` | `#5fbdb0` (= `--primary`) | `#2f9e90` | Selection, focus, active state |
| TEXT | `--color-text` | `#ffffff` | `#000000` | Body |
| BG | `--color-bg` | `#000000` | `#ffffff` | Page |
| SURFACE | `--bg-elev` | `#22232d` | `#ffffff` | Cards, header |

```css
/* BAD */
color: #00ff00;

/* GOOD */
color: var(--color-positive);
```

**Still do not invent new green/red or any third hue.** Only teal (`--primary`) and amber
(`--secondary`) carry meaning, and `--color-critical` stays monochrome as an escalation step above
ordinary negative — that's what keeps "critical" reading as more severe than a routine loss. Always
still pair color with signed formatters or WIN/LOSS text; hue is reinforcement, not the only signal
(colorblind users still need the label/sign).

## Chart / data-viz (candles, heatmaps, signed bars)

Same tokens, not a separate scope anymore. `--color-chart-up` / `--color-chart-down` are plain
aliases of `--primary` / `--secondary` (kept as distinct names only because `chartTheme.ts` reads
them by this name):

| Token | Dark | Light | Use |
|-------|------|-------|-----|
| `--color-chart-up` | `#5fbdb0` (teal) | `#2f9e90` | Candlestick up, signed-bar up (`.abar-fill.up`), heatmap high end |
| `--color-chart-down` | `#d98e5c` (amber) | `#c97a3f` | Candlestick down, signed-bar down (`.abar-fill.down`), heatmap low end |

Not red/green — colorblind-safer, and avoids the "hue signals profit" trap the no-green/red rule
exists to prevent. Applies everywhere now: `chartTheme.ts`, `.abar-fill.up`/`.down`, heatmap
intensity functions (e.g. `sessions/page.tsx`'s `heatBg`), `.up`/`.down` text, `.chip.up`/`.down`/`.warn`,
`button.primary`/`.secondary`, focus rings.
