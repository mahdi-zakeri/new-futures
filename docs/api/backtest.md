# Backtest APIs

| Method | Path |
|--------|------|
| POST | `/api/v1/trading/backtests` |
| GET | `/api/v1/trading/backtests` |
| GET | `/api/v1/trading/backtests/{bid}` |
| POST | `/api/v1/trading/backtests/walk-forward` |
| POST | `/api/v1/trading/backtests/sensitivity` |
| POST | `/api/v1/trading/backtests/ablation` |
| POST | `/api/v1/trading/backtests/sweep` |
| GET | `/api/v1/trading/compare` |
| GET | `/api/v1/trading/research/events` |
| POST | `/api/v1/trading/research/query` |
| GET | `/api/v1/trading/research/analogues/{symbol}` |

Results include `assumptionsVersion` (2 = current cost/fill model). Missing field on stored rows means v1. Body: optional `makerFee` / `takerFee` / `leverage`; `fee` still forces a single rate. Defaults: Ourbit VIP 0 maker 2 bps / taker 5 bps, slippage 8 bps. Old result **values** are not recomputed.

