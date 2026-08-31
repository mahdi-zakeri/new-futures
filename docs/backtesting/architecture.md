# Backtest architecture

Event-driven on **completed** bars. Decision uses `klines[:i]`; fill at bar `i` open ± slippage. Same `compute_features`, `evaluate_all`, `geometry` as live. Extra TFs go through `mtf.slice_completed`.

Costs: VIP-0 maker/taker, 8 bps slip default, funding at settleTime (not `i % 8`). Isolated margin + liquidation. Never zero-cost.

Outputs: return, win rate, profit factor, expectancy, Sharpe, Sortino, drawdown, fees, funding, session and regime segments, equity curve, trade ledger, `assumptionsVersion`.

Walk-forward: in-sample / out-of-sample windows, `LOW_ROBUSTNESS` if OOS rarely profitable.

Sensitivity: small grid of ATR stop × volume threshold — robustness, not max historical profit.
