# Performance (operations)

**Status:** PARTIALLY_IMPLEMENTED.

- Ingest: semaphore 4 on kline/depth fetches; activity recomputes per symbol×TF on kline enrich, not per tick
- 1m klines: watchlist only (rate limits)
- Redis TTL 300s; fat `intel:trading` includes activity (~1–2MB observed)
- Backtest/replay: in-process, single symbol
- Web: `next start` production build

No SLO document. Worker is the bottleneck for universe kline enrich (50 × 6 intervals).
