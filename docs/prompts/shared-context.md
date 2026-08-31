# Shared Context — Ourbit Intelligence

Reference this file from all other prompts. Do not duplicate this context.

## Project Overview
Futures trading intelligence dashboard for the Ourbit exchange. Monitors perpetual contracts, scores opportunities, generates signals, and provides paper trading — all read-only with respect to the exchange.

## Architecture
- **Monorepo**: `apps/api` (Python backend) + `apps/web` (Next.js frontend)
- **Databases**: PostgreSQL (persistent), Redis (cache/pubsub), ClickHouse (time-series, optional)
- **AI Layer**: LangChain + OpenRouter, gated behind `ai_enabled` flag. Trading logic NEVER calls LLMs.
- **Exchange Client**: `OurbitClient` in `apps/api/app/ourbit/rest.py` — REST + WS to futures.ourbit.com

## Key Paths

### Backend (`apps/api/app/`)
| Path | Purpose |
|---|---|
| `config.py` | `Settings` via pydantic-settings, loaded from `.env`. `get_settings()` is `@lru_cache` |
| `main.py` | FastAPI app factory, lifespan, auth routes, WebSockets |
| `api/v1.py` | Core `/api/v1/*` routes (markets, rankings, ticker, klines, depth, deals) |
| `api/trading.py` | Signals, strategies, backtests, paper, sessions |
| `api/ai.py` | AI analysis, news, budget, traces |
| `api/news.py` | News feeds, articles, reactions |
| `api/online.py` | Online data policy endpoints |
| `api/replay.py` | Historical replay |
| `storage/memory.py` | `MemoryStore` singleton (`STORE`) — in-process state |
| `storage/persist.py` | `Persistence` class — Redis cache + ClickHouse writes |
| `workers/ingest.py` | `IngestWorker` — ticker polling, kline enrichment, scoring |
| `security/auth.py` | JWT cookie auth (`ourbit_session`), bcrypt |
| `security/deps.py` | `require_user`, `get_client` FastAPI dependencies |
| `analytics/engine.py` | `score_universe()`, feature extraction |
| `trading/strategies.py` | Rule-based strategies — pure functions, NO LLM calls |
| `trading/risk.py` | `RiskConfig`, `validate()`, `geometry()` — deterministic, NO LLM calls |
| `trading/signals.py` | `build_signal()` — signal lifecycle |
| `trading/paper.py` | Paper trading engine |
| `observability/metrics.py` | Prometheus counters/histograms via `prometheus_client` |
| `online/` | Online data policy: scope, gate, budget, registry |
| `ourbit/rest.py` | `OurbitClient`, `OurbitHttpError`, `OurbitDeniedError` |
| `ai/` | AI runtime, agents, budget, cache, circuit breaker, tools |

### Frontend (`apps/web/`)
| Path | Purpose |
|---|---|
| `app/layout.tsx` | Root layout with nav bar |
| `app/page.tsx` | Re-exports `dashboard/page` |
| `app/*/page.tsx` | Next.js App Router pages (one per feature) |
| `lib/api.ts` | `api<T>(path)` — fetch wrapper with auth redirect. `IntelRow`, `Scores` types |
| `lib/table.tsx` | `RankTable`, `Bar`, `fmtPct` — shared table components |
| `lib/PriceChart.tsx` | Candlestick chart |
| `lib/candles.ts` | Kline data formatting |
| `lib/indicators.ts` | Technical indicator calculations |
| `lib/time.ts` | Time formatting utilities |

### Infrastructure
| Path | Purpose |
|---|---|
| `docker-compose.yml` | postgres, redis, clickhouse, api, worker, web, prometheus, proxy-lan |
| `infra/postgres/init.sql` | Schema bootstrap |
| `infra/clickhouse/init.sql` | ClickHouse tables |
| `.env` | Environment variables (never commit secrets) |

## Databases

### PostgreSQL (`database_url`)
Tables: `contracts`, `scores`, `alerts`, `users`, `audit`
ORM: raw SQL via `asyncpg` (no SQLAlchemy)

### Redis (`redis_url`)
Key patterns:
- `intel:universe` — all scored symbols (JSON, 300s TTL)
- `intel:alerts` — alert list (JSON, 300s TTL)
- `intel:trading` — signals, paper, activity, flow, news, AI usage (JSON, 300s TTL)
- `ticker:{symbol}` — individual ticker cache
- Pub/Sub channel: `intel` (publishes "updated")

### ClickHouse (`clickhouse_url`)
Tables: `ourbit.klines`, `ourbit.ticker_snapshots`
Used for historical data archival and backtesting.

## Security Rules

1. **`write_paths_denied`** — The `OurbitClient` middleware blocks private order endpoints. The API never submits, cancels, or modifies exchange orders. This is a hard safety boundary.
2. **Browser never calls Ourbit directly** — All exchange data flows through the backend. The frontend only talks to `/api/*` and WebSocket endpoints.
3. **Cookie-based auth** — JWT in `ourbit_session` HttpOnly cookie. `require_user` dependency protects endpoints.
4. **Rate limiting** — `slowapi` at 120 req/min default, 10/min for login.
5. **Security headers** — `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.

## Anti-Patterns
- Never call `OurbitClient` from frontend code
- Never add LLM calls to `strategies.py`, `risk.validate()`, `risk.geometry()`, or `analytics/engine.py` scoring
- Never store secrets in code — use `.env` and `Settings`
- Never bypass `write_paths_denied` — this is the safety boundary that prevents accidental order submission
- Never mutate `STORE` directly from route handlers without going through `persist.hydrate_store()`
- Never use `memory_store=True` in production

## Conventions
- Python 3.11+, use `from __future__ import annotations`
- FastAPI with `Depends()` for DI, `APIRouter` for grouping
- Frontend: Next.js 14 App Router, React 18, TypeScript, vanilla CSS (no Tailwind)
- Frontend data fetching: `api<T>()` from `lib/api.ts`
- All new features must include Prometheus metrics in `observability/metrics.py`
- Logging via `logging.getLogger("ourbit.<module>")`
