<!-- Updated: 2026-08-26 -->

# Code Map

> Every module's responsibility in 1-2 lines. Use this to understand what each file does without reading the code.

## Backend: `apps/api/app/`

### Entry Points

| File | Responsibility |
|------|---------------|
| `main.py` | FastAPI app factory, lifespan (starts ingest worker + hydrate loop + AI worker), auth routes, CORS, rate limiting, WebSocket proxy. |
| `worker_main.py` | Standalone ingest worker (no HTTP). Runs `IngestWorker.run()` directly. |
| `config.py` | Pydantic `Settings` model. All env vars live here. Properties for interval maps, list splits, feature flags. |

### `ourbit/` — Exchange Client

| File | Responsibility |
|------|---------------|
| `rest.py` | `OurbitClient`: async HTTP client for Ourbit contract REST. Signs private requests, enforces `write_paths_denied`, handles 429/backoff. |
| `signing.py` | HMAC-SHA256 request signing for Ourbit API. `contract_sign()`, `sorted_query_string()`. |

### `analytics/` — Scoring Engine

| File | Responsibility |
|------|---------------|
| `engine.py` | Pure-function scoring engine: `score_universe()`, `score_row()`, indicators (EMA, RSI, ATR, z-scores, percentile ranks). No I/O. |
| `alerts.py` | Alert emission from scored rows: `VOLATILITY_SPIKE`, `VOLUME_ANOMALY`, `BREAKOUT`, `BREAKDOWN`, `MOMENTUM_ACCELERATION`, `FUNDING_EXTREME`, `TREND_START`. |

### `trading/` — Strategy, Risk, Lifecycle

| File | Responsibility |
|------|---------------|
| `strategies.py` | Versioned rule strategies. `STRATEGIES` catalog, `evaluate_all()` runs all strategies against all symbols. Pure deterministic functions. |
| `risk.py` | `RiskConfig` dataclass, `geometry()` for entry/SL/TP, `validate()` for position sizing and exposure checks. Never places orders. |
| `signals.py` | `build_signal()`: creates signal dict from strategy evaluation + risk geometry. Attaches lifecycle state. |
| `lifecycle.py` | State machine: CREATED → VALIDATING → VALID → WAITING_ENTRY → TRIGGERED → ACTIVE → closed. Pure state transitions. |
| `lifecycle_hits.py` | Price hit detection: `entry_hit()`, `trailing_stop()`, `resolve_bar_exit()`, `r_multiple()`. |
| `lifecycle_outcomes.py` | Finalize closed signals: `finalize_outcome()`, `update_excursions()`. |
| `lifecycle_policy.py` | `LifecyclePolicy` config (trailing stop, bar exit rules, TP behavior). |
| `lifecycle_validate.py` | Rule evaluation within lifecycle: `evaluate_rules()`. |
| `lifecycle_analytics.py` | Analytics over lifecycle transitions (win rate, R:R distribution). |
| `lifecycle_run.py` | Run lifecycle tick: advance all active signals one step. |
| `lifecycle_version.py` | Lifecycle version constants. |
| `paper.py` | Simulated paper trading: `empty_book()`, `paper_fill()`, `paper_mark()`. Never calls Ourbit. |
| `backtest.py` | Event-driven backtest using same feature/strategy/risk functions as live. Not a forecast. `assumptionsVersion` 2 = next-bar fill, VIP-0 maker/taker, funding, isolated liq. |
| `backtest_sim.py` | Pure fee/slip/funding/liquidation/sizing helpers. No I/O. |
| `contract_specs.py` | Merge minVol/volUnit/fee/listing onto STORE.contracts (does not classify leverage tiers). |
| `funding_ingest.py` | Paginate Ourbit funding history into STORE.funding_history. |
| `replay.py` | Historical replay with virtual clock. Calls `mtf.slice_completed()` for data integrity. |
| `features.py` | Deterministic OHLC/order-flow features plus USDT-notional volume family (`compute_features()`). Reuses `analytics.engine` indicators. |
| `regime.py` | Market regime classification: `primary_regime()`, `ema_trend()`, `regime_tags()`. |
| `mtf.py` | Multi-timeframe analysis: `analyze_timeframes()`, `enrich_klines()`, `slice_completed()`. |
| `sessions.py` | Trading session detection: `session_for_ts()`, `active_sessions()`, `allowed()`. |
| `describe.py` | Human-readable descriptions of signals/evaluations. |
| `research.py` | Research/backtest analysis helpers. |
| `pattern_discovery_jobs.py` | Subprocess launcher for `scripts/pattern_discovery.py`. File-backed RUNNING/DONE/FAILED status; never runs discovery on the API event loop. |
| `session_analytics.py` | Analytics grouped by trading session. |
| `pipeline.py` | End-to-end scoring pipeline orchestration. |
| `intelligence.py` | Intelligence output aggregation. |
| `versions.py` | Version constants: `FEATURE_VERSION`, `RISK_VERSION`, `LIFECYCLE_VERSION`, `STRATEGY_CATALOG_VERSION`. |

