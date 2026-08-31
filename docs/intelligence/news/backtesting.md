# Backtesting

`run_backtest(..., news_enabled=True|False)`. Snapshots call `snapshot_news(..., as_of_ts=bar_time)` so future `discovered_at` cannot leak.

Ablation adds `news_enabled` vs `news_disabled` runs (PnL, win rate, expectancy, drawdown, profit factor).

Replay uses `build_snapshot` → same as-of attach.
