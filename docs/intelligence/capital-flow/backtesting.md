# Backtesting

`run_backtest(..., flow_enabled=True|False)`.

When on, `score_flow` runs on the **sliced** window only (no live STORE OI/tape) — look-ahead of the live book is forbidden.

Ablation extra runs: `flow_enabled`, `flow_disabled`, `flow_require_inflow`, `flow_block_extreme_leverage`.

Kline-only history cannot ablate true OI/CVD/liquidation components; those stay UNAVAILABLE. Do not interpret ON vs OFF as proof that “more indicators help”.
