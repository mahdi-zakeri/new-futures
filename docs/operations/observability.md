# Observability

**Status:** IMPLEMENTED Prometheus `/metrics` + `/system`.

Includes: market_event_latency, feature_calculation_latency, signals_triggered, paper gauges, session gauges, alerts_total, AI spend/queue (via system/AI status).

**MISSING:** dedicated activity_refresh_latency histogram (may fall under feature latency). Alert channels beyond UI/WS: MISSING (no Telegram).

See [operations/monitoring.md](../operations/monitoring.md) and [runbook](../operations/runbook.md).