### `trading/activity/` — Market Activity (تحرک)

| File | Responsibility |
|------|---------------|
| `engine.py` | Activity scoring engine: orchestrates per-timeframe activity computation. |
| `score.py` | Individual symbol activity scoring rules. |
| `rank.py` | Rank symbols by activity score. |
| `schema.py` | Pydantic schemas for activity data. |
| `events.py` | Activity event emission (breakouts, volume spikes). |

### `trading/flow/` — Capital Flow

| File | Responsibility |
|------|---------------|
| `engine.py` | Flow scoring engine: aggregates trade-level data into flow signals. |
| `score.py` | Individual symbol flow scoring rules. |
| `rank.py` | Rank symbols by flow score. |
| `events.py` | Flow event emission. |
| `schema.py` | Pydantic schemas for flow data. |
| `gates.py` | Flow gate conditions (blocks signals against flow direction). |

### `trading/vol_expansion/` — Volatility Expansion

| File | Responsibility |
|------|---------------|
| `engine.py` | Volatility expansion detection engine. |
| `leverage.py` | Per-symbol maxLeverage → leverageTier + minRelevantRangePct. Cached in STORE.contracts. |
| `score.py` | Individual symbol expansion scoring. |
| `metrics.py` | Expansion metrics computation (ATR ratio, Bollinger squeeze, etc.). |
| `rank.py` | Rank symbols by expansion score. |
| `schema.py` | Pydantic schemas for expansion data. |

### `trading/performance/` — Trader Performance Analytics

| File | Responsibility |
|------|---------------|
| `engine.py` | Performance snapshot for one source (`paper` or `live`). Never blends the two books. |
| `closed.py` | Closed trade analysis (win rate, avg R:R, streak analysis). |
| `rr.py` | Risk:reward distribution analysis. |
| `behavior.py` | Trading behavior patterns (overtrading, revenge trading, etc.). |
| `metrics.py` | Performance metric computation (Sharpe, Sortino, max drawdown). |
| `ourbit_live.py` | Fetch live positions/trades from Ourbit (read-only). |
| `capital_risk.py` | Capital-at-risk over real Ourbit closed history only. Never reads `STORE.paper`. |
| `insights.py` | Generate human-readable performance insights. |
| `alerts.py` | Performance-based alerts (consecutive losses, drawdown breach). |

### `ai/` — AI Sidecar (NEVER in main path)

