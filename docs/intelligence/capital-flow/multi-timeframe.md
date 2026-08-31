# Multi-timeframe

TFs: 1m, 5m, 15m, 30m, 1h, 4h, 1d (same as activity; 1m watchlist-only ingest).

Each TF is scored independently on **closed** bars. `mtfSummary` and `mtfAgree` stamp whether 4h/1h/15m/5m biases agree.

Alignment score from existing `analyze_timeframes` is an optional component when present.
