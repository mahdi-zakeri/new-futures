# Market structure

**Status:** PARTIALLY_IMPLEMENTED. Mix of backend ranges, intel tags, and **client-side** chart S/R.

| Concept | Backend | Historically reproducible | Notes |
|---------|---------|---------------------------|--------|
| Swing high/low | PARTIAL | yes if using same series | Analytics `structure` swings; replay inspect keys mention swing_high/low but features use `range_high_N` / `range_low_N` |
| HH/HL/LH/LL | PARTIAL | yes | Intel tags TRENDING_UP/DOWN / RANGING |
| BOS / CHOCH | MISSING | — | Not named in code |
| Support / resistance | PARTIAL | chart-only | `apps/web/lib/indicators.ts` `supportResistance`; not the signal engine |
| Liquidity (book) | IMPLEMENTED | yes at snapshot | spread, depth, imbalance |
| Breakout / retest / pullback | PARTIAL | yes for close vs range | `breakout_up` / `breakdown` = close vs prior range (current bar excluded from `range_high_N`). Continuation strategy has PULLBACK setup. No dedicated retest detector |
| Compression / expansion | PARTIAL | yes | ATR ratio, activity range_expansion, Hour4 range in opportunity |
| Chart AI structure | EXPERIMENTAL | **no** (LLM) | `CHART_STRUCTURED` task |

Rule-based structure used in strategies: EMA trend, breakout_up, range lookbacks (10/20/50).

AI-assisted structure must not be an entry trigger.
