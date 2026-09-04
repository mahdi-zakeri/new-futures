<!-- Updated: 2026-08-26 -->

# Error Catalog

> Every error code/message in the codebase, what it means, and how to fix it.

## Ourbit Client Errors

### `OurbitDeniedError`

| Field | Value |
|-------|-------|
| **Source** | `app/ourbit/rest.py` |
| **Message** | `REFUSED: dashboard never sends Ourbit trading or withdrawal requests` |
| **Cause** | A request matched `write_paths_denied` in `config.py`. The app intentionally blocks all Ourbit private order/cancel/leverage endpoints. |
| **Fix** | This is by design. Do not remove the block. If you need order placement, build a separate service with explicit security review. |

### `OurbitHttpError`

| Field | Value |
|-------|-------|
| **Source** | `app/ourbit/rest.py` |
| **Message** | `Ourbit HTTP {status} {url}` |
| **Cause** | Ourbit REST API returned a non-2xx status code. |
| **Fix** | Check `status` code: 429 = rate limited (honor Retry-After), 401 = bad API key, 403 = IP banned, 5xx = Ourbit server error (retry with backoff). |

### `Ourbit 429 — Rate Limited`

| Field | Value |
|-------|-------|
| **Source** | `app/ourbit/rest.py` → HTTP client |
| **Message** | HTTP 429 from Ourbit |
| **Cause** | Too many requests to Ourbit API within the rate limit window. |
| **Fix** | The client honors `Retry-After` header and uses token-bucket pause. Check `ticker_poll_seconds` and `ingest_kline_concurrency` in config. Reduce if hitting limits. |

## Online Policy Errors

### `OnlineDeniedError`

| Field | Value |
|-------|-------|
| **Source** | `app/online/exceptions.py` |
| **Code** | Policy-defined code string (e.g., `FEATURE_DISABLED`, `BUDGET_EXCEEDED`, `SOURCE_BLOCKED`) |
| **Message** | Human-readable denial reason |
| **Cause** | The online data policy gate blocked an external data fetch. This happens when: mode is `offline`, feature is not in allow-list, budget (hourly/daily requests or bytes) is exceeded, source is not in registry, symbol is blacklisted, or min-interval not elapsed. |
| **Fix** | Check `online_data_mode` in config. If mode is `offline`, switch to `cached`, `selective`, or `full`. If budget exceeded, increase `online_data_hourly_requests` / `online_data_daily_requests`. If feature blocked, add to `online_data_features`. The caller should fall back to cache or skip — never retry around the policy. |

## Storage Errors

### Redis Unavailable

| Field | Value |
|-------|-------|
| **Source** | `app/storage/persist.py` → `Persistence.__init__()` |
| **Message** | `redis unavailable: {ExceptionType}` (logged as warning) |
| **Cause** | Redis connection failed at startup. Could be wrong URL, Redis not running, or network issue. |
| **Fix** | Check `REDIS_URL` in env. Ensure Redis is running: `docker compose up redis`. In dev with `MEMORY_STORE=true`, Redis is not needed. When Redis is down, the API serves from `MemoryStore` (stale data). |

### ClickHouse Unavailable

| Field | Value |
|-------|-------|
| **Source** | `app/storage/persist.py` → `Persistence.__init__()` |
| **Message** | ClickHouse connection failed (logged as warning) |
| **Cause** | ClickHouse not running or `CLICKHOUSE_ENABLED=false`. |
| **Fix** | ClickHouse is optional. Enable with `CLICKHOUSE_ENABLED=true` and `docker compose --profile clickhouse up`. Scores still compute from Redis when CH is down. Historical queries will degrade. |

### Redis Hydrate Failure

| Field | Value |
|-------|-------|
| **Source** | `app/main.py` → `_hydrate_loop()` |
| **Message** | `redis hydrate failed` (logged as exception) |
| **Cause** | The periodic hydrate from PG/CH to Redis failed. Could be transient network issue or Redis/PG/CH down. |
| **Fix** | Usually transient — the loop retries every `hydrate_interval_seconds` (default 2s). If persistent, check all database connections. The API continues serving stale Redis data. |

## Ingest Worker Errors

### Ticker Poll Failure

| Field | Value |
|-------|-------|
| **Source** | `app/workers/ingest.py` |
| **Message** | Logged as warning/exception during ingest loop |
| **Cause** | Ourbit ticker endpoint returned error or timed out. |
| **Fix** | Transient — the worker retries on next poll cycle (`ticker_poll_seconds`). If persistent, check Ourbit API status, network connectivity, and API key validity. |

### Kline Enrichment Failure

| Field | Value |
|-------|-------|
| **Source** | `app/workers/ingest.py` |
| **Message** | Logged during kline enrichment for top-N symbols |
| **Cause** | Failed to fetch klines for a specific symbol/interval from Ourbit. |
| **Fix** | Usually transient. Check if the symbol is delisted. The worker continues with other symbols. Reduce `kline_top_n` or `ingest_kline_concurrency` if hitting rate limits. |

