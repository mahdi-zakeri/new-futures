# UX principles

Permanent. Override only with a design ADR.

### 1 — Signal over decoration

Every element communicates. No ornamental icons, extra borders, or color for “energy.”

### 2 — Information hierarchy

Primary metric (PnL, score, alert severity) dominates. Labels are uppercase 11px muted. Values are tabular and larger (`.kpi strong`).

### 3 — Data density without clutter

Analytical trading product. Prefer comparison-friendly tables and KPI strips over marketing whitespace. Padding is already in `.shell` / `.card` — do not double it.

### 4 — Consistency

Same concept, same control: filters are `.toolbar`; status is `.chip`; signed PnL is `.up`/`.down` + `lib/format.ts`.

### 5 — Progressive disclosure

Overview first (KPIs, top alert). Details on tab, expand, or linked page (`/signals/[id]`, `/chart?symbol=`). Do not dump 30 columns.

### 6 — Explainability

Charts have a question, title, units, and empty copy. No unexplained “AI score” as a trade instruction.

### 7 — Actionable information

When showing analytics, make these answerable: What happened? Why? How significant? What to inspect next (symbol, trade, session)? Optional action — never an order ticket.

### 8 — No visual noise

Avoid extra colors, shadows, animations, and icons. Hairline `--line` is the border language.
