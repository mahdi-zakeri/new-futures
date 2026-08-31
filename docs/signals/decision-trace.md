# Decision trace

**Status:** PARTIALLY_IMPLEMENTED.

Replay: `GET /api/v1/trading/replay/{id}/decision-traces` — feature/strategy/risk snapshots at bar T.

Live signals: `reasons.passed/failed/warnings`, validation history, lifecycle events. Not a single frozen “trace document” table.

Example live reasons (momentum): 15m trend, 1h trend, relative volume, RSI, breakout, liquidity, spread, session, optional activityScore.

AI/news appear as `aiContext` stamps, not as extra PASS rows unless a custom condition references them.

**Store:** memory `STORE.signals` + Redis `intel:trading`. Postgres `signals` unused.
