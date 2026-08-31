# Capabilities

Status as of August 2026, from source.

## CURRENT (IMPLEMENTED)

- Futures ticker universe + opportunity scoring (`score_universe`)
- Rankings / scanner sorts: overall, volatility, momentum, volume, trend, liquidity, funding, anomaly, breakouts, signal
- Kline ingest: Min5, Min15, Min30, Min60, Hour4, Day1 (top N + unusualVol); Min1 watchlist-only
- Depth (top 20) and last ~50 deals for micro features
- Funding rate on ticker; funding *history* API exists, not wired into scores
- OI as ticker `holdVol` snapshot (no velocity until a second snapshot)
- Feature engine (`technical:v1.5`)
- Regime tags + primary regime
- Sessions + session analytics dashboard/heatmap
- Strategies: momentum long/short, MTF continuation, mean reversion, custom AND rules
- Optional activity gates on strategies
- Signal build + lifecycle + paper book
- Replay workspace (closed candles)
- Backtest, walk-forward, ablation, sensitivity, one-at-a-time sweep
- Research: event studies, analogues
- Activity (تحرک) score, boards, matrix, events, `/activity` UI
- Volatility Expansion monitoring (`vol_expansion`, `/vol-expansion`) — regime change vs raw vol
- Alerts (intel + activity) + ack
- Watchlists (in-memory)
- News intelligence (RSS, rule NLP, dashboard `/news`, optional strategy gates; no direct execution)
- Granular online data policy (`app/online/`, `/online`, master switch + per-feature fetch gates)
- Capital flow intelligence (rule-based, `/flow`; score ≠ confidence; optional strategy gates; no liquidations/spot/other venues)
- Granular online data policy (`app/online/`, `/online`, master switch + per-feature fetch gates)
- Observability: Prometheus metrics, `/system`
- Auth: cookie JWT; denied private order paths

## PARTIAL

- Postgres tables for scores/signals/strategies/AI — schema only
- ClickHouse klines — DDL only
- Funding change/percentile features — hardcoded 0 / 50
- OI activity — UNAVAILABLE until previous holdVol cached
- Session-normalized RVOL — UNAVAILABLE until ≥8 samples in cache
- Custom rule builder — AND list only (no OR/NOT/groups)
- Strategy versioning — catalog version string; no DRAFT→PRODUCTION workflow, no PG writes
- Backtest vs live — no full lifecycle, assumed liquidity 70
- Replay — candle mode only
- Chart S/R — client-side swings, not the same as backend `range_high_N`
- Intel WS vs trading overlay — rankings WS exist; activity not a dedicated WS
- `docs/future/ai-extension.md` vs implemented AI — extension plan is outdated relative to `app/ai/`

## NEXT (highest leverage, not implemented)

- Persist signals/backtests/activity history (PG or CH) so API restart and history APIs are real
- Insert klines to ClickHouse; activity history from CH
- OI delta from stored holdVol (already started as `activity_oi_prev`)
- Wire funding history into `funding_change` / z-score
- Confirm Ourbit liquidation endpoint or keep `NOT_SUPPORTED`
- Rebuild web image in the deploy path whenever pages change

## FUTURE

- Live execution (explicit new product; today forbidden)
- Tick replay, Monte Carlo, Bayesian search
- Dataset versioning, experiment registry
- Full visual strategy graph (OR/NOT/nested)
- Prediction/forecast models (explicitly out of current architecture)
- Telegram/email alert channels
- Spot as a first-class market type

## DEPRECATED / do not revive

- Treating `opportunity` or `unusualVol` as “activity”
- `docs/scoring.md` default weights
- IntelligenceProvider.predict as a trading input
- Folding LLM into `evaluate_all`
