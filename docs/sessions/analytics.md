# Session analytics

Backtest trades carry `session`. Aggregation is count / net / win rate per session name.

Live KPIs: GET `/api/v1/trading/sessions/dashboard`.

Monitors Asia, London, New York plus overlaps `ASIA_LONDON` and `LONDON_NEW_YORK` (DST via IANA zones).

Compares overlap-tagged rule signals vs London-only / New York-only / Asia-only. Prometheus: `session_open`, `session_overlap_active`, `session_signals`.

