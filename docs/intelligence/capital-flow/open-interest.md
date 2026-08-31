# Open interest

**Status:** PARTIAL. Snapshot `holdVol` mapped to `openInterest`. Velocity needs two worker cycles (`STORE.flow_oi_prev`).

Price + OI matrix (hypothesis, not fact):

| Price | OI | Hypothesis |
|-------|----|------------|
| ↑ | ↑ | NEW_POSITIONING_EXPANSION |
| ↓ | ↑ | INCREASING_POSITIONING_PRESSURE |
| ↑ | ↓ | POSSIBLE_SHORT_COVERING_OR_CLOSE |
| ↓ | ↓ | POSSIBLE_LONG_CLOSING_OR_LIQUIDATION |

Without liquidations, covering vs new risk stays a hypothesis (`SHORT_COVERING_HYPOTHESIS` / `LONG_CLOSING_HYPOTHESIS`), never a confirmed squeeze.
