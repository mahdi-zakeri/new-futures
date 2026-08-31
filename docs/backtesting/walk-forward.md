# Walk-forward

**Status:** IMPLEMENTED `walk_forward(symbol, kl, strategy_id, is_bars, oos_bars)`.

Returns per-window IS/OOS metrics, means, `robustness` `LOW_ROBUSTNESS` | `OK`.

There is **no** automatic parameter search inside IS. If you sweep params, you must only fit on IS yourself — the helper does not enforce a train/search split beyond the window cut.

60/20/20 as a product preset: **MISSING** (caller chooses bar counts).
