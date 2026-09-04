<!-- Updated: 2026-08-26 -->

# Dependency Map

> What imports what. Use this to understand impact when changing a module.

## Dependency Direction

```
config.py  ←  (everything reads settings)
    │
    ▼
ourbit/    ←  workers/ingest.py (fetches data)
    │
    ▼
storage/   ←  workers/, api/ routers, persist hydrate
    │
    ▼
analytics/ ←  trading/strategies.py, trading/pipeline.py, workers/ingest.py
    │
    ▼
trading/   ←  api/trading.py, api/v1.py, backtest.py, replay.py
    │
    ▼
ai/        ←  api/ai.py (sidecar, never in main path)
    │
    ▼
news/      ←  ai/, trading/strategies.py (gates), api/news.py
```

## Module Dependency Details

### `config.py` — depended on by everything

```
config.Settings ← ourbit/rest.py
                 ← workers/ingest.py
                 ← storage/persist.py
                 ← main.py, worker_main.py
                 ← ai/runtime.py, ai/budget.py, ai/policy.py
                 ← online/policy.py
                 ← news/engine.py
```

### `ourbit/` — exchange client

```
ourbit/rest.py ← workers/ingest.py (ticker poll, kline fetch, depth, deals)
               ← main.py (creates client)
               ← worker_main.py (creates client)
               ← trading/performance/ourbit_live.py (read-only positions)

ourbit/signing.py ← ourbit/rest.py (request signing)
```

### `storage/` — persistence layer

```
storage/persist.py ← main.py (hydrate loop)
                    ← workers/ingest.py (write ticker, kline, depth, deals, intel, alerts)
                    ← api/v1.py (read intel, alerts, ticker, kline)
                    ← api/trading.py (read signals, backtests)

storage/memory.py ← api/ (all routers fall back to STORE when Redis is unavailable)
                   ← main.py (STORE import)
                   ← tests (MEMORY_STORE=true)
```

### `analytics/` — scoring engine (pure functions, no I/O)

```
analytics/engine.py ← trading/features.py (imports indicators: ema, rsi, atr_pct, etc.)
                     ← workers/ingest.py (score_universe)
                     ← trading/backtest.py (score in backtest loop)
                     ← trading/pipeline.py (orchestrates scoring)

analytics/alerts.py ← workers/ingest.py (emit_alerts after scoring)
```

### `trading/` — strategy, risk, lifecycle

```
trading/strategies.py ← api/trading.py (evaluate_all for manual evaluation)
                       ← api/v1.py (evaluate for signal generation)
                       ← trading/backtest.py (evaluate_all in backtest loop)
                       ← trading/pipeline.py (evaluate_all in live pipeline)

trading/risk.py ← trading/signals.py (validate, geometry)
                ← trading/backtest.py (geometry, validate)
                ← api/trading.py (RiskConfig)

trading/signals.py ← api/trading.py (build_signal)
                   ← api/v1.py (signal generation)
                   ← trading/pipeline.py (build_signal in live pipeline)

trading/lifecycle.py ← trading/signals.py (attach_lifecycle)
                     ← api/trading.py (lifecycle transitions)

trading/paper.py ← api/trading.py (paper fill, paper mark)
                 ← main.py (paper book management)

trading/features.py ← trading/backtest.py (compute_features)
                    ← trading/pipeline.py (compute_features)
                    ← analytics/engine.py (imports indicators)

trading/regime.py ← trading/strategies.py (ema_trend, primary_regime)
                  ← trading/backtest.py (regime detection)

trading/mtf.py ← trading/backtest.py (analyze_timeframes, enrich_klines, slice_completed)
trading/backtest_sim.py ← trading/backtest.py (fees, funding, liq, sizing)
trading/funding_ingest.py ← api/trading.py, workers/ingest.py

               ← trading/features.py (TF_MAP)
               ← trading/pipeline.py (MTF analysis)

trading/sessions.py ← trading/strategies.py (session_allowed)
                    ← trading/backtest.py (session_for_ts)
                    ← trading/signals.py (active_sessions)

trading/pattern_discovery_jobs.py ← api/trading.py (POST/GET /pattern-discovery)
                                  → scripts/pattern_discovery.py (subprocess, not an import)
```

### `trading/activity/` — market activity (independent of signal path)

```
trading/activity/engine.py ← api/v1.py (activity rankings)
                           ← workers/ingest.py (activity computation)

trading/activity/score.py ← trading/activity/engine.py
trading/activity/rank.py  ← trading/activity/engine.py
trading/activity/events.py ← trading/activity/engine.py
```

### `trading/flow/` — capital flow (independent of signal path)

```
trading/flow/engine.py ← api/v1.py (flow rankings)
                       ← workers/ingest.py (flow computation)

trading/flow/gates.py ← trading/strategies.py (apply_flow_gates — blocks signals against flow)
trading/flow/score.py ← trading/flow/engine.py
trading/flow/rank.py  ← trading/flow/engine.py
```

### `trading/vol_expansion/` — volatility expansion (informational)

```
trading/vol_expansion/engine.py ← api/v1.py (expansion rankings)
trading/vol_expansion/leverage.py ← workers/ingest.py (contract_detail → STORE.contracts)
trading/vol_expansion/score.py ← trading/vol_expansion/engine.py
trading/vol_expansion/rank.py  ← trading/vol_expansion/engine.py
```

### `trading/performance/` — trader analytics

