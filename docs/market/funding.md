# Funding

**Status:** PARTIALLY_IMPLEMENTED.

| Piece | Status |
|-------|--------|
| Current funding on ticker | IMPLEMENTED |
| REST funding history / records | client methods exist; worker caches history into `STORE.funding_history` for backtests |
| `score_universe(..., funding_hist_std)` | PARTIAL — scoring still uses current rate; backtest sim uses history |
| `current_funding` feature | IMPLEMENTED (passed into `compute_features`) |
| `funding_average` | PARTIAL = current |
| `funding_change` | PARTIAL = **0** |
| `funding_percentile` | PARTIAL = **50** |
| Universe funding score (weight 0.05) | IMPLEMENTED (cross-section of current rate) |
| `fundingExtreme` flag / `FUNDING_EXTREME` alert | IMPLEMENTED |
| UI `/funding` | IMPLEMENTED (live + history fetch per symbol) |

Soft validation: absolute funding vs cap (`lifecycle_validate` funding rule).