| File | Responsibility |
|------|---------------|
| `runtime.py` | AI runtime lifecycle: `get_runtime()`, `run_worker()`. Coordinates all AI tasks. |
| `gate.py` | Pre-flight gate: budget check, policy check, conflict detection before AI calls. |
| `budget.py` | Daily cost tracking, request rate limiting, model pricing. |
| `policy.py` | Controls which symbols/tasks the AI can analyze. |
| `priority.py` | Request priority queue for AI tasks. |
| `context.py` | Build context payload for AI prompts (market data, scores, history). |
| `prompts.py` | Prompt templates for different AI tasks. |
| `provider.py` | OpenRouter API provider wrapper. |
| `tools.py` | STORE read helpers for `runtime.research()` (not LangChain tools). |
| `tasks.py` | AI task definitions (market analysis, news summary, etc.). |
| `schemas.py` | Pydantic schemas for AI inputs/outputs. |
| `cache.py` | AI response caching (avoid duplicate calls). |
| `circuit.py` | Circuit breaker for AI provider failures. |
| `queue.py` | Async task queue for AI requests. |
| `news/` | Thin re-exports of `app.news.*` for the sidecar. |

### `news/` — News Pipeline

| File | Responsibility |
|------|---------------|
| `engine.py` | News ingestion engine: polls RSS, normalizes, scores sentiment. |
| `fetch.py` | RSS feed fetching with retry and dedup. |
| `sources.py` | News source registry and configuration. |
| `normalize.py` | Normalize raw news items to standard schema. |
| `sentiment.py` | Sentiment scoring (rule-based + optional AI). |
| `analyzer.py` | News article analysis (entity extraction, categorization). |
| `events.py` | News event detection (earnings, regulation, partnership). |
| `reactions.py` | Market reaction detection after news events. |
| `signals.py` | Generate trading signals from news (informational only). |
| `impact.py` | Impact scoring: how much a news item might affect a symbol. |
| `context.py` | Build news context for AI prompts. |
| `alerts.py` | News-based alerts. |
| `dedupe.py` | Article deduplication (URL + content similarity). |
| `entities.py` | Entity extraction (symbols, protocols, people). |
| `gates.py` | News gate conditions (can block strategy evaluation). |
| `language.py` | Language detection and translation. |
| `schema.py` | Pydantic schemas for news data. |

### `workers/` — Ingest Worker

| File | Responsibility |
|------|---------------|
| `ingest.py` | `IngestWorker`: polls Ourbit ticker, enriches top-N with klines/depth/deals, runs scoring, persists results. Core data pipeline. |

### `storage/` — Persistence

| File | Responsibility |
|------|---------------|
| `persist.py` | `Persistence` class: Redis cache, Postgres persist, ClickHouse inserts, `hydrate_store()` for cross-process sync. |
| `memory.py` | `MemoryStore`: in-memory dict store for tests. `STORE` singleton. All data structures (tickers, klines, intel, signals, etc.). |

### `security/` — Auth & Security

| File | Responsibility |
|------|---------------|
| `auth.py` | JWT token creation/reading, httpOnly cookie management, `COOKIE` constant. |
| `deps.py` | FastAPI dependencies: `get_client()`, `require_user()`. |

### `observability/` — Metrics & Monitoring

| File | Responsibility |
|------|---------------|
| `metrics.py` | Prometheus metrics: request latency, ingest duration, scoring duration. |
| `usage.py` | Usage tracking: API calls per user, endpoint popularity. |
| `host.py` | Host-level metrics (CPU, memory, disk). |
| `deps.py` | Observability dependencies. |

### `online/` — Online Data Policy

| File | Responsibility |
|------|---------------|
| `policy.py` | Master policy rules: which sources allowed, budget limits, symbol/timeframe filters. |
| `gate.py` | Gate check: `check_online()` before any external data fetch. |
| `scope.py` | Scope resolution: filter symbols/timeframes/features per request. |
| `registry.py` | Registry of all declared data sources and capabilities. |
| `budget.py` | Budget tracking: hourly/daily request and byte limits. |
| `schema.py` | Pydantic schemas for online policy. |
| `exceptions.py` | `OnlineDeniedError`: thrown when policy blocks a fetch. |

### `domain/` — Domain Models

