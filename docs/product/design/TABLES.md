# Tables

Optimize scanning, comparison, numeric alignment, density.

## Rules

| Column kind | Align | Format |
|-------------|-------|--------|
| Text, symbol | Left | `.sym` for symbols |
| Numeric, price, qty, PnL, R, % | Right (`th`/`td` style or wrap) | `lib/format.ts` |
| Status | Left or center | `.chip` + text |
| Dates | Left | Consistent timezone display (product: UTC+3:30 on charts) |

`globals.css` currently left-aligns all `th`. **New tables:** set `text-align: right` on numeric columns (inline or a `.num` class if extracted). Tracked as debt for `RankTable`.

- Tabular nums already on `table`.
- Default **do not** show 30 columns. Progressive disclosure: summary table → detail route.
- Sort/filter: toolbar + optional column header; match [FILTERS.md](FILTERS.md).
- Row hover uses slightly lighter row — keep it subtle.
- Density: 9px 6px cells, 13px font. Do not switch to “comfortable” padding on one page.

## Trade explorer

Follow `/performance` trades table: symbol link to chart, signed net, R, leverage. Missing MFE/MAE → `—` (`MISSING`), never invent.
