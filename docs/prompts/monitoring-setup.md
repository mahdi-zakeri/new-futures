# Prompt: Monitoring & Observability Setup

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Add monitoring, observability, and instrumentation to a feature in the Ourbit Intelligence backend.

## Instructions

1. **Metrics location** — Define all Prometheus metrics in `apps/api/app/observability/metrics.py`.

2. **Metric types** (from `prometheus_client`):
   ```python
   from prometheus_client import Counter, Gauge, Histogram
   
   # Counters — monotonically increasing
   my_feature_requests = Counter("my_feature_requests_total", "Description", ["label"])
   
   # Gauges — current value
   my_feature_depth = Gauge("my_feature_depth", "Description")
   
   # Histograms — distribution of values
   my_feature_latency = Histogram("my_feature_latency_seconds", "Description")
   ```

3. **Instrumentation points**:
   - **Worker cycle**: measure cycle duration, success/failure counts
   - **Ourbit API calls**: latency, error rates (already in `ourbit_api_*` metrics)
   - **Strategy evaluation**: latency per strategy
   - **Signal generation**: count by strategy, invalidation rate
   - **Redis/ClickHouse**: write latency, cache hit/miss

4. **Existing metrics** in `metrics.py`:
   - `ourbit_api_requests_total`, `ourbit_api_request_latency`, `ourbit_api_errors_total`
   - `market_events_total`, `market_event_latency`, `feature_calculation_latency`
   - `alerts_total`, `signals_generated_total`, `signals_invalidated_total`
   - `ai_requests_total`, `ai_request_latency`, `ai_tokens_total`, `ai_cost_usd`
   - `paper_positions`, `paper_unrealized_pnl`
   - `DATA_FRESHNESS_S` (gauge for data staleness)

5. **Usage tracking** — Use `app/observability/usage.py` for tracking endpoint usage patterns.

6. **Health checks** — The app exposes:
   - `/health` — basic OK + universe/scored counts
   - `/health/live` — liveness probe
   - `/health/ready` — readiness probe with data
   - `/metrics` — Prometheus scrape endpoint

7. **Logging** — Use structured logging:
   ```python
   log = logging.getLogger("ourbit.mymodule")
   log.info("event happened", extra={"symbol": symbol, "duration": dt})
   ```

## Constraints
- Metric names must be snake_case with `_total` suffix for counters
- Do not create high-cardinality labels (e.g., don't label by individual symbols)
- Use `Histogram` for latency, `Counter` for events, `Gauge` for current state
- All metrics must be importable from `observability/metrics.py`

## Anti-Patterns
- Creating metrics inside function calls (define at module level)
- Using `print()` instead of `logging`
- High-cardinality labels (symbol names, user IDs)
- Missing `.observe()` or `.inc()` calls at the right code paths
- Logging sensitive data (API keys, tokens, secrets)
