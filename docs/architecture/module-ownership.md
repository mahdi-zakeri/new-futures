# Module Ownership

> Which module owns what. Responsibility boundaries. Who to ask about what.

## Module Map

### `apps/api/app/main.py`
**Owner**: @mahdi
**Responsibility**: Application factory, lifespan management, middleware, health checks, WebSocket fanout
**Key patterns**: `create_app()` creates FastAPI instance, `lifespan()` manages worker + AI + hydrate tasks

### `apps/api/app/config.py`
**Owner**: @mahdi
**Responsibility**: All application settings, env var parsing, computed properties
**Key class**: `Settings(BaseSettings)` — single source of truth for all config

### `apps/api/app/api/`
**Owner**: @mahdi
**Responsibility**: HTTP route definitions
| File | Prefix | Purpose |
|------|--------|---------|
| `v1.py` | `/api/v1` | Market data, alerts, watchlists, account, system |
| `trading.py` | `/api/v1/trading` | Signals, strategies, backtests, paper, performance, activity, flow, vol expansion |
| `ai.py` | `/api/v1/ai` | AI analysis, news, research, feedback |
| `news.py` | `/api/v1/news` | News feed endpoints |
| `online.py` | `/api/v1/online-data` | Online data policy management |
| `replay.py` | (replay routes) | Historical replay sessions |

### `apps/api/app/ai/`
**Owner**: @mahdi
**Responsibility**: AI intelligence layer — sidecar pattern, not in main path
| File | Purpose |
|------|---------|
| `runtime.py` | `AiRuntime` — main orchestrator, queue consumer, analysis methods |
| `provider.py` | `OpenRouterProvider` — LLM API client with structured output |
| `queue.py` | `AiQueue` — priority-based job queue with max depth |
| `budget.py` | `Budget` — daily USD cap + RPM throttle |
| `circuit.py` | `CircuitBreaker` — trips after consecutive failures, auto-recovers |
| `cache.py` | `TtlCache` — TTL-based response cache |
| `context.py` | Context builder for AI prompts |
| `prompts.py` | System prompt definitions |
| `policy.py` | AI decision policy (CONFIRMED/CONFLICT/WATCH/NEWS_ALERT) |
| `priority.py` | Symbol prioritization for AI queue |
| `tasks.py` | Task specifications (COIN_MARKET_ANALYSIS, SIGNAL_CONTEXT, etc.) |
| `tools.py` | Utility functions for AI context |
| `schemas.py` | Pydantic schemas for structured AI output |

### `apps/api/app/trading/`
**Owner**: @mahdi
**Responsibility**: Rule-based trading logic — signals, strategies, backtests, paper trading
| File/Dir | Purpose |
|----------|---------|
| `pipeline.py` | `evaluate_universe()` — main signal generation loop |
| `signals.py` | Signal merge, dedup, lifecycle management |
| `lifecycle.py` | Signal state machine (CREATED → ACTIVE → CLOSED) |
| `lifecycle_run.py` | `advance_store()` — tick-by-tick signal progression |
| `lifecycle_policy.py` | `LifecyclePolicy` — timeout, target, risk rules |
| `paper.py` | Paper position tracking, PnL calculation |
| `backtest.py` | Backtest engine, walk-forward, sensitivity, ablation, sweep |
| `features.py` | Technical feature computation from klines |
| `risk.py` | `RiskConfig` — position sizing, SL/TP calculation |
| `describe.py` | Human-readable signal descriptions |
| `health.py` | Strategy health scoring |
| `sessions.py` | Trading session windows (ASIA, LONDON, NEW_YORK) |
| `strategies.py` | Strategy catalog and evaluation functions |
| `session_analytics.py` | Session-based analytics dashboard |
| `lifecycle_analytics.py` | Signal performance and validation metrics |
| `research.py` | Event study, pattern analogues |
| `intelligence.py` | Intelligence provider abstraction |
| `activity/` | Market activity acceleration engine |
| `flow/` | Capital flow analysis engine |
| `vol_expansion/` | Volatility expansion scanner |
| `performance/` | Trader performance analytics |

### `apps/api/app/ourbit/`
**Owner**: @mahdi
**Responsibility**: Ourbit exchange API client
| File | Purpose |
|------|---------|
| `rest.py` | `OurbitClient` — all HTTP methods, write deny enforcement |
| `ws.py` | WebSocket client for real-time data |
| `signing.py` | HMAC request signing |
| `clients.py` | Client factory/initialization |

### `apps/api/app/storage/`
**Owner**: @mahdi
**Responsibility**: Data persistence and caching
| File | Purpose |
|------|---------|
| `memory.py` | `MemoryStore` (STORE) — in-process singleton |
| `persist.py` | `Persistence` — Redis cache + ClickHouse insert |

### `apps/api/app/security/`
**Owner**: @mahdi
**Responsibility**: Authentication and authorization
| File | Purpose |
|------|---------|
| `auth.py` | JWT create/read, password hashing, cookie name |
| `deps.py` | FastAPI dependencies: `require_user`, `get_client` |

### `apps/api/app/online/`
**Owner**: @mahdi
**Responsibility**: Online data policy gate — controls all outbound HTTP
| File | Purpose |
|------|---------|
| `gate.py` | `authorize()` — request authorization before HTTP |
| `policy.py` | `allow()` — policy evaluation, mode/symbol/source checks |
| `scope.py` | Context manager for online scope |
| `registry.py` | Feature registration |
| `budget.py` | Hourly/daily request/byte budgets |
| `schema.py` | Data type mapping for paths |
| `exceptions.py` | `OnlineDeniedError` |

### `apps/api/app/news/`
**Owner**: @mahdi
**Responsibility**: News ingestion, classification, reaction scoring
| File | Purpose |
|------|---------|
| `engine.py` | `poll_sources()` — RSS fetch + processing pipeline |
| `sources.py` | RSS source management |
| `analyzer.py` | Article analysis |
| `sentiment.py` | Sentiment scoring |
| `signals.py` | News signal generation |
| `context.py` | News context for AI |
| `reactions.py` | Market reaction scoring |
| `events.py` | Event extraction |
| `normalize.py` | Data normalization |
| `language.py` | Language detection |

### `apps/api/app/workers/`
**Owner**: @mahdi
**Responsibility**: Background data ingestion
| File | Purpose |
|------|---------|
| `ingest.py` | `IngestWorker` — ticker poll, kline enrich, micro enrich, news poll |

### `apps/web/`
**Owner**: @mahdi
**Responsibility**: Next.js frontend dashboard
- 25+ pages in `apps/web/app/*/page.tsx`
- API URLs configured via `API_INTERNAL_URL`
- Auth: cookie-based, same as backend

### `infra/`
**Owner**: @mahdi
**Responsibility**: Infrastructure configuration
| Path | Purpose |
|------|---------|
| `postgres/init.sql` | PostgreSQL schema |
| `clickhouse/init.sql` | ClickHouse schema |
| `prometheus.yml` | Prometheus scrape config |
| `proxy_lan_forward.py` | VPN proxy forwarding |

## Decision Authority

For any module change, the owner (@mahdi) makes final decisions. When working across module boundaries:

| Interface | Owner follows |
|-----------|--------------|
| api/ → ai/ | ai/ owner rules (runtime, queue, budget) |
| api/ → storage/ | storage/ owner rules (STORE shape, Redis keys) |
| ai/ → ourbit/ | ourbit/ owner rules (write deny, signing) |
| api/ → online/ | online/ owner rules (gate, policy) |
| api/ → trading/ | trading/ owner rules (signals, lifecycle) |

## Last Updated

2026-08-26 | @mahdi
