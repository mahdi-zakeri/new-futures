# Transaction costs

Backtest `assumptionsVersion` **2** (2026-08-30). Older stored results have no version field (treat as 1). Values changed; API shape is additive.

| Cost | v2 default | Notes |
|------|------------|--------|
| Maker fee | 0.02% (0.0002) | Ourbit VIP 0 / base tier |
| Taker fee | 0.05% (0.0005) | Entry, stop, liquidation, EOD |
| Take-profit | maker | Limit-style |
| Slippage | 8 bps | Adverse; config override |
| Funding | historical 8h prints | `STORE.funding_history`; signed by side |

Legacy request field `fee` still forces a single rate on both sides. Paper helpers remain a separate 4 bps / 2 bps path until that book is audited.

Request fields: `makerFee`, `takerFee`, `slippage`, `funding` (constant fallback), `leverage`.
