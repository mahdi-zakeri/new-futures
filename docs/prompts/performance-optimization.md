# Prompt: Performance Optimization

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Optimize performance in the Ourbit Intelligence backend or frontend.

## Instructions

### Backend Optimization

1. **Profile first** — Check existing metrics:
   - `market_event_latency` — ingest cycle duration
   - `feature_calculation_latency` — scoring time
   - `signal_generation_latency_seconds` — strategy eval time
   - `DATA_FRESHNESS_S` — data staleness indicator
   - Check `/health` for universe/scored counts

2. **Ingest pipeline** — The hot path is `IngestWorker.cycle()`:
   - Ticker fetch → feature extraction → scoring → Redis cache
   - Optimize: reduce Ourbit API calls, batch operations, parallel fetches
   - Tune: `ticker_poll_seconds`, `score_interval_seconds`, `ingest_kline_concurrency`

3. **Scoring engine** — `analytics/engine.py`:
   - `score_universe()` processes all symbols each cycle
   - Optimize: skip symbols below threshold, cache unchanged scores
   - Tune: `signal_eval_top_n`, `depth_top_n`, `kline_top_n`

4. **Redis cache** — `storage/persist.py`:
   - `intel:universe` and `intel:trading` are written every cycle
   - Optimize: trim payloads, reduce serialization overhead
   - Tune: `redis_cache_max_signals`, `redis_cache_max_activity_symbols`
   - Use `orjson` for all serialization (already the convention)

5. **Memory store** — `storage/memory.py`:
   - `STORE` holds all state in memory
   - Optimize: use `dict` for O(1) lookups instead of list scans
   - Monitor: `len(STORE.tickers)`, `len(STORE.intel)`

### Frontend Optimization

6. **Data fetching** — `lib/api.ts`:
   - Use appropriate polling intervals (don't poll faster than backend updates)
   - Use WebSocket for real-time data (`/v1/intel/ws`)
   - Debounce search/filter inputs

7. **Rendering** — React 18:
   - Use `React.memo()` for expensive list items (only after profiling)
   - Avoid unnecessary re-renders by lifting state appropriately
   - Use `useMemo` for expensive computations on large datasets

8. **Bundle size** — `apps/web/`:
   - No external UI libraries (keep it that way)
   - Lazy-load chart components (`PriceChart`, etc.)
   - Use dynamic imports for heavy client components

## Constraints
- Preserve all Prometheus metrics when optimizing
- Maintain the `IngestWorker` → `STORE` → `persist` → Redis data flow
- Keep `orjson` for serialization
- Don't sacrifice readability for marginal gains
- Profile before and after to prove the improvement

## Anti-Patterns
- Premature optimization without profiling
- Removing error handling to "speed up" code
- Disabling metrics to reduce overhead
- Adding synchronous blocking calls in async code
- Using `json` module instead of `orjson`
