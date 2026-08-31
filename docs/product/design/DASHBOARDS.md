# Dashboards

A dashboard is **KPI strip + 1–2 cards of the current question**, then links out. It is not a mosaic of every engine.

`/dashboard` today: intel KPIs, not a full movers+news+AI wall ([docs/frontend/dashboard.md](../../frontend/dashboard.md)). Keep new widgets on their own routes (`/activity`, `/flow`, `/news`) unless composing **existing** `.kpi` + `.card` patterns.

## Composition

1. `.kpis` — what matters now
2. Top alert or data-quality line (muted)
3. Primary table or chart
4. Secondary card / tab

Do not add a second global header. Nav is already dense; adding a route requires a real user journey ([docs/frontend/information-architecture.md](../../frontend/information-architecture.md)).
