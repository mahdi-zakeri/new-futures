# Strategy templates

**Status:** IMPLEMENTED as four catalog strategies. Names below map to product language, not extra files.

| Template | Code ID | Good regime | Bad regime | Required data |
|----------|---------|-------------|------------|---------------|
| Breakout | momentum_breakout_long | TREND_UP + breakout_up | RANGE / TREND_DOWN | 15m+1h klines, depth, liquidity |
| Breakdown | momentum_breakdown_short | TREND_DOWN | TREND_UP | same |
| MTF continuation | mtf_trend_continuation | HTF trend + trigger | HTF unavailable, extension too far | 5m/15m/1h/4h |
| Mean reversion | mean_reversion | RANGE, RSI extreme | strong trend + HIGH vol | BB, RSI |
| Volume expansion | PARTIAL | via min_relative_volume | — | RVOL |
| Scalping / swing labels | MISSING | — | — | — |
| News reaction | MISSING | — | — | news feed |
| Liquidation reversal | MISSING | — | — | liquidations |

Risk: all use `RiskConfig` ATR stop/target and min RR. Continuation documents richer TP/trail.
