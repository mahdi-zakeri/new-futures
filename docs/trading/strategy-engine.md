# Strategy engine

Catalog (versioned JSON configs):

- `momentum_breakout_long` v1.2
- `momentum_breakdown_short` v1.2
- `mean_reversion` v1.1
- `mtf_trend_continuation` continuation:v1.0 — hierarchical 4h/1h/15m continuation, LONG and SHORT from one function ([spec](../strategies/mtf-trend-continuation.md))
- user-built AND-rules via POST `/api/v1/trading/strategies`

Every evaluation returns `passed` / `failed` / `warnings` plus `RULE_CONFIDENCE_SCORE` = mean of binary/clipped condition weights × 100.

`mtf_trend_continuation` scores differently: it is a **layered ladder**, not a flat AND-list. A hard failure stops the ladder and returns `NO_SIGNAL`; soft failures only warn and reduce a **grouped** `RULE_SCORE` (`Σ group_cap × satisfied_fraction`, capped at 100). It also returns `setup`, `quality`, `signalTier`, `groupScores` and per-layer `conditions`, and it carries `geometry` (structural stop) plus `lifecyclePolicy` overrides on the signal. Both score kinds are satisfied-rule strength, never P(profit).

MTF confirmation uses `15m` vs `1h` when both kline series exist. Missing TF → failed condition, not a guessed trend.

Values that need an order book (spread, `liquidity_class`, imbalance) are treated as `NEUTRAL` when depth is absent, so a kline-only backtest degrades instead of silently refusing every bar.
