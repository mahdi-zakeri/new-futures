# Filters

Analytical pages share one language:

**Global (nav)** + **local `.toolbar`** + **active `.chip`s** (when a filter is on).

Do not invent a faceted sidebar on one route and dropdowns on another without extracting.

## Common dimensions

Date / range, symbol, side (LONG/SHORT), strategy, setup, result (win/loss), leverage, risk, session.

Live vs paper on `/performance` is a **source toggle** in the same toolbar — not a second nav.

## Behavior

- Default: few filters visible; advanced behind a button or second row.
- Active filters: chip with value; clearing returns to default query.
- URL query params when shareable (`/chart?symbol=`).
- Fetch: pass query to `api()`; loading/empty must mention the active filters.
