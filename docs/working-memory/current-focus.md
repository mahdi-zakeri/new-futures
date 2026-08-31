# Current Focus

> What we're working on right now. Updated at sprint boundaries.

## Active Work

### AI Intelligence Layer Stabilization
- **Status**: active
- **Started**: 2026-08-20
- **Goal**: Ensure AI sidecar production readiness — budget caps, circuit breaker, cache hit rates
- **Key files**: `apps/api/app/ai/runtime.py:67-428`, `apps/api/app/ai/budget.py`, `apps/api/app/ai/circuit.py`
- **Progress**: Queue, budget, circuit breaker implemented. Need load testing and edge case hardening.

### Volatility Expansion Scanner Polish
- **Status**: active
- **Started**: 2026-08-18
- **Goal**: Improve signal scoring accuracy, add performance history tracking
- **Key files**: `apps/api/app/trading/vol_expansion/engine.py`, `apps/api/app/trading/vol_expansion/rank.py`
- **Progress**: Core engine operational. Performance stub is placeholder — needs real tracking.

## Blocked

### ClickHouse Historical Analytics
- **Blocked by**: Deployment config — ClickHouse profile not enabled in default compose
- **Impact**: `apps/api/app/storage/persist.py:195-231` — ticker_snapshots insert is no-op when CH unavailable
- **Workaround**: Set `CLICKHOUSE_ENABLED=true` and `docker compose --profile clickhouse up`

## Next Up (Queue)

1. **WebSocket reconnection logic** — `apps/web` frontend lacks auto-reconnect for `/v1/intel/ws`
2. **News reaction pipeline** — RSS ingestion works but reaction scoring needs tuning
3. **Live account sync** — History positions fetch works, need periodic background refresh

## Last Updated

2026-08-26 | @mahdi
