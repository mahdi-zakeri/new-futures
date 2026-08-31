# Feature engine

Inputs: ticker universe, optional klines (Min15/Min60/Hour4/Day1), depth, deals, funding history std.

Price: ROC 1h/4h/1d, acceleration, distance from 24h high/low.

Vol: 24h range percentile, realized vol, Parkinson, ATR%, persistence of high-range Hour4 bars.

Volume: universe percentile, vs SMA(20) on Min60.

Momentum: ROC blend + RSI(14) + MACD hist.

Trend: EMA 12/26/50, ADX-like, swing HH/HL.

Order flow: deal T=1 vs T=2, book imbalance.

Funding: |rate| percentile + z vs history.

Liquidity: spread bps, near-mid notional.

All functions are pure in `app/analytics/engine.py`.
