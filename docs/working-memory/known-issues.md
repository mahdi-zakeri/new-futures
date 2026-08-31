# Known Issues

> Active bugs, tech debt, and workarounds. Remove when resolved.

## P1-HIGH

### Vol Expansion Performance Stub Returns Empty Data
- **Description**: `performance_stub()` in vol expansion returns hardcoded empty response instead of real historical tracking
- **Affected files**: `apps/api/app/trading/vol_expansion/engine.py` (the `performance_stub` function)
- **Workaround**: None — feature is informational only
- **Opened**: 2026-08-26

### No WebSocket Auto-Reconnect in Frontend
- **Description**: `/v1/intel/ws`, `/ws/markets`, `/ws/alerts` connections drop silently on network interruption. Frontend does not attempt reconnection.
- **Affected files**: `apps/web/app/*/page.tsx` (all pages consuming WebSocket)
- **Workaround**: Manual page refresh
- **Opened**: 2026-08-25

## P2-MEDIUM

### Hydrate Loop Runs in API Process
- **Description**: When `run_ingest_in_api=true`, both ingest worker and hydrate loop run inside the API process. In docker-compose production mode these are split, but dev mode combines them, causing potential memory pressure.
- **Affected files**: `apps/api/app/main.py:58-77`
- **Workaround**: Set `RUN_INGEST_IN_API=false` and run worker separately in dev
- **Opened**: 2026-08-24

### News Source Health Not Persisted
- **Description**: `STORE.news_sources` tracks RSS source health in memory only. Restart loses health history.
- **Affected files**: `apps/api/app/storage/memory.py:41`, `apps/api/app/storage/persist.py:124`
- **Workaround**: None needed for current scale
- **Opened**: 2026-08-23

### AI Cache Has No Eviction Beyond TTL
- **Description**: `TtlCache` uses pure TTL expiry. Under high query diversity, cache may consume unbounded memory before TTL expires.
- **Affected files**: `apps/api/app/ai/cache.py`
- **Workaround**: Monitor `ai_usage.cacheHits` and restart if memory grows
- **Opened**: 2026-08-22

## P3-LOW

### CORS Allows Multiple Origins
- **Description**: `cors_origins` is comma-separated string. In production, should be single origin.
- **Affected files**: `apps/api/app/config.py:14`, `apps/api/app/main.py:101`
- **Workaround**: Set `CORS_ORIGINS` to single value in production `.env`
- **Opened**: 2026-08-20

### Session Secret Default Is Insecure
- **Description**: `session_secret` defaults to `"dev-only-change-me-please-use-32bytes"`. If not overridden in production, sessions are trivially forgeable.
- **Affected files**: `apps/api/app/config.py:18`
- **Workaround**: Must override `SESSION_SECRET` env var in production
- **Opened**: 2026-08-10

### Replay Sessions Not Persisted to Redis
- **Description**: `STORE.replay_sessions` lives in memory only. Process restart loses all replay state.
- **Affected files**: `apps/api/app/storage/memory.py:31`
- **Workaround**: None — replay is session-scoped
- **Opened**: 2026-08-15

## Last Updated

2026-08-26 | @mahdi