| File | Responsibility |
|------|---------------|
| `models.py` | Pydantic models: `Ticker`, `Candle`, `Trade`, `OrderBookLevel`, `OrderBook`, `Contract`, `FundingRate`. |

### `api/` — API Routers

| File | Responsibility |
|------|---------------|
| `v1.py` | Main API router: `/v1/intel/*`, `/v1/market/*`, `/v1/account/*` endpoints. |
| `ai.py` | AI analysis endpoints: `/v1/ai/*`. |
| `news.py` | News endpoints: `/v1/news/*`. |
| `online.py` | Online data policy endpoints: `/v1/online/*`. |
| `replay.py` | Historical replay endpoints: `/v1/replay/*`. |
| `trading.py` | Trading endpoints: signals, backtests, paper trading, performance. |

## Frontend: `apps/web/`

### Layout & Config

| Path | Responsibility |
|------|---------------|
| `app/layout.tsx` | Root layout, providers, sidebar navigation. |
| `app/page.tsx` | Root page (redirects to dashboard). |
| `next.config.ts` | Next.js config with API rewrites to FastAPI. |

### Page Routes (37 routes)

| Route | Purpose |
|-------|---------|
| `/dashboard` | Main intelligence dashboard (scored universe + alerts). |
| `/markets` | Market overview with sorting/filtering. |
| `/chart` | Interactive TradingView-style chart. |
| `/analytics` | Analytics deep-dive (scoring breakdown). |
| `/activity` | Market activity (حرکت) monitor. |
| `/flow` | Capital flow visualization. |
| `/leverage` | Exchange max-leverage category directory (click through to vol-expansion). |
| `/funding` | Funding rate monitor across symbols. |
| `/signals` | Active and historical trading signals. |
| `/positions` | Live Ourbit positions (read-only). Paper book is `/portfolio`. |
| `/portfolio` | Standing paper-simulation book (not live, not backtest). |
| `/performance` | Trader performance: LIVE ACCOUNT vs PAPER SIMULATION tabs (never blended). |
| `/backtests` | Backtest runner and results list. |
| `/backtests/[id]` | Individual backtest result detail. |
| `/discovery` | Trigger/poll `pattern_discovery.py` and promote one survivor to `/strategies`. |
| `/discovery` | Pattern-discovery research job: launch CLI subprocess, poll, promote one candidate into Strategies. |
| `/ai` | AI analysis interface. |
| `/news` | News feed with sentiment. |
| `/online` | Online data policy management. |
| `/alerts` | Alert center (all alert types). |
| `/orders` | Order history (read-only from Ourbit). |
| `/account` | Account settings (auth, preferences). |
| `/replay` | Historical replay player. |
| `/login` | Authentication page. |
| `/` | Root redirect to `/dashboard`. |

### Shared UI

| Path | Responsibility |
|------|---------------|
| `lib/api.ts` | Authenticated `api<T>()` fetch wrapper. |
| `lib/format.ts` | Canonical financial display (`fmtMoney`, `fmtPct`, `fmtR`, …). |
| `lib/table.tsx` | `RankTable`, `Bar`, legacy `fmtPct`. |
| `lib/AnalyticBars.tsx` | Semantic horizontal bars. |
| `lib/PriceChart.tsx` | Candle chart + viewport. |
| `lib/ui/SourceBanner.tsx` | LIVE / PAPER / BACKTEST / MARKET source banner. |

## Infrastructure

| File | Responsibility |
|------|---------------|
| `docker-compose.yml` | Full stack: postgres, redis, clickhouse (profile), api, worker, proxy-lan, web, prometheus (profile). |
| `docker-compose.vps.yml` | VPS deployment variant. |
| `infra/postgres/init.sql` | Postgres schema initialization. |
| `infra/clickhouse/init.sql` | ClickHouse schema initialization. |
| `infra/prometheus.yml` | Prometheus scrape config. |
| `infra/proxy_lan_forward.py` | Forwards loopback proxy to Docker network. |
