# Typography

Canonical: [`DESIGN.md`](../../../DESIGN.md). Family: `"Kraken-Product", "IBM Plex Sans", Helvetica, Arial, sans-serif`.

**Figures:** `font-variant-numeric: tabular-nums` on `.kpi strong`, `table`, clocks.

| Role | Size | Weight | Notes |
|------|------|--------|--------|
| Display / KPI value | 20px | 400 (primary KPI 600) | `--font-display` |
| Heading / page title | 17px | 600 | `--font-heading` |
| Body / table | 14px | 400 | `--font-body`, line-height 1.43 |
| Meta / chip / card label | 12px | 600 | Uppercase tracking for labels |
| Brand | 17px bold + 12px muted | | `.brand` |

Do not introduce utility type scales or second display fonts outside DESIGN.md.
