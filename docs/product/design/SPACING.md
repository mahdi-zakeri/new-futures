# Spacing

Canonical scale from [`DESIGN.md`](../../../DESIGN.md): **1, 2, 4, 6, 8, 10, 12, 16, 24**.

| Token | px | Use |
|-------|----|-----|
| `--space-1` | 1 | Hairlines |
| `--space-2` | 2 | Tight gaps |
| `--space-3` | 4 | Micro padding |
| `--space-4` | 6 | Chip / cell pad |
| `--space-5` | 8 | Control padding, toolbar gap |
| `--space-6` | 10 | Compact stacks |
| `--space-7` | 12 | Section gaps, nav |
| `--space-16` | 16 | Block/section margin (`marginTop`/`marginBottom` between stacked cards and sections) |
| `--space-8` | 24 | Card padding, shell rhythm |

**2026-08-30 revision:** `--space-16` was added after an audit of `apps/web/app/*/page.tsx` found `16` was already the single most common raw magic-number spacing value in the codebase (22 occurrences), almost all of them `marginTop`/`marginBottom` between stacked sections — a real, consistently-reached-for gap size the old 12→24 jump didn't cover. Canonized rather than fought; do not revert to snapping 16 down to 12 or up to 24. See `DESIGN_DEBT.md` for the full audit and remaining raw-16 cleanup backlog.

`.shell` max-width **1440px**, centered. Stack grids at **768px**; adjust KPI columns at **1024px**.

Do not invent 7px, 13px, 18px, or 20px when a scale step exists. (16px is no longer forbidden — use `var(--space-16)`, not a raw `16`.)
