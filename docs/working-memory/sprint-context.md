# Sprint Context

> Current iteration context: goals, constraints, dependencies.

## Sprint: AI Stabilization & Production Hardening

**Period**: 2026-08-20 → 2026-09-03 (2 weeks)

### Goals
1. AI sidecar passes production readiness checklist (budget, circuit breaker, caching verified)
2. Vol expansion scanner accuracy improved with real performance tracking
3. Frontend WebSocket reconnection implemented
4. ClickHouse enabled in VPS deployment

### Constraints
- Single developer (@mahdi)
- Ourbit API rate limits: must respect online data policy gate
- OpenRouter costs: `max_ai_cost_per_day=10.0` budget cap
- VPS: Docker Compose only, no Kubernetes
- No order placement — dashboard is read-only by design

### Dependencies
- **Ourbit API**: Public endpoints always available. Private endpoints require `OURBIT_API_KEY` + `OURBIT_API_SECRET` configured.
- **OpenRouter**: AI features require valid `OPENROUTER_API_KEY`. Without it, AI status is `UNAVAILABLE` but trading continues.
- **Redis**: Required for cross-process state sync. Without Redis, `memory_store=true` uses in-memory only (single process).
- **PostgreSQL**: Used for persistence of signals, strategies, backtests, AI audits. Non-blocking — app starts without it.
- **ClickHouse**: Optional historical analytics. Disabled by default (`clickhouse_enabled=false`).

### Definition of Done
- [ ] All AI endpoints return meaningful data with `ai_enabled=true`
- [ ] Circuit breaker trips and recovers correctly
- [ ] Frontend reconnects within 5 seconds of WebSocket drop
- [ ] VPS deployment has ClickHouse running and ticker_snapshots inserting
- [ ] All existing tests pass: `pytest apps/api/tests/`

### Test Commands
```bash
# Run all tests
cd apps/api && pytest tests/ -v

# Run specific test suites
pytest tests/test_deny_writes.py -v   # Write path deny verification
pytest tests/test_ai.py -v            # AI runtime tests
pytest tests/test_online.py -v        # Online data policy tests
pytest tests/test_engine.py -v        # Scoring engine tests
```

## Last Updated

2026-08-26 | @mahdi
