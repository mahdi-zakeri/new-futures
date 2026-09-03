# Components

There is **no** Shadcn kit. The design system is CSS primitives + a few `lib/` modules. Contract names below map to what exists; missing rows are [DESIGN_DEBT.md](DESIGN_DEBT.md) — extract before inventing a parallel widget.

For each: purpose, when / when not, variants, a11y.

## CSS primitives (use these)

### MetricCard → `.kpi` inside `.kpis` / `.kpis6`

- **Purpose:** One labeled figure.
- **Use:** Overview strips (dashboard, performance, portfolio).
- **Not:** Long explanations (use `.card`).
- **Variants:** Default; 4-col `.kpis` vs 6-col `.kpis6`.
- **Required:** Label in `span`, value in `strong`. `title` for formula.
- **Responsive:** Stacks at 768px (corrected 2026-08-30 — this previously said 900px, which didn't match `globals.css`'s actual `@media (max-width: 768px)` rule; code is the source of truth, doc was stale).
- **A11y:** Label text visible; value not color-only.

### FilterBar / Tabs → `.toolbar`

- **Purpose:** Mode switch, refresh, filters.
- **Use:** Every analytical page.
- **Not:** Primary page title.
- **Variants:** Button; active `className="primary"`.
- **A11y:** `type="button"`; selected state in text or `aria-pressed` when adding.

### FilterChip / StatusBadge → `.chip`

- **Purpose:** Tag, severity, session name.
- **Not:** Primary CTA (use `button.primary`).

### ChartToolbar → `.chart-toolbar`

- **Purpose:** Interval, overlays, range badge.
- **Use:** Only with `PriceChart`.
- **A11y:** Buttons have visible labels (1m, 5m), not icon-only.

### ChartCard → `.card` + `PriceChart` / `AnalyticBars`

- **Purpose:** One analytical question per card.
- **Not:** Decorative sparkline without title.

### DataTable / TradeTable → `table` or `RankTable`

- **Purpose:** Compare rows.
- **Use:** Rankings, trades, orders.
- **Not:** Two-field forms.
- **See:** [TABLES.md](TABLES.md)

### Empty / Loading / Error

- Loading: `<p>Loading …</p>` or skeleton later.
- Empty: muted sentence stating the query (period, symbol).
- Error: `<p className="err">`.
- **See:** [EMPTY_LOADING_ERROR.md](EMPTY_LOADING_ERROR.md)

### AlertRow / AlertCard

- **Purpose:** Risk signal list. Severity chip + title + explanation.
- **Use:** `/alerts`, performance alerts tab.
- **Not:** Form validation (use `.err` on the field).
- **See:** [ALERTS.md](ALERTS.md)

### InsightCard

- **Purpose:** Observation + evidence + optional action.
- **Use:** Performance Improve tab pattern.
- **See:** [INSIGHTS.md](INSIGHTS.md)

## `lib/` modules

| Module | When | When not |
|--------|------|----------|
| `RankTable` | Universe ranking | Arbitrary objects |
| `Bar` | 0–100 score meter | PnL |
| `AnalyticBars` | Category magnitude / signed / ratio; optional `onSelect` | Time series (use PriceChart / spark) |
| `PriceChart` | OHLC / replay / signal geometry | KPI spark if SVG spark exists |
| `lib/ui/MetricCard` | KPI strip | Long explanations |
| `lib/ui/EquityCurve` | Closed-trade equity + HWM | Recalculating PnL |
| `lib/ui/DrawdownCurve` | Existing `drawdown` series | Inventing average recovery |
| `lib/ui/MomentumFlowChart` | Signed vol-expansion momentum-flow time series | Category bars (use AnalyticBars) |
| `lib/ui/TradeDetail` | Selected closed trade | Editing fills |
| `lib/ui/AlertRow` / `InsightCard` | Performance alerts / insights | Form validation |
| `lib/ui/PayloadTable` | Opaque exchange JSON | Typed domain tables |
| `lib/ui/SourceBanner` | LIVE / PAPER / BACKTEST / MARKET provenance on trader pages | Color-only badges; blending two books |
| `lib/ui/AppHeader` | Global nav + theme | Page-local tabs |
| `fmt*` in `format.ts` | All new numbers | Ad-hoc `toFixed` |

## Not extracted (do not one-off)

| Contract name | Status | Do instead |
|---------------|--------|------------|
| MetricDelta | CSS `.up`/`.down` + format | No extra component until reused 3× |
| DateRangeSelector | Missing | `.toolbar` selects; then extract |
| RiskStatus | Missing | `.chip` + severity word |
| TradeDetail | **Shipped** `lib/ui/TradeDetail.tsx` | Side panel from existing trade fields |
| Tooltip | `title=` + equity/drawdown hover | Native title; no new library |
| Drawer / Modal | Missing | New page or inline expand; ADR if overlay required |
| Pagination | API offset | Buttons in toolbar when needed |

## New component rule

1. Why existing is insufficient.
2. Tokens + spacing from this system.
3. Reusable in `lib/`.
4. Document here.
5. Design ADR only if it changes interaction language.