## Scoring Engine Errors

### Score Computation Failure

| Field | Value |
|-------|-------|
| **Source** | `app/analytics/engine.py` |
| **Message** | Returns default/zero scores on computation failure |
| **Cause** | Missing or malformed input data (e.g., insufficient klines, NaN values in ticker). |
| **Fix** | Check data quality: ensure ticker has valid fields, klines exist for requested intervals. The engine is fault-tolerant — `clip()`, `_f()` handle edge cases gracefully. |

## Signal Lifecycle Errors

### Signal Validation Failure

| Field | Value |
|-------|-------|
| **Source** | `app/trading/risk.py` → `validate()` |
| **Message** | Returns `valid=False` with reason in `failures` list |
| **Cause** | Signal failed one or more risk checks: max risk per trade exceeded, too many open positions, insufficient liquidity, spread too wide, daily loss limit reached, drawdown limit breached, cooldown active. |
| **Fix** | Check `RiskConfig` parameters in `app/trading/risk.py`. Adjust `max_open_positions`, `max_daily_loss`, `max_drawdown`, or `cooldown_seconds` as needed. This is intentional risk management — do not bypass. |

### Duplicate Signal Blocked

| Field | Value |
|-------|-------|
| **Source** | `app/trading/lifecycle.py` → `DUP_BLOCK` / `PROTECTED_MERGE` |
| **Message** | Signal blocked as duplicate or merged with existing |
| **Cause** | A new signal was generated for a symbol that already has an active signal in the same direction. |
| **Fix** | Intentional — prevents over-concentration. Wait for the existing signal to close or reach TP/SL. |

## AI Sidecar Errors

### AI Budget Exceeded

| Field | Value |
|-------|-------|
| **Source** | `app/ai/budget.py` |
| **Message** | Daily cost limit or request rate limit reached |
| **Cause** | `max_ai_cost_per_day` or `max_ai_requests_per_minute` exceeded. |
| **Fix** | Increase limits in config, or wait for daily reset. AI is a sidecar — trading continues without it. |

### AI Provider Unavailable

| Field | Value |
|-------|-------|
| **Source** | `app/ai/provider.py` → circuit breaker |
| **Message** | OpenRouter API unreachable or returned error |
| **Cause** | OpenRouter outage, wrong API key, or proxy misconfiguration. |
| **Fix** | Check `OPENROUTER_API_KEY` and `openrouter_proxy` in config. The circuit breaker will stop requests temporarily after repeated failures. Trading continues unaffected. |

### AI Gate Denied

| Field | Value |
|-------|-------|
| **Source** | `app/ai/gate.py` |
| **Message** | Pre-flight check failed for AI request |
| **Cause** | AI is disabled (`ai_enabled=false`), budget exceeded, policy blocks the symbol/task, or conflict with ongoing analysis. |
| **Fix** | Check `ai_enabled` and `openrouter_api_key` in config. For policy denials, check `ai/policy.py` rules. This is by design — AI is optional. |

## News Pipeline Errors

### RSS Fetch Failure

| Field | Value |
|-------|-------|
| **Source** | `app/news/fetch.py` |
| **Message** | Logged as warning during news poll cycle |
| **Cause** | RSS feed unreachable, timed out, or returned invalid XML. |
| **Fix** | Transient — retries on next poll cycle (`news_poll_seconds`). Check `news_rss_urls` in config for typos. News is non-critical — scoring continues without it. |

### News Gate Block

| Field | Value |
|-------|-------|
| **Source** | `app/news/gates.py` |
| **Message** | Strategy evaluation blocked by news gate |
| **Cause** | Negative news sentiment or high-impact event detected for a symbol. |
| **Fix** | Intentional — prevents entering positions against bad news. Check `news/gates.py` for specific gate conditions. Can be adjusted in strategy config. |

## Authentication Errors

### Invalid Credentials

| Field | Value |
|-------|-------|
| **Source** | `app/main.py` → login endpoint |
| **Message** | HTTP 401 Unauthorized |
| **Cause** | Wrong `username` or `password`. |
| **Fix** | Check `DASHBOARD_USERNAME` and `DASHBOARD_PASSWORD` in env. Default: `admin` / `change-me`. |

### Session Expired

| Field | Value |
|-------|-------|
| **Source** | `app/security/auth.py` → `read_token()` |
| **Message** | HTTP 401 — invalid or expired JWT cookie |
| **Cause** | JWT in cookie is expired (`session_ttl_seconds` default 86400s) or malformed. |
| **Fix** | User needs to log in again. Check `SESSION_SECRET` hasn't changed (would invalidate all sessions). |

### Auth Required but Disabled

| Field | Value |
|-------|-------|
| **Source** | `app/main.py`, `app/security/deps.py` |
| **Message** | All requests accepted without authentication |
| **Cause** | `DASHBOARD_AUTH_REQUIRED=false`. |
| **Fix** | Intentional for local dev. Set `DASHBOARD_AUTH_REQUIRED=true` in production. |

