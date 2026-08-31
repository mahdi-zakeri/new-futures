# Playbook: Production Incident Response

> Step-by-step for diagnosing and resolving production issues.

## Severity Levels

| Level | Description | Response Time |
|-------|-------------|--------------|
| P0 | Dashboard completely down | Immediate |
| P1 | Data not updating (stale scores) | < 1 hour |
| P2 | Specific feature broken | < 4 hours |
| P3 | Cosmetic issue | Next sprint |

## Diagnosis Steps

### 1. Check Service Health
```bash
# API health
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready

# Full system status (includes Redis, PG, CH, AI)
curl -b "ourbit_session=<token>" http://localhost:8000/api/v1/system
```

Expected response includes:
- `api: "up"`
- `status: "ok"` (or `"degraded"`)
- `universe: <number>` — should be >0 if ingest is running
- `scored: <number>` — should be >0 if scoring is working
- `databases: { redis, postgres, clickhouse }` — each should be `"ok"`

### 2. Check Docker Containers
```bash
docker compose ps
docker compose logs api --tail=50
docker compose logs worker --tail=50
docker compose logs redis --tail=20
```

### 3. Check Redis
```bash
docker compose exec redis redis-cli ping
docker compose exec redis redis-cli info memory
docker compose exec redis redis-cli dbsize
docker compose exec redis redis-cli get intel:universe | head -c 200
```

### 4. Check PostgreSQL
```bash
docker compose exec postgres psql -U ourbit -d ourbit -c "SELECT count(*) FROM signals"
docker compose exec postgres psql -U ourbit -d ourbit -c "SELECT count(*) FROM backtest_runs"
```

### 5. Check ClickHouse (if enabled)
```bash
docker compose exec clickhouse clickhouse-client -d ourbit -q "SELECT count() FROM ourbit.ticker_snapshots"
docker compose exec clickhouse clickhouse-client -d ourbit -q "SELECT max(ts) FROM ourbit.ticker_snapshots"
```

### 6. Check AI Status
```bash
curl -b "ourbit_session=<token>" http://localhost:8000/api/v1/ai/status
```

Look for:
- `enabled: true/false`
- `status: "READY"/"UNAVAILABLE"`
- `circuitOpen: true/false`
- `queueDepth: <number>`
- `spendToday: <number>`

## Common Issues and Fixes

### Issue: Universe Scored = 0 (P1)
**Symptoms**: `/health/ready` shows `scored: 0`
**Likely cause**: Ourbit API unreachable or online data policy blocking
**Diagnosis**:
```bash
docker compose logs worker --tail=100 | grep -i "denied\|error\|skip"
```
**Fix**:
1. Check `ONLINE_DATA_MODE` env var — should be `"full"` in production
2. Check Ourbit API status: `curl https://futures.ourbit.com/api/v1/contract/ping`
3. Check API key: `OURBIT_API_KEY` must be non-empty for private endpoints

### Issue: Redis Connection Refused (P0)
**Symptoms**: API starts but returns empty data, hydrate fails
**Diagnosis**:
```bash
docker compose logs api --tail=20 | grep "redis"
```
**Fix**:
```bash
docker compose restart redis
# Wait 5 seconds for API to reconnect
sleep 5
curl http://localhost:8000/health/ready
```

### Issue: AI Circuit Open (P2)
**Symptoms**: AI endpoints return 503, `circuitOpen: true`
**Likely cause**: OpenRouter API issues or rate limiting
**Diagnosis**:
```bash
curl -b "ourbit_session=<token>" http://localhost:8000/api/v1/ai/cost
# Check failures count
```
**Fix**: Wait for circuit auto-recovery (60 seconds). If persistent, check OpenRouter status.

### Issue: WebSocket Disconnects (P2)
**Symptoms**: Dashboard stops receiving live updates
**Likely cause**: Network issue or auth token expired
**Diagnosis**: Check browser console for WebSocket errors
**Fix**: Refresh page. If persistent, check `dashboard_auth_required` setting.

### Issue: High Memory Usage (P2)
**Symptoms**: Container OOM, slow responses
**Diagnosis**:
```bash
docker stats
docker compose exec redis redis-cli info memory
```
**Fix**:
1. Check Redis `maxmemory` — default 128MB
2. Check STORE size: `universe` should be <1000 symbols
3. Restart API/worker: `docker compose restart api worker`

## Post-Incident

After resolving any P0/P1 incident:

1. Update `docs/working-memory/known-issues.md` with the incident
2. Check if any tests need to be added to prevent recurrence
3. Update this playbook if the resolution involved steps not documented here

## Emergency Contacts

| Service | Port | Health Check |
|---------|------|--------------|
| API | 8000 | `curl http://localhost:8000/health` |
| Web | 3000 | `curl http://localhost:3000` |
| Redis | 6379 | `docker compose exec redis redis-cli ping` |
| PostgreSQL | 5432 | `docker compose exec postgres pg_isready` |
| ClickHouse | 8123 | `curl http://localhost:8123/ping` |

## Last Updated

2026-08-26 | @mahdi
