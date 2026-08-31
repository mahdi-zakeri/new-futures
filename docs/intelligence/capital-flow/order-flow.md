# Order flow

When `STORE.deals` has ≥8 prints (last ~50 trades on depth-top symbols):

- buy share from Ourbit `T==1`
- delta = (buy − sell) / total

This is **tape approximation**, not reconstructed CVD for the closed bar. Marked AVAILABLE with that caveat in evidence.

No deals → `order_flow` UNAVAILABLE. Never inferred from candle color.
