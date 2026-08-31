# Financial data display

Canonical formatters: `apps/web/lib/format.ts`. Use them on **new** UI. Legacy pages (e.g. `RankTable` last price raw) are debt.

Missing values: **—** (`MISSING`). Never `0` as a fake missing. Never invent stops/MFE.

| Metric | Function | Example | Precision |
|--------|----------|---------|-----------|
| Account equity / cash | `fmtUsd` | `$10,000.00` | 2 dp, `$`, no `+` |
| PnL, fees, funding | `fmtMoney` | `+$1,248.42` / `-$428.20` | 2 dp, `$`, thousands |
| ROI, win rate, drawdown | `fmtPct` | `64.2%` | 1 dp (ratio in) |
| 24h market change | `fmtPctMarket` | `1.20%` | 2 dp |
| R multiple | `fmtR` | `+2.35R` | 2 dp + `R` |
| Leverage | `fmtLeverage` | `10x` | integer + `x` |
| Price / qty | `fmtPrice` / `fmtQty` | `1.2345` | 4 dp default |
| Duration | `fmtDurationSec` | `12m` / `2h 5m` | minutes |
| Score 0–100 | `fmtScore` | `72` | integer |
| Counts | `String(n)` | `12` | integer, never `12.0` |

Signed color: `signedClass(n)` → `.up` / `.down` **and** the sign in the string.

Do not mix `1`, `1.0`, and `1.00` for the same metric across screens.

Timezone: chart docs use UTC+3:30 display. Epoch seconds from API — format consistently per surface; do not mix locale strings on one table.
