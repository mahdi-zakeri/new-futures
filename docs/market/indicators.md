# Indicators (feature catalog)

**Status:** IMPLEMENTED in `app/trading/features.py` + helpers in `app/analytics/engine.py`. Version `FEATURE_VERSION = technical:v1.6`.

All are **rule-based**, historically reproducible on a closed series. Not AI.

| Name | Source | Lookback (typical) | Strategy use |
|------|--------|--------------------|--------------|
| SMA | `sma` / volume_sma | 20 | RVOL denom |
| EMA 9/21/50/200 | `ema` | 9–200 | trend, continuation |
| RSI | `rsi` | 14 | momentum / MR |
| ROC | `roc` | short | momentum |
| ATR / ATR% | `atr_pct` | 14 | stops, chase |
| Bollinger mid/upper/lower / %b | mean ± k·std | 20 | MR target hint |
| MACD hist | `macd_hist` | intel engine | opportunity, not all strategies |
| ADX-like | `adx_like` | intel | opportunity |
| Relative volume | last USDT notional / SMA20 (`kl.amount`) | 20 | min_relative_volume (default 1.5) |
| Volume z / percentile | last 20 | 20 | activity / flags |
| Volatility ratio | ATR / prior ATR | 14+ | activity, expansion |
| Breakout_up / breakdown | close vs prior range_high/low | 20 | momentum breakout |
| Order book imbalance / spread | depth snapshot | now | risk max_spread |
| Funding | ticker | now | block_funding_against |

**Not implemented as engine features:** VWAP, Stochastic, classic ADX (only adx_like), Ichimoku, Supertrend.

**Normalization:** scores 0–100 are either cross-sectional (opportunity) or tanh/percentile (activity). Raw features stay in native units.

**Minimum bars:** `build_snapshot` requires ≥25 closes.