```
trading/performance/engine.py ← api/trading.py (performance endpoints)
trading/performance/closed.py ← trading/performance/engine.py
trading/performance/rr.py     ← trading/performance/engine.py
trading/performance/behavior.py ← trading/performance/engine.py
trading/performance/metrics.py  ← trading/performance/engine.py
trading/performance/ourbit_live.py ← trading/performance/engine.py (fetches live data)
trading/performance/insights.py    ← trading/performance/engine.py
trading/performance/alerts.py      ← trading/performance/engine.py
```

### `ai/` — sidecar (NEVER in main scoring path)

```
ai/runtime.py ← main.py (lifespan starts AI worker)
              ← api/ai.py (get_runtime for endpoint handlers)

ai/gate.py ← ai/runtime.py (pre-flight check before each AI task)
ai/budget.py ← ai/gate.py (cost tracking)
ai/policy.py ← ai/gate.py (policy enforcement)
ai/context.py ← ai/tasks.py (build prompt context)
ai/prompts.py ← ai/tasks.py (prompt templates)
ai/provider.py ← ai/runtime.py (OpenRouter API calls)
ai/cache.py ← ai/runtime.py (avoid duplicate calls)
ai/circuit.py ← ai/runtime.py (circuit breaker)
ai/queue.py ← ai/runtime.py (task queue)
ai/priority.py ← ai/runtime.py (coin enqueue ranking)
ai/tools.py ← ai/runtime.py (`research()` STORE helpers)
ai/tasks.py ← ai/runtime.py, ai/queue.py (task definitions)
ai/schemas.py ← ai/tasks.py, ai/context.py (data contracts)
```

### `news/` — news pipeline

```
news/engine.py ← workers/ingest.py (news poll in ingest loop)
               ← api/news.py (news endpoints)

news/fetch.py ← news/engine.py (RSS fetching)
news/normalize.py ← news/engine.py (normalize raw items)
news/sentiment.py ← news/engine.py (sentiment scoring)
news/analyzer.py ← news/engine.py (article analysis)
news/events.py ← news/engine.py (event detection)
news/reactions.py ← news/engine.py (market reaction detection)
news/dedupe.py ← news/engine.py (article dedup)
news/entities.py ← news/analyzer.py (entity extraction)
news/language.py ← news/normalize.py (language detection)
news/schema.py ← news/* (data contracts)
news/gates.py ← trading/strategies.py (apply_news_gates — blocks signals against news)
news/signals.py ← news/engine.py (informational signal generation)
news/impact.py ← news/engine.py (impact scoring)
news/context.py ← ai/ (news context for AI prompts)
news/alerts.py ← news/engine.py (news-based alerts)
news/sources.py ← news/engine.py (source registry)
```

### `online/` — data policy gate

```
online/gate.py ← ourbit/rest.py (check before Ourbit fetch)
               ← news/engine.py (check before RSS fetch)
               ← ai/runtime.py (check before AI call)

online/policy.py ← online/gate.py (policy rules)
online/scope.py ← online/gate.py (scope resolution)
online/registry.py ← online/policy.py (source registry)
online/budget.py ← online/gate.py (budget tracking)
online/schema.py ← online/* (data contracts)
online/exceptions.py ← online/gate.py (OnlineDeniedError)
```

### `security/` — authentication

```
security/auth.py ← main.py (login, token creation)
                 ← security/deps.py (read_token)
                 ← api/ (cookie validation)

security/deps.py ← main.py (require_user, get_client)
                 ← api/v1.py (dependency injection)
```

### `api/` — HTTP routers

```
api/v1.py ← main.py (mounts as v1_router)
api/ai.py ← main.py (mounts as ai_router)
api/news.py ← main.py (mounts as news_router)
api/online.py ← main.py (mounts as online_router)
api/replay.py ← main.py (mounts as replay_router)
api/trading.py ← main.py (mounts as trading_router)
```

### Frontend → Backend

```
apps/web/next.config.ts rewrites:
  /api/v1/* → http://localhost:8000/v1/*
  /v1/*     → http://localhost:8000/v1/*

Frontend pages call:
  /v1/intel/rankings     → dashboard, markets, analytics
  /v1/intel/alerts       → alerts page
  /v1/market/ticker      → chart, markets
  /v1/market/kline       → chart
  /v1/trading/signals    → signals page
  /v1/trading/backtests  → backtests page
  /v1/trading/paper      → portfolio page
  /v1/trading/performance → performance page
  /v1/ai/analyze         → ai page
  /v1/news/articles      → news page
  /v1/online/policy      → online page
  /v1/replay/*           → replay page
  /v1/activity/*         → activity page
  /v1/flow/*             → flow page
```

## Cross-Cutting Dependencies

### `orjson` — used everywhere for serialization

```
analytics/engine.py, storage/persist.py, storage/memory.py,
workers/ingest.py, api/v1.py, api/trading.py, ai/context.py
```

### `httpx` — async HTTP client

```
ourbit/rest.py (OurbitClient)
ai/provider.py (OpenRouter calls)
news/fetch.py (RSS fetching)
```

### `redis.asyncio` — async Redis client

```
storage/persist.py (Persistence)
```

### `clickhouse_connect` — ClickHouse client

```
storage/persist.py (Persistence, optional)
```

### `pydantic` — data validation

```
config.py (Settings), domain/models.py (all domain models),
online/schema.py, ai/schemas.py, trading/activity/schema.py,
trading/vol_expansion/schema.py, trading/flow/schema.py, news/schema.py
```
