# Regime engine

Tags (a symbol may have several):

TREND_UP, TREND_DOWN, RANGE, HIGH_VOLATILITY, LOW_VOLATILITY, BREAKOUT, BREAKDOWN, MOMENTUM_UP, MOMENTUM_DOWN, VOLUME_ANOMALY, UNKNOWN

Trend rule (configurable conceptually via EMA spans already in the feature snapshot):

- UP: EMA9 > EMA21 > EMA50 and EMA21 slope > 0
- DOWN: inverse
- else RANGE

Breakout: close above prior N-bar high, relative volume ≥ threshold, bullish close.

Does not replace `classify_regime` in the scanner; it adds a parallel, strategy-facing tag set.
