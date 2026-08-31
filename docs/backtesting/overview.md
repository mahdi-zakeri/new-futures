# Backtesting overview

**Status:** IMPLEMENTED engine + UI. Not the same as [replay](historical-replay.md).

**Code:** `app/trading/backtest.py`. HTTP under `/api/v1/trading/backtests*`. UI `/backtests`.

## Inputs

symbol, kline series in STORE or fetched, strategy_id, fee, slippage, capital, warmup, config override.

## Outputs (verified keys)

total_return, net_profit, win_rate, profit_factor, expectancy, averages, max_drawdown, sharpe, sortino, number_of_trades, fees/funding/slippage_paid, long/short_performance, by_session, by_regime, by_dow, by_hour, monthly_returns, equity_curve (downsampled), trades, versions.

Recovery factor, consecutive wins/losses: check payload — consecutive streaks **UNKNOWN** unless present on the result dict (do not claim). Sortino/Sharpe **IMPLEMENTED**.

## Fill model

Bar loop; not full lifecycle. Liquidity assumed 70 without book. See [execution-model](execution-model.md).

## Reproducibility

Stores strategy/feature/risk versions and `assumptionsVersion` in the result JSON. Dataset version: **MISSING**. In-memory `STORE.backtests` (lost on restart). v2 defaults `news_enabled=False` so live STORE news does not leak into the run.

