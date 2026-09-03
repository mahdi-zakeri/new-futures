# Feature engine (rule-based)

Version: `technical:v1.6`

Inputs: Ourbit klines (`Klines`), optional depth + funding.

Each numeric feature is stored as `{name, value, timestamp, symbol, timeframe, calculation_version}`.

Price, ATR, rolling vol percentile, volume SMA/EMA/relative/z-score (USDT notional / `kl.amount`), RSI, ROC, EMA 9/21/50/200, wicks, N-bar breakout confirmation, book imbalance, spread.

`v1.6` switches that volume family from contract count (`kl.vol`) to USDT notional. Missing/zero `amount` is UNAVAILABLE (no `vol` fallback). Thresholds in `VOLUME_RULES` unchanged.

`v1.5` adds, for the continuation strategy: `RSI_slope` (same window pattern as `EMA_slope`), `volume_rel_prev` (previous bar's relative volume, so a re-entry expansion can be measured without re-deriving history), and `range_high_10/20/50` + `range_low_10/20/50` (closed-bar extremes used as structural levels and stop references).

Classifiers (thresholds configurable via `VOLUME_RULES` / strategy config):

- volatility: LOW / NORMAL / HIGH / EXTREME (`ATR / avg ATR`)
- volume: NORMAL / ELEVATED / HIGH / EXTREME
- funding / flow / liquidity labels as specified

Implementation: `app/trading/features.py` reuses `ema`, `rsi`, `roc`, `atr_pct` from `app/analytics/engine.py`.
