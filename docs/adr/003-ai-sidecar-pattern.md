# ADR 003: AI Sidecar Pattern

> Why AI is a sidecar, not in the main scoring/trading path.

## Status

**Accepted** — 2026-08-10

## Context

The core question: should AI (LLM inference via OpenRouter) be:
1. **In the main path**: Every signal evaluation calls the AI for bias/confirmation
2. **As a sidecar**: AI runs independently, stamps signals asynchronously, never blocks scoring

The scoring engine (`apps/api/app/analytics/engine.py`) and strategies (`apps/api/app/trading/strategies.py`) must remain deterministic. Adding LLM calls would make signal generation non-reproducible, slower, and cost-dependent.

## Decision

AI is a **sidecar** — a separate async worker that:
- Enqueues analysis jobs based on market events
- Processes jobs on its own queue
- Stamps signals with AI context (bias, confidence, recommendation)
- Never blocks or participates in signal generation

## Options Considered

### Option 1: AI in Main Path
- Every `evaluate_symbol()` call includes an LLM call
- **Pro**: AI context always fresh for every signal
- **Con**: 500ms-2s latency per symbol × 40 symbols = 20-80s per cycle. Cost: $0.01-0.10 per cycle. Non-deterministic. Signal generation blocked on AI availability.

### Option 2: AI as Sidecar (chosen)
- AI runs on separate async queue
- **Pro**: Scoring remains fast (<500ms). AI failures don't block trading. Cost controlled via budget. Deterministic scoring.
- **Con**: AI stamps are slightly stale (seconds to minutes). Extra complexity.

### Option 3: AI in Separate Process
- Completely separate microservice
- **Pro**: Full isolation
- **Con**: Overkill for this scale. Adds deployment complexity. Shared STORE is harder.

## How It Works

```
                    ┌──────────────────────────────┐
                    │   IngestWorker (main path)    │
                    │                                │
                    │  tickers → score_universe()    │
                    │  strategies → evaluate_universe │
                    │  signals → merge_signals()      │
                    │                                │
                    │  on_market_tick() ─────────────┼──→ AiQueue.put_nowait()
                    └──────────────────────────────┘   │
                                                        │
                    ┌──────────────────────────────┐   │
                    │   AiRuntime (sidecar)          │   │
                    │                                │◄──┘
                    │  queue.get() → handle_job()    │
                    │  complete() → cache → circuit  │
                    │  store_analysis()              │
                    │  stamp_signal()                │
                    └──────────────────────────────┘
```

## Key Design Decisions

### Budget Cap
- Daily USD cap: `$10.00` (configurable via `max_ai_cost_per_day`)
- RPM throttle: `20 requests/minute` (configurable via `max_ai_requests_per_minute`)
- Implementation: `apps/api/app/ai/budget.py`

### Circuit Breaker
- Trips after 5 consecutive failures
- Auto-recovers after 60 seconds
- When open, all AI requests return `UNAVAILABLE` immediately
- Implementation: `apps/api/app/ai/circuit.py`

### Cache Layer
- TTL-based cache prevents re-querying same context
- Cache key includes: task + symbol + model + prompt_version + context_hash
- Hit rate tracked in `STORE.ai_usage.cacheHits`
- Implementation: `apps/api/app/ai/cache.py`

### Cooldowns
- Per (task, symbol) cooldown prevents flooding
- Configurable per task in `apps/api/app/ai/tasks.py`

## AI Never Affects

- Signal generation (`strategies.py`, `pipeline.py`)
- Risk validation (`risk.py`)
- Position sizing
- Exit decisions
- Scoring weights
- Paper trading execution

## AI Can Affect (Indirectly)

- `signal["aiContext"]` — stamped after generation, read by frontend
- `STORE.ai_analyses` — consumed by `/api/v1/ai/coins/{symbol}/analysis`
- `STORE.ai_news_signals` — consumed by `/api/v1/ai/events`
- Chart markers — displayed on frontend, informational only

## References

- AI runtime: `apps/api/app/ai/runtime.py`
- Queue: `apps/api/app/ai/queue.py`
- Budget: `apps/api/app/ai/budget.py`
- Circuit breaker: `apps/api/app/ai/circuit.py`
- Policy: `apps/api/app/ai/policy.py`
- Tasks: `apps/api/app/ai/tasks.py`

## Last Updated

2026-08-26 | @mahdi
