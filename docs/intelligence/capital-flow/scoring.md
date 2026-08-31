# Scoring

`capitalFlowScore` 0–100: weighted mean of **AVAILABLE** component scores. Missing weights are omitted (`weightMass`).

Default weights (configurable via `STORE.flow_weights`):

| Component | Weight |
|-----------|--------|
| structure | 20 |
| volume | 15 |
| oi | 15 |
| order_flow | 15 |
| spot_futures | 10 |
| funding | 5 |
| liquidations | 5 |
| liquidity | 5 |
| multi_timeframe | 5 |
| multi_exchange | 5 |

UI shows `breakdown` with status, raw, score, weight. Score is **not** P(profit) and **not** a trade.
