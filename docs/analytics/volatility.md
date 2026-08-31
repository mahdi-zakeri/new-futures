# Volatility

Primary unusual-vol detector is **cross-sectional 24h range percentile** plus 7d/30d magnitude from ticker `riseFallRates` (live extra fields, labeled exchange-provided).

Time-series: Hour4 realized vol vs prior window (`vol_increasing`). Persistence: consecutive Hour4 bars above that symbol's 90th range.

BTW_USDT class: range ~100%+ of last → ~100th percentile vs BTC-like 3% ranges.
