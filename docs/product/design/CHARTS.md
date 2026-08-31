# Charts

Every chart answers **one** analytical question. Do not pick a type for variety.

Page implementation notes: [docs/frontend/charts.md](../../frontend/charts.md) (`/chart`, overlays, UTC+3:30 display).

## Approved types

| Question | Pattern | Existing |
|----------|---------|----------|
| Price over time | Time series / candles | `PriceChart` |
| Equity / performance over time | Line | SVG spark on `/performance` or PriceChart |
| Drawdown | Line/area; negative obvious (`--color-negative`) | Spark + KPI; extend carefully |
| Signed flow / acceleration vs baseline | Signed area (teal above zero, amber below) | `lib/ui/MomentumFlowChart` |
| Category comparison / ranking | Horizontal bars | `AnalyticBars` `mode="magnitude"` or `"signed"` |
| Composition | Stacked bar; pie only if ≤4 parts and labeled | Avoid pie |
| Distribution (PnL, R) | Histogram / `AnalyticBars` buckets | Prefer bars over custom canvas |
| Correlation, MAE/MFE, risk vs return | Scatter | **Not built** — do not fake with a line |
| Long vs short | Direct comparison (two bars or two KPIs) | `AnalyticBars` signed / two kpis |

## Required chrome

- **Title** (question, not “Chart”)
- **Purpose** in muted one-liner if non-obvious
- **Axes / units** (price, R, USDT, %)
- **Tooltip** or hover readout (`title` or chart legend)
- **Empty:** “No equity series yet.”
- **Loading:** parent page loading state
- **Responsive:** full width; toolbar wraps; no horizontal page-scroll steal (`.chart-wrap`)
- **Theme:** tokens only. Light mode: `html[data-theme="light"]`. Charts use CSS variables.

## Trading analytics (permanent)

- **Equity:** clean line.
- **Drawdown:** negative periods obvious.
- **PnL / R distribution:** distribution, not a pie of “vibes.”
- **MAE/MFE / risk vs return:** scatter when implemented.
- **PnL by symbol:** ranked horizontal bars (`AnalyticBars`).
- **Long vs short:** comparison, same scale.
- **By time:** ordered time axis.

`AnalyticBars` `mode="ratio"` uses warn/down for high ratios — keep that mapping; do not recolor per page.