## Configuration Errors

### Missing Environment Variables

| Field | Value |
|-------|-------|
| **Source** | `app/config.py` → Pydantic `Settings` |
| **Message** | `ValidationError` at startup |
| **Cause** | Required env vars not set or invalid types. |
| **Fix** | Check `.env` file or environment. See `app/config.py` for all fields and defaults. Most have sensible defaults; critical ones: `DATABASE_URL`, `REDIS_URL`, `SESSION_SECRET`. |

### Invalid Ourbit Interval Name

| Field | Value |
|-------|-------|
| **Source** | `app/config.py` → `kline_allowlist`, `interval_map` |
| **Message** | Kline fetch returns empty or error |
| **Cause** | Using `1h`, `1d`, or other non-Ourbit interval names in API calls. |
| **Fix** | Use Ourbit naming: `Min1`, `Min5`, `Min15`, `Min30`, `Min60`, `Hour4`, `Hour8`, `Day1`. The `dashboard_kline_map` translates UI names to Ourbit names. |

## Docker Errors

### Container Fails to Start

| Field | Value |
|-------|-------|
| **Source** | `docker-compose.yml` |
| **Message** | Varies by service |
| **Cause** | Port conflicts (5432, 6379, 8123, 8000, 3000), missing `.env` file, or dependency not ready. |
| **Fix** | Ensure ports are free. Copy `.env.example` to `.env`. Run `docker compose up --build`. Services have `depends_on` for ordering but no health checks — some may need manual restart. |

### Pattern discovery already running

| Field | Value |
|-------|-------|
| **Source** | `app/api/trading.py` → `POST /api/v1/trading/pattern-discovery` |
| **Message** | `A pattern-discovery run is already in progress. Wait for it to finish before starting another.` |
| **Cause** | A previous `scripts/pattern_discovery.py` subprocess is still `RUNNING`. Only one run is allowed so Ourbit public kline fetches are not doubled. |
| **Fix** | Poll `GET /api/v1/trading/pattern-discovery/{jobId}` until `DONE` or `FAILED`, then POST again. |

### Pattern discovery script missing

| Field | Value |
|-------|-------|
| **Source** | `app/trading/pattern_discovery_jobs.py` |
| **Message** | HTTP 503 — `pattern_discovery.py was not found on this API host…` |
| **Cause** | API image/cwd has no `scripts/pattern_discovery.py` and `PATTERN_DISCOVERY_SCRIPT` is unset. |
| **Fix** | Mount `./scripts` (compose) or copy the script into the image (`Dockerfile`). Set `PATTERN_DISCOVERY_SCRIPT` to an absolute path if needed. |

### Pattern discovery job not found

| Field | Value |
|-------|-------|
| **Source** | `app/api/trading.py` → `GET /api/v1/trading/pattern-discovery/{jobId}` |
| **Message** | HTTP 404 — `pattern-discovery job not found` |
| **Cause** | Unknown `jobId`, or jobs dir was wiped. |
| **Fix** | Use `GET /api/v1/trading/pattern-discovery` for recent ids. |

### API Cannot Connect to Postgres

| Field | Value |
|-------|-------|
| **Source** | `apps/api` container |
| **Message** | Connection refused to `postgres:5432` |
| **Cause** | Postgres container not ready or wrong `DATABASE_URL`. |
| **Fix** | In Docker, use `postgresql+asyncpg://ourbit:ourbit@postgres:5432/ourbit`. On host, use `localhost:15432` (mapped port). Ensure `infra/postgres/init.sql` created the schema. |

## Pattern discovery

### Discovery already running (409)

| Field | Value |
|-------|-------|
| **Source** | `app/api/trading.py` → `POST /api/v1/trading/pattern-discovery` |
| **Message** | `A pattern-discovery run is already in progress. Wait for it to finish before starting another.` |
| **Cause** | Only one `scripts/pattern_discovery.py` subprocess is allowed — a second run would double Ourbit public-API load and CPU. |
| **Fix** | Poll `GET /api/v1/trading/pattern-discovery/{jobId}` until DONE/FAILED, then POST again. |

### Discovery script missing (503)

| Field | Value |
|-------|-------|
| **Source** | `app/trading/pattern_discovery_jobs.py` |
| **Message** | `pattern_discovery.py was not found on this API host...` |
| **Cause** | API image/cwd does not contain `scripts/pattern_discovery.py`. |
| **Fix** | Compose mounts `./scripts:/app/scripts`. Or set `PATTERN_DISCOVERY_SCRIPT`. Dockerfile copies the script into `/app/scripts/`. |

### Discovery job not found (404)

| Field | Value |
|-------|-------|
| **Source** | `app/api/trading.py` → `GET /api/v1/trading/pattern-discovery/{jobId}` |
| **Message** | `pattern-discovery job not found` |
| **Cause** | Unknown id, or jobs dir was cleared (ephemeral container without the data volume). |
| **Fix** | List `GET /api/v1/trading/pattern-discovery` for ids still on disk. |
