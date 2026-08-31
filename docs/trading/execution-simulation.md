# Execution simulation

**Status:** PARTIALLY_IMPLEMENTED.

| Factor | Live paper / replay | Backtest |
|--------|---------------------|----------|
| Fee | yes | yes |
| Slippage | yes | yes |
| Spread gate | yes if depth | **skipped** (NO_BOOK_LIQUIDITY_SCORE=70) |
| Latency | none (next event) | none |
| Partial fills | TP fractions only | full bar fill |
| Intracandle SL/TP | AMBIGUOUS_EXIT | conservative-ish bar path in lifecycle; backtest simpler |
| Maker/taker split | MISSING | MISSING |
| Policies Conservative/Optimistic/Neutral | MISSING as named modes | MISSING |

`write_paths_denied` lists Ourbit private order URLs — simulation cannot “accidentally” hit them from this service.
