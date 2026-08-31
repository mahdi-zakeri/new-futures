<!-- Updated: 2026-08-29 -->

# Trading Assistant — Cost & Value Audit

**Read-only audit. No source code, configuration, database, or dependency was modified.** Confirmed at the end via `git status`.

**Tagging (Rule 8):** `FACT` = confirmed by reading code/config, cited `file:line`. `INFERRED` = a conclusion drawn from combining multiple facts (e.g. request-count arithmetic from documented interval + concurrency config). `ESTIMATED` = a rough order-of-magnitude where exact figures aren't derivable but bounds are. `UNKNOWN` = not determinable from this repository — requires production measurement.

**Scope note:** audited repo is `/home/mahdi/w/futures` (project "Ourbit Intelligence" / `home-mahdi-w-futures`). The task prompt referenced a different project (`home-mahdi-w-result-store` at `/home/mahdi/w/result-store`) and a `codebase-memory-mcp` tool; neither exists in this session's context, so this audit used direct code reading instead, per `AGENTS.md`'s own documented fallback. Flag this to the user if a different repository was actually intended.

---

## 1. Executive Summary

The system's read-hot path is a single background worker (`IngestWorker`, `apps/api/app/workers/ingest.py`) that polls the Ourbit exchange on four independent timers and fans data out through in-memory `STORE`, Redis (300s TTL), and optionally ClickHouse. The **strongest, best-evidenced candidate for sustained network cost** is the ticker poll: every `ticker_poll_seconds` (default **2.0s**, `config.py:39`) it fetches the **entire ticker universe in one request** (no per-symbol diffing, no conditional/If-Modified-Since request), unconditionally, forever, whether or not anything changed (`ourbit/rest.py:127-129`, called from `ingest.py:94-98`). That is **~43,200 full-universe fetches/day** by construction — a `FACT`-derived count; the GB/day this represents depends on response payload size, which is not present in code and is therefore `UNKNOWN`. Kline enrichment (up to 50 symbols × 6 intervals every 60s) and micro enrichment (depth+deals for 20 symbols every 10s) are the next two most certain repeating request sources, both similarly UNKNOWN in payload-weighted GB but well-defined in request-count.

Separately, a `proxy-lan` container relays all OpenRouter (AI sidecar) traffic through a host-local VPN proxy (`docker-compose.yml:61-68`, `infra/proxy_lan_forward.py`) — worth checking against the hosting provider's bandwidth metering, since VPN-relayed traffic sometimes counts differently, though nothing in-repo confirms or denies this being the 400GB source.

**No metric exists today that can attribute traffic, storage, or CPU to a specific feature.** Prometheus has 30 defined metrics, of which 8 are dead code (never incremented) and the rest cover job counts/latencies, not bytes-on-the-wire or per-feature resource attribution. This is the single biggest observability gap blocking a real cost/value decision — see §16.

This document produces evidence, not decisions, per the task's instructions.

---

## 2. System Architecture

`FACT` — three processes, three data stores, one exchange:

```
Ourbit REST API (public + private, read-only — write_paths_denied)
        │
        ▼
IngestWorker (apps/api/app/worker_main.py, or in-process when RUN_INGEST_IN_API=true)
        │  4 independent timers: ticker (2s) / kline (60s) / micro (10s) / news (≥300s)
        ▼
STORE (in-memory singleton, apps/api/app/storage/memory.py) ──┬──▶ Redis (300s TTL, cross-process sync)
                                                                └──▶ ClickHouse (ticker_snapshots only; optional, default OFF)
        │
        ▼
FastAPI process (apps/api/app/main.py) — HTTP + 4 WebSocket endpoints, hydrates from Redis when ingest runs elsewhere
        │
        ▼
Next.js dashboard (apps/web) — rewrites /api/v1 → API; never talks to Ourbit directly
```

AI sidecar (`app/ai/`) and news pipeline (`app/news/`) are event-driven consumers layered on top of the same worker cycle, not separate polling loops (see §4, §5).

PostgreSQL (23 tables, `infra/postgres/init.sql`) exists but — per the previous audit and confirmed again here — `apps/api/app/storage/persist.py` contains **zero Postgres writes**; all writes in that file target Redis and ClickHouse only. Where the 23 Postgres tables actually get written (if at all, at runtime) was **not located** in the files read for this audit — flagged as `UNKNOWN`, needs a repo-wide grep for `asyncpg`/`INSERT INTO` beyond `persist.py`.

Compose profiles: ClickHouse (`clickhouse`), Prometheus (`obs`) are both **off by default** (`docker-compose.yml`). The VPS overlay (`docker-compose.vps.yml`) runs only `api`+`web`, everything else gated behind a `full` profile.

---

## 3. Feature Catalog

24 features identified from actual router/module code (not assumed from filenames).

| ID | Name | Category | User-facing? | Online/Background | Key modules | Key APIs | Worker? | DB/Cache |
|---|---|---|---|---|---|---|---|---|
| F1 | Market Scanner / Rankings | Market data | Yes | Both | `analytics/engine.py` | `GET /markets`, `/markets/rankings` | ingest cycle | Redis `intel:universe`, in-mem `STORE.intel` |
| F2 | Symbol Detail (candles/trades/depth/funding/scores) | Market data | Yes | Both (candles/depth/funding can be on-demand REST passthrough) | `ourbit/rest.py` | `/markets/{symbol}/*` | partial (klines/micro cached by worker; funding is live passthrough) | in-mem, Ourbit passthrough |
| F3 | Alerts | Market data | Yes | Background gen, online ack | `analytics/alerts.py` | `/alerts`, `/alerts/ack` | ingest cycle | Redis `intel:alerts` (cap 500), PG `intel_alerts` (write path unconfirmed) |
| F4 | Watchlists | User data | Yes | Online only | — | `/watchlists*` | none | in-mem `STORE.watchlists`, PG `watchlists` (write path unconfirmed) |
| F5 | Account/Positions/Orders (live) | Account | Yes | Online, on-demand | `ourbit/rest.py` private methods | `/account`, `/positions`, `/orders` | none — direct Ourbit call per request | none (live passthrough) |
| F6 | Scoring Settings | Config | Yes | Online | — | `GET/POST /settings/scoring` | none | in-mem `STORE.scoring_weights`, PG `scoring_config` (write path unconfirmed) |
| F7 | System/Ops Dashboard | Internal | Operator | Online | `observability/*` | `/system`, `/system/stats` | none | reads Prometheus/health state |
| F8 | AI Sidecar | Intelligence | Yes (surfaced in UI) | Background (event-driven, not polling) + online triggers | `ai/runtime.py`, `ai/queue.py`, `ai/budget.py`, `ai/circuit.py` | `/api/v1/ai/*` | `run_worker()` consumer loop | Redis `intel:trading` (AI fields), PG `ai_*` tables (audit) |
| F9 | News Pipeline | Intelligence | Yes | Background poll (≥300s, per-source configurable) + online CRUD | `news/engine.py`, `news/fetch.py` | `/api/v1/news/*` | ingest cycle → `enrich_news()` | Redis `intel:trading`, PG `ai_news_*` (write path unconfirmed) |
| F10 | Online Data Policy | Governance | Operator | Online config | `online/gate.py`, `policy.py`, `registry.py`, `scope.py` | `/api/v1/online-data*` | none — gates all fetches | in-mem `STORE.online_overlay` |
| F11 | Replay | Simulation | Yes | Online, CPU-bound on demand | `trading/replay.py` | `/api/v1/trading/replay*` | none (in-process, max 8 concurrent sessions, not persisted) | in-mem only |
| F12 | Trading Overview/Sessions | Market data | Yes | Both | `trading/sessions.py` | `/trading/overview`, `/trading/sessions*` | ingest cycle | in-mem |
| F13 | Activity Board (تحرک) | Analytics | Yes | Background compute-only (reuses cached klines) | `trading/activity/` | `/trading/activity*` | ingest `enrich_klines()` triggers refresh | Redis (capped 80 symbols), in-mem (uncapped history) |
| F14 | Flow Board (Capital Flow) | Analytics | Yes | Background compute-only | `trading/flow/` | `/trading/flow*` | ingest `enrich_klines()` triggers refresh | Redis (capped 80 symbols), in-mem (uncapped history) |
| F15 | Volatility Expansion | Analytics | Yes | Background compute-only, **no live fetch of its own** | `trading/vol_expansion/` | `/trading/vol-expansion*` (13 routes) | ingest `enrich_klines()` triggers refresh | Redis (capped 120 symbols), in-mem (uncapped `oi_hist`) |
| F16 | Strategies & Signal Lifecycle | Trading logic | Yes | Background overlay tick every cycle + online CRUD | `trading/strategies.py`, `signals.py`, `lifecycle.py`, `pipeline.py` | `/trading/strategies*`, `/trading/signals*` | ingest `_trading_overlay()` | Redis `intel:trading` (cap 200 signals), PG `signals`+lifecycle tables (write path unconfirmed) |
| F17 | Paper Trading | Trading logic | Yes | Background mark-to-market + online | `trading/paper.py` | `/trading/positions*`, `/trading/paper` | ingest `_trading_overlay()` | in-mem `STORE.paper`, PG `paper_positions` (write path unconfirmed) |
| F18 | Backtesting | Research | Yes | Online-triggered, CPU-heavy | `trading/backtest.py` | `/trading/backtests*` | none (request-triggered) | PG `backtest_runs` (write path unconfirmed) |
| F19 | Performance Analytics | Research | Yes | Online, 45s live-cache TTL pulling Ourbit history | `trading/performance/*` | `/trading/performance*` (9 routes) | none | in-mem cache + live Ourbit passthrough |
| F20 | Research (events/query/analogues) | Research | Yes | Online | `trading/research` (not separately explored) | `/trading/research*` | none | `UNKNOWN` — not read in this pass |
| F21 | Data Ingest Worker | Infrastructure | No (internal) | Background, always-on | `workers/ingest.py` | none (not an HTTP feature) | **is** the worker | writes to all three stores |
| F22 | WebSocket Fanout | Infrastructure | Yes (powers live UI) | Background, 1s loop regardless of data change (orderbook) or on `STORE._rev` change (others) | `main.py:223-278` | `/v1/intel/ws`, `/ws/markets`, `/ws/alerts`, `/ws/orderbook/{symbol}` | in-process loop | reads `STORE` |
| F23 | Observability | Infrastructure | Operator | Background/on-demand | `observability/metrics.py` | `/health*`, `/metrics` | none | Prometheus scrape (profile `obs`, off by default) |
| F24 | AI VPN Proxy Relay | Infrastructure | No | Background, always-on container | `infra/proxy_lan_forward.py` | none | is a TCP relay | none — pure network passthrough |

External data source for all of F1-F3, F5, F12-F17, F19, F21: **Ourbit exchange REST API only** (`ourbit/rest.py`). The WS client for Ourbit's own exchange feed (`ourbit/ws.py`, `ContractSocket`) exists but is **never instantiated anywhere in the codebase** — confirmed dead code, so REST polling is the *only* active path to the exchange today, not a WS+REST hybrid.

---

## 4. Data Flow Map

**Primary flow (ticker):**
```
Ourbit REST /api/v1/contract/ticker (FACT: no symbol param in default mode → full universe, one request)
  → OurbitClient.ticker() [ourbit/rest.py:127]
  → IngestWorker.cycle() [ingest.py:72] — every ticker_poll_seconds (default 2.0s)
  → STORE.put_tickers() (in-mem) + Persistence.insert_tickers() (ClickHouse, only if clickhouse_enabled — default OFF)
  → score_universe() (analytics/engine.py) — CPU: recomputes scores for full universe every cycle
  → STORE.put_intel() + Persistence.cache_intel() → Redis SET intel:universe (ex=300) + PUBLISH pubsub:intel
  → API process hydrate_store() on request, or WS fanout push within 1s
  → Dashboard (Next.js) via HTTP poll or WS
```
Frequency: **every 2s**, `FACT` (config.py:39) → **INFERRED 43,200 cycles/day**. Payload size: `UNKNOWN` (depends on Ourbit's response size for ~714 symbols × ~10 fields; not measurable from code).

**Kline flow:**
```
Ourbit REST /kline (per symbol × per interval)
  → enrich_klines() [ingest.py:200] — every kline_enrich_seconds (default 60s)
  → up to kline_top_n=50 symbols × 6 intervals (Min5/15/30/60/Hour4/Day1) = up to 300 requests/cycle
  → bounded by Semaphore(ingest_kline_concurrency=4)
  → STORE.put_kline() + Persistence.cache_trading() → Redis intel:trading
  → triggers activity/flow/vol-expansion refresh (compute-only, no extra network)
```
`INFERRED`: up to 300 requests every 60s = **up to 432,000 kline requests/day** if all 50×6 slots are populated every cycle (actual count depends on which symbols are "top-N" and whether all 6 intervals are fetched every cycle — not fully confirmed from the summary; the interval list and top-N are `FACT`, the per-cycle full-cross-product assumption is `ESTIMATED`).

**Micro flow (depth+deals):**
```
Ourbit REST /depth, /deals (per symbol)
  → enrich_micro() [ingest.py:288] — every ingest_micro_seconds (default 10s)
  → depth_top_n=20 symbols × 2 endpoints = up to 40 requests/cycle
  → bounded by Semaphore(ingest_micro_concurrency=4)
  → STORE.put_depth()/put_deals() (in-memory only — not seen persisted to Redis/CH)
```
`INFERRED`: up to 40 requests every 10s = **up to 345,600 requests/day**.

**News flow:**
```
RSS source URLs (news/fetch.py) → poll_sources() [news/engine.py:173], gated by news_poll_seconds (≥300s floor) or per-source poll_interval
  → normalize/dedupe/classify (rule-based, no LLM) → STORE events/signals/alerts
  → Persistence.cache_trading() → Redis intel:trading
```
Frequency: `FACT` config default 300s per source; `UNKNOWN` how many sources are configured at runtime.

**AI sidecar flow (event-driven, not a timer):**
```
on_market_tick() [ai/runtime.py:60] called every ingest cycle (2s)
  → maybe_enqueue_coins() ranks top-K symbols (ai_top_k config) → enqueues COIN_MARKET_ANALYSIS (subject to per-symbol cooldown + budget gate)
  → AiQueue (maxsize 200, drops low-priority jobs at depth≥40)
  → run_worker() consumes → OpenRouter API call (external, routed via proxy-lan → host VPN)
  → result cached (TTL cache) + stamped onto signal/STORE
```
Frequency of actual OpenRouter calls: `UNKNOWN` — gated by budget ($10/day default), RPM cap (20/min default), cooldowns, and circuit breaker; cannot be computed statically.

**Backup/replication traffic:** none exists (§ storage audit, confirmed no `pg_dump`/backup script/snapshot job anywhere in repo) — `FACT`, zero contribution to the 400GB figure from this vector.

---

## 5. Network Cost Map

| Component | Direction | Endpoint | Frequency | Payload | Traffic estimate | Metric today? | Missing metric | Possible high-traffic reason |
|---|---|---|---|---|---|---|---|---|
| Ticker poll | Outbound (API←Ourbit) | `/api/v1/contract/ticker` | 2s, `FACT` | Full universe (~714 symbols), `UNKNOWN` bytes | `INFERRED` 43,200 req/day; GB `UNKNOWN` | No — `ourbit_api_requests_total` metric exists (metrics.py:10) but is **dead** (never incremented, per storage-audit item 4) | request count + response bytes per Ourbit endpoint | Full-universe refetch every 2s with no diffing/conditional request |
| Kline enrich | Outbound | `/kline` per symbol×interval | 60s, `FACT` | OHLCV array per interval, `UNKNOWN` bytes | `ESTIMATED` up to 432,000 req/day | No | same as above, labeled by interval | Day1/Hour4 intervals refetched in full every cycle rather than incrementally |
| Micro enrich | Outbound | `/depth`, `/deals` per symbol | 10s, `FACT` | Depth book + recent trades, `UNKNOWN` bytes | `ESTIMATED` up to 345,600 req/day | No | same | Same full-refetch pattern at high frequency |
| Live account/position/order reads | Outbound | `/private/*` | On-demand per dashboard request | `UNKNOWN` | `UNKNOWN` — depends on user session activity | No | per-endpoint counter | Not a background source; bounded by real usage |
| WebSocket fanout (server→browser) | Outbound (internal) | `/ws/*`, `/v1/intel/ws` | 1s loop, `FACT` (`main.py:250,278`) | Rankings/alerts/orderbook snapshot per connected client | `UNKNOWN` — scales with connected browser tabs | No | connection count + bytes sent gauge | Orderbook WS re-sends unconditionally every 1s per connection, not only on change |
| AI sidecar (OpenRouter) | Outbound, routed via `proxy-lan`→host VPN | OpenRouter API | Event-driven, budget/RPM-capped | LLM prompt+completion, `UNKNOWN` | `UNKNOWN` | Partial — `ai_requests_total`, `ai_tokens_total` exist and are used (`ai/runtime.py`) | bytes-on-wire, not just token counts | VPN relay may have its own overhead/retry behavior not visible in this repo |
| ClickHouse insert | Internal (API↔ClickHouse) | `insert_tickers()` | 2s if enabled (default **disabled**) | Full universe rows | `UNKNOWN`, and likely **zero today** since `clickhouse_enabled` defaults false | No | insert row-count/byte gauge | Only relevant if CH was enabled in the deployed environment — needs runtime config check |
| Redis cache writes | Internal | `intel:universe`, `intel:trading` | 2s / 60s / 10s / 300s depending on source | Full universe / large composite object | `UNKNOWN` | No | Redis `INFO`/bandwidth stats | Same full-payload-every-cycle pattern |
| Prometheus scrape | Internal | `api:8000/metrics` | 15s, `FACT` (`infra/prometheus.yml`), profile `obs` **off by default** | Small (metric text) | Negligible if profile even enabled | N/A (self-describing) | — | Not a plausible driver — disabled by default |
| Backup traffic | — | — | — | — | **Zero** — no backup mechanism exists | N/A | N/A | Ruled out as a cost source |

**Static-code estimate vs. runtime measurement, explicit:** every "Traffic estimate" cell above is a `STATIC CODE ESTIMATE` derived from documented interval/concurrency/top-N config defaults — none of it is a `RUNTIME MEASUREMENT`. Actual deployed config values may differ from these defaults (not verified — `.env` on the running host wasn't read, only `.env.example` defaults and `config.py` Pydantic defaults). **This entire section requires production measurement to convert request-counts into GB** — see §17.

---

## 6. Storage Cost Map

| Dataset | Store | Purpose | Producer | Consumers | Write freq | Retention | Raw/derived | Size/growth |
|---|---|---|---|---|---|---|---|---|
| `intel:universe` | Redis | Full scored universe cache | `cache_intel()` (persist.py:51) | `hydrate_store()`, API reads | every 2s | TTL 300s | Derived (scores) | `UNKNOWN` bytes; ~714 rows |
| `intel:alerts` | Redis | Alert feed | `cache_intel()` (persist.py:53) | API | every 2s | TTL 300s, cap 500 rows | Derived | `UNKNOWN` |
| `intel:trading` | Redis | Composite: signals/paper/AI/news/activity/flow/vol-expansion | `cache_trading()` (persist.py:134) | `hydrate_store()`, API | 2s/60s/300s (source-dependent) | TTL 300s, per-field caps (200/80/120/50/etc.) | Derived | `UNKNOWN`, largest single Redis key by construction |
| `ourbit.ticker_snapshots` (CH) | ClickHouse | Historical ticker time series | `insert_tickers()` (persist.py:195) | Analytics/replay (not confirmed as an actual reader in this pass) | every 2s **if enabled** (default OFF) | TTL 30 days | Raw | `UNKNOWN`; disabled by default so likely near-zero in current deployment unless overridden |
| `ourbit.klines` (CH) | ClickHouse | Historical OHLCV | **No writer found anywhere in the codebase** | none (dead table) | never | TTL 180 days (moot — unwritten) | — | Zero — confirmed dead table |
| 23 PostgreSQL tables | PostgreSQL | Signals, strategies, backtests, paper positions, AI audit, alerts, watchlists, scoring config, sessions | `UNKNOWN` — no writer located in `persist.py`; must exist elsewhere or these are unwritten in practice | Reads for `/system` health check (`ping_postgres`) confirmed; other read paths not verified | `UNKNOWN` | No TTL/retention defined in schema (`infra/postgres/init.sql`) — unbounded by default, no index beyond PK on most tables | Mixed | `UNKNOWN` — flagged as the single biggest storage-audit gap: is Postgres actually being written to at all in production? |
| In-memory `STORE` (klines, depths, deals, activity_history, flow_history, vol_exp_oi_hist, etc.) | RAM (single process) | Hot working set | ingest worker | API process (same process or via hydrate) | continuous | **No cap found in `memory.py`** for most fields — caps only applied at the Redis-serialization boundary, not on the in-process object | Raw+derived mixed | `UNKNOWN` — per-symbol history lists (`activity_history`, `flow_history`, `vol_exp_oi_hist`) can grow unbounded across ~714 symbols × multiple fields over process uptime |

**No backup traffic/storage** — confirmed absent (§ Storage audit item 8).

---

## 7. Compute Cost Map

| Feature/Component | Operation | Frequency | Complexity (INFERRED) | CPU sensitivity | RAM sensitivity | Metric today? | Required metric |
|---|---|---|---|---|---|---|---|
| `score_universe()` (analytics engine) | Recompute scores for entire universe | every 2s (ties to ticker cycle) | `INFERRED` O(symbols × indicators) — up to ~714 symbols every 2s | High — tight loop on a 2s budget | Medium | `feature_calculation_latency` histogram exists and is used (ingest.py:108) | already have latency; missing per-symbol/CPU-time breakdown |
| `enrich_klines()` → activity/flow/vol-expansion refresh | Indicator recompute on closed klines | every 60s, up to 50 symbols × 6 intervals | Medium — bounded by top-N and concurrency=4 | Medium | Medium (accumulating history) | `flow_calculation_latency` used (ingest.py:269); activity/vol-expansion latency not confirmed | activity/vol-expansion-specific latency metric |
| Replay (`/replay/{id}/run`) | Full backtest-style simulation, bar-by-bar | On-demand, max 8 concurrent sessions | `INFERRED` "cost grows with bars×window" per route comment (replay.py:160) | High per session | Medium (in-process, not persisted) | `backtests_running`/`backtest_duration` exist for `/backtests`, not confirmed for `/replay` specifically | replay-specific duration/session-count metric |
| Backtesting (`/backtests`, walk-forward/sensitivity/ablation/sweep) | Historical simulation, potentially many parameter combinations | On-demand | `INFERRED` walk-forward/sweep variants multiply the base backtest cost by parameter-grid size (grid size `UNKNOWN` from code alone) | High, especially sweep/ablation | Medium | `backtests_running`, `backtest_duration` exist and are used (`api/trading.py:752,770-771`) | grid-size / combination-count metric |
| WebSocket fanout loop | Serialize + push snapshot per connected client every 1s | Continuous while any client connected | Low per-message, scales with client count | Low-Medium | Low | No connected-client gauge found | active WS connection count metric |
| AI sidecar `handle_job()` | LLM call + parse + cache + stamp | Event-driven, budget-capped | Bounded by RPM/budget config, not by code complexity | Low locally (I/O-bound, waits on OpenRouter) | Low | `ai_request_latency` exists and is used | already reasonably covered |
| News `process_articles()` | Rule-based classification, dedupe | Per poll cycle (≥300s), per source | Low-Medium, scales with article count per poll | Low | Low | `news_fetch_success/failure`, `news_articles_ingested` exist and used | per-article processing latency (not found) |

No CPU/RAM numbers (percentages, MB, cores) can be stated — none are visible in code, and no runtime profiling data was provided. All entries above are `INFERRED` complexity characterizations from loop structure and config, not measurements.

---

## 8. External API Cost Map

| Provider | Endpoint(s) | Purpose | Caller | Frequency | Cached/reused? | Rate limits (as coded) | Potential duplicate/unnecessary requests |
|---|---|---|---|---|---|---|---|
| Ourbit (exchange) | `/contract/ticker` | Full-universe price/volume/funding snapshot | `IngestWorker.cycle()` | 2s, unconditional | Yes — cached in `STORE`+Redis for 300s, but **re-fetched from source every 2s regardless of whether the 300s cache is still fresh** — i.e. the exchange is polled 150× more often than the cache's own TTL requires | None found in code (no client-side rate limiter; only reactive 429 backoff) | **Yes — clear candidate.** Fetching a full-universe snapshot every 2s when the downstream cache TTL is 300s means ~99% of fetches refresh data that hasn't even expired from cache yet |
| Ourbit | `/kline` | OHLCV per symbol×interval | `enrich_klines()` | 60s | Written to Redis every cycle; no evidence of skip-if-unchanged | None client-side | Day1/Hour4 candles refetched in full every 60s even though a Day1 bar only closes once/day — likely re-fetching unchanged historical bars every cycle |
| Ourbit | `/depth`, `/deals` | Order book + recent trades | `enrich_micro()` | 10s | In-memory only, no persistence | None client-side | Not clearly duplicative — depth/deals genuinely change frequently |
| Ourbit | `/private/account/assets`, `/private/position/*`, `/private/order/*` | Live account state | On-demand API routes | Per dashboard request | Performance routes have a 45s live-cache TTL (`trading.py:863`); account/positions routes not confirmed to cache | None client-side | Multiple browser tabs/users hitting these routes independently could multiply live Ourbit calls — not confirmed either way |
| Ourbit | `/funding_rate`, `/index_price`, `/fair_price`, `/funding_history`, `/risk_reverse`, `/support_currencies` | Various | Client methods defined | **Not called from any route or worker found in this audit** | N/A | N/A | Dead code paths — zero cost today, but confirm nothing outside the files read calls them |
| RSS sources (news) | Per-source URL | Article ingestion | `poll_sources()` | ≥300s per source | Dedup by hash on ingest | Per-source `poll_interval` field | `UNKNOWN` — depends on how many/which sources are configured at runtime |
| OpenRouter | Chat/completion API | AI sidecar analysis | `ai/runtime.py` via `proxy-lan` VPN relay | Event-driven, budget-capped ($10/day, 20 req/min defaults) | TTL cache keyed on task+symbol+model+prompt_version+context_hash — designed specifically to avoid duplicate calls | Yes — explicit budget + RPM + circuit breaker + cache | Cache-key design looks sound; genuine duplication unlikely by design, though cache hit-rate is `UNKNOWN` at runtime |

**Single clearest "same data requested repeatedly" finding:** the ticker poll interval (2s) is **150× more frequent** than the Redis cache TTL it feeds (300s) — `INFERRED` from combining `config.py:39` and `persist.py:51`. This is the most concrete, code-evidenced redundancy in the entire audit.

---

## 9. Observability Coverage

`FACT` — 30 Prometheus metrics defined (`observability/metrics.py`), of which **22 are actively incremented/observed** somewhere in the codebase and **8 are dead** (defined, never used): `ourbit_api_requests_total`, `ourbit_api_request_latency`, `ourbit_api_errors_total`, `ourbit_ws_connections`, `ourbit_ws_reconnects`, `scanner_calculation_latency`, `validation_snapshots`, `flow_data_quality_sparse`.

Active coverage exists for: market events, feature-calc latency, alerts, signals generated/invalidated/triggered, backtests running/duration, paper positions/PnL, session gauges, AI requests/latency/tokens/cost/cache-hits/failures/circuit-state/queue-depth, news sources/fetch success-failure/articles/signals, flow calculation latency/symbols-processed/events, online-data allowed/denied/bytes.

Logging: plain-text, stdlib `logging`, no structured/JSON formatter, `INFO` default level, uvicorn default access logging active with no suppression flag in the Dockerfile (`FACT`, `main.py:43`, `apps/api/Dockerfile`).

---

## 10. Observability Gaps

Answering the 10 questions from the task, per Rule: **ANSWERABLE** or **NOT ANSWERABLE**, with the exact missing metric where not answerable.

| # | Question | Status | Missing metric if not answerable |
|---|---|---|---|
| 1 | Which feature consumes the most network? | **NOT ANSWERABLE** | Per-endpoint outbound-bytes counter labeled by calling feature/component (`ourbit_api_requests_total` exists but is dead code — would need to be wired up, plus a bytes-not-just-count dimension) |
| 2 | Which feature writes the most data? | **NOT ANSWERABLE** | Per-store (Redis/CH/PG) write-bytes counter labeled by feature/key |
| 3 | Which feature reads the most data? | **NOT ANSWERABLE** | Per-store read-bytes counter labeled by feature |
| 4 | Which API is called most frequently? | **PARTIALLY ANSWERABLE from code structure, NOT from runtime** — request counts are `INFERRED` from config (§5) but no live counter confirms actual call volume | `ourbit_api_requests_total`, labeled by endpoint, wired up (currently dead) |
| 5 | Which background job consumes the most resources? | **NOT ANSWERABLE** | Per-job CPU-time/duration histogram, labeled by job name (ticker/kline/micro/news cycles) |
| 6 | Which DB table grows fastest? | **NOT ANSWERABLE** | Table-size-over-time gauge (Postgres `pg_total_relation_size`, ClickHouse `system.parts`) scraped periodically |
| 7 | Which feature generates the most logs? | **NOT ANSWERABLE** | Log-line-count metric labeled by logger/module, or log-volume-bytes shipped |
| 8 | Which feature has the highest CPU cost? | **NOT ANSWERABLE** | Per-function/per-feature CPU-time histogram (only latency exists for a subset today, not CPU-time specifically) |
| 9 | Which feature has the highest memory cost? | **NOT ANSWERABLE** | Per-`STORE`-field size gauge (e.g. `len()`/`sys.getsizeof()` sampled periodically per field) |
| 10 | Which feature provides the highest business value? | **NOT ANSWERABLE from code** — this is inherently a product/usage question, not a code-measurable one | Feature usage/engagement analytics (page views, API call counts per authenticated session) — none found in this codebase |

**9 of 10 are NOT ANSWERABLE today.** This is the central finding motivating §16's metrics list.

---

## 11. Feature Value Analysis `HYPOTHESIS — not fact`

Reasoning only; not measured. Dimensions: Trading Decision Value (TDV), Risk Reduction (RR), Signal Quality (SQ), Backtesting Value (BV), Research Value (RV), UX Value (UX), Data Uniqueness (DU), Future Dependency (FD).

| Feature | TDV | RR | SQ | BV | RV | UX | DU | FD | Overall (HYPOTHESIS) |
|---|---|---|---|---|---|---|---|---|---|
| F1 Market Scanner | High | Med | — | Med | Med | High | Med | High (everything depends on it) | **HIGH** — foundational; every other feature reads from the universe it produces |
| F16 Strategies & Signals | High | High | High | High | Med | High | High | High | **HIGH** — core product per `docs/product/overview.md` |
| F17 Paper Trading | Med | High | Med | High | Med | Med | Low | Med | **MEDIUM-HIGH** — validates signals without real risk |
| F18 Backtesting | Med | High | Med | High | High | Med | Low | Med | **MEDIUM-HIGH** — but expensive per §7; classic cost/value tension |
| F13 Activity Board | Med | Low | Low | Low | Low | Med | Med | Low | **MEDIUM** — explicitly documented as "not a signal" (`AGENTS.md`); value is informational only |
| F14 Flow Board | Med | Low | Low | Low | Low | Med | Med | Low | **MEDIUM** — same caveat, "NOT smart money" |
| F15 Vol Expansion | Low-Med | Low | Low | Low | Low | Med | Med | Low | **MEDIUM** — explicitly "not directional" per docs; compute-only so cheap, so cost/value ratio is likely fine even at MEDIUM value |
| F8 AI Sidecar | Low-Med (never affects trading decisions structurally) | None (by design, ADR 003) | Low (informational stamp only) | Low | Med-High | Med | High (LLM synthesis) | Med | **MEDIUM** — budget-capped by design, so cost is bounded regardless of value question |
| F9 News Pipeline | Low-Med | Low | Low | Low | Med | Med | High | Low-Med | **MEDIUM** — feeds AI sidecar and event markers; value depends on downstream AI value |
| F11 Replay | Low (not live-trading-facing) | Med | Low | High | High | Med | Low | Low | **MEDIUM** — research/QA tool; compute-expensive per session (§7) |
| F19 Performance Analytics | Med | Med | Low | Med | Med | High | Med | Low | **MEDIUM-HIGH** — directly answers "is this working" |
| F5 Live Account/Positions | High (for a live-linked user) | High | — | — | — | High | High | Med | **HIGH** for users with linked accounts; **UNKNOWN** what fraction of usage this represents |
| F24 AI VPN Proxy | — | — | — | — | — | — | — | High (AI sidecar depends on it) | **Infrastructure — not independently valuable, only as an enabler** |
| F22 WebSocket Fanout | — | — | — | — | — | High (perceived responsiveness) | — | High | **Infrastructure — enables UX for F1/F3**, cost tied to connected-client count (`UNKNOWN`) |

Everything in this section is explicitly `HYPOTHESIS`. A feature being "core to the product narrative" (F16) is not the same as "confirmed high usage" — usage data doesn't exist (§10, Q10).

---

## 12. Feature Cost vs. Value Matrix

Cost levels are `INFERRED` from request-frequency/compute-pattern evidence in §5-§7, not measured. Value levels carry forward from §11 (`HYPOTHESIS`).

| Feature | Cost (INFERRED) | Value (HYPOTHESIS) | Decision status |
|---|---|---|---|
| F1 Market Scanner (ticker poll) | **High** — 2s full-universe poll, 150× more frequent than its own cache TTL | High | **OPTIMIZE** — strongest, best-evidenced target; see §19 |
| F2 Symbol Detail | Medium (kline+micro polling feeds it) | High | OPTIMIZE (shared root cause with F1's polling pattern) |
| F13/F14/F15 Activity/Flow/Vol-Expansion boards | Low (compute-only, reuse cached klines, no independent network cost) | Medium | **KEEP** — good cost/value ratio as designed |
| F16 Strategies & Signals | Low-Medium (in-process compute on already-fetched data) | High | **KEEP** |
| F17 Paper Trading | Low | Medium-High | **KEEP** |
| F18 Backtesting (incl. walk-forward/sweep/ablation) | **High** per invocation (unbounded by parameter-grid size, `UNKNOWN` actual usage frequency) | Medium-High | **OPTIMIZE or MEASURE FIRST** — need invocation-frequency + grid-size data before deciding |
| F8 AI Sidecar | Low-Medium (self-capped by budget/RPM) | Medium | **KEEP** — cost is architecturally bounded already, a rare case where cost control predates this audit |
| F9 News Pipeline | Low (≥300s polling, RSS only) | Medium | **KEEP** |
| F11 Replay | Medium-High per session (max 8 concurrent, unbounded by bar-count) | Medium | **REVIEW** |
| F19 Performance Analytics | Low-Medium (45s cache dampens live-Ourbit calls) | Medium-High | **KEEP** |
| F5 Live Account/Positions/Orders | Low (on-demand only, no background polling found) | High (for linked users) | **KEEP** |
| F22 WebSocket Fanout | **Unknown** — scales with connected clients, no metric exists | High (UX enabler) | **MEASURE FIRST** |
| F24 AI VPN Proxy | **Unknown** — no bytes-relayed metric | Infrastructure (enabler for F8) | **MEASURE FIRST** — directly relevant to the 400GB question |
| ClickHouse historical persistence (`ticker_snapshots`) | Low today (disabled by default) — **High if enabled in production** | Medium (backtesting/replay value if actually used downstream) | **MEASURE FIRST** — is it even enabled in the live deployment? |
| `ourbit.klines` CH table | Zero (dead, unwritten) | Zero (nothing reads it) | **REMOVE CANDIDATE** — but confirm no external consumer before acting; this audit found none |
| 8 dead Prometheus metrics | Zero runtime cost, minor maintenance cost | Zero | **REMOVE CANDIDATE** — cheap cleanup, no functional risk since never incremented |

Per Rule 9/10: none of the above have been acted on. This is classification only.

---

## 13. Data Tier Classification

| Dataset | Tier | Why |
|---|---|---|
| `intel:universe`, `intel:trading` (Redis, live) | **Tier 1 — Critical** | Every user-facing feature (F1-F3, F12-F19) reads from these; losing them stalls the whole dashboard |
| Live Ourbit account/position/order data | **Tier 1 — Critical** | Directly informs real user risk exposure, even though read-only |
| `intel_scores`, `signals`, `paper_positions` (Postgres, if actually written) | **Tier 2 — Valuable** | Needed for signal/paper-trading history and audit, IF actually persisted (write path unconfirmed — see §6) |
| `ai_*` tables (Postgres audit) | **Tier 2 — Valuable** | Cost/usage audit trail for a budget-capped feature; valuable for accountability even if not decision-critical |
| `ourbit.ticker_snapshots` (ClickHouse) | **Tier 3 — Optional** | Roadmap explicitly says backtest/replay currently depend on live REST, not this table (`docs/product/roadmap.md`) — so its current consumers are `UNKNOWN`/unconfirmed |
| `activity_history`, `flow_history`, `vol_exp_oi_hist` (in-memory, uncapped) | **Tier 5 — Unknown** | No consumer was confirmed to need the *full* unbounded history vs. a bounded recent window; growth is unmanaged |
| `ourbit.klines` (ClickHouse) | **Tier 4 — Low value** | Defined, never written, zero consumers found — essentially inert |
| Dead Prometheus metrics | **Tier 4 — Low value** | No observability value since never populated |
| RSS article raw text (`ai_news_articles`) | **Tier 2/3** | Feeds AI sidecar and news UI; value depends on how much the AI/news features are actually used (`UNKNOWN`) |

---

## 14. Redundancy Analysis

| Potential redundancy | Evidence | Affected components | Potential cost |
|---|---|---|---|
| Ticker fetched every 2s while its own downstream cache is valid for 300s | `config.py:39` (2.0s) vs. `persist.py:51` (`ex=300`) | F1, F2, F21 | **Highest-confidence redundancy in this audit** — up to 150× more exchange requests than the cache design implies are needed |
| Full-universe ticker payload re-transmitted every cycle with no diff/delta encoding | `ourbit/rest.py:127-129` returns the whole response; no diffing logic found in `ingest.py` | F1, F21, Redis writes, WS fanout | Same root cause as above; also inflates Redis write size every 2s |
| Klines re-fetched every 60s even for intervals that close far less often (Day1, Hour4) | `ingest_kline_intervals` includes `Day1`/`Hour4` fetched on the same 60s cadence as `Min5` (`config.py:45`) | F2, F13/F14/F15 (which consume the same cached klines) | A Day1 candle only changes meaningfully once/day but may be refetched ~1,440 times/day |
| Two independent scoring/feature layers coexist by explicit design (`docs/product/roadmap.md`: "Two scoring layers... keep both; do not merge") | Confirmed as an intentional non-redundancy by the project's own roadmap | F1 (opportunity) vs. F13 (activity) | Not flagged as removable — the project has already decided this is intentional, not duplicate |
| `insert_tickers()` (ClickHouse) writes the same data already cached in Redis `intel:universe` | `persist.py:51` and `persist.py:195-231` both fire from the same ticker cycle | F21 | Only relevant if ClickHouse is actually enabled in production (`UNKNOWN`) |
| 8 dead Prometheus metrics + 1 dead ClickHouse table + 1 dead WebSocket client class | Confirmed unused via grep across `apps/api/app/` | Observability, F24-adjacent | Minor — code/maintenance cost, not runtime cost |

No deletion recommended (Rule 10) — reported as evidence only.

---

## 15. Retention Analysis

| Dataset | Current policy | Defined where | Explicit or unlimited? | Actually consumed downstream? | Classification |
|---|---|---|---|---|---|
| Redis `intel:*` | 300s TTL | `persist.py:51,53,134` | Explicit | Yes — actively read by `hydrate_store()`/WS fanout | Short-term required |
| ClickHouse `ticker_snapshots` | 30 days | `infra/clickhouse/init.sql` | Explicit | `UNKNOWN` — no confirmed reader found in this pass; roadmap suggests backtest/replay don't use it yet | **Unknown** — retention exists but consumption doesn't |
| ClickHouse `klines` | 180 days | `infra/clickhouse/init.sql` | Explicit, but moot — table is never written | N/A | N/A — dead table |
| PostgreSQL (all 23 tables) | **None defined** — no TTL/archival logic found in schema or code | `infra/postgres/init.sql` | **Unlimited by default** | `UNKNOWN` — write path itself is unconfirmed | **Unknown** — cannot assess retention need for data that may not even be written |
| In-memory `STORE` unbounded fields (`activity_history`, `flow_history`, `vol_exp_oi_hist`, `klines`, `depths`, `deals`) | **No cap in `memory.py`** | `memory.py` | Unlimited (process-lifetime) | Yes, but full history depth needed is `UNKNOWN` | **Unknown** — likely over-retained relative to actual need, but not measured |
| RSS article backlog (`STORE.news_stories` etc.) | Only capped at the Redis-serialization boundary (50-100 items), not in `STORE` itself | `persist.py:120-123` vs `memory.py` | Partially explicit (Redis view), unlimited (in-memory) | Partial | Medium-term required for the Redis-visible slice; in-memory excess is `Unknown` value |

---

## 16. Required Metrics

**P0 — required immediately** (directly needed to investigate the 400GB question):
1. Outbound bytes-per-request to Ourbit, labeled `{endpoint}` (wire up the existing but dead `ourbit_api_requests_total`/`ourbit_api_request_latency`, add a bytes counter).
2. Outbound bytes relayed through `proxy-lan` (the VPN forwarder) — currently zero visibility into this component at all.
3. Redis `INFO`-derived bandwidth/ops-per-sec, or `redis_cache_write_bytes_total{key}`.
4. Active WebSocket connection count gauge, labeled `{endpoint}`.

**P1 — high value:**
5. Per-store (Postgres/ClickHouse) write-bytes and write-count, labeled `{table}` — also resolves the "is Postgres even being written to" unknown.
6. Table-size-over-time gauge for Postgres and ClickHouse (periodic `pg_total_relation_size`/`system.parts` scrape).
7. Per-cycle CPU-time histogram for `score_universe()`, `enrich_klines()`, `enrich_micro()`, `enrich_news()` — labeled `{cycle}`, not just latency.
8. In-memory `STORE` field-size gauge, sampled periodically, labeled `{field}` (resolves the unbounded-growth unknowns in §6/§15).

**P2 — useful:**
9. Feature-usage counter — API call count per route, labeled `{route}` (resolves §10 Q10, the business-value question, at least partially).
10. Log-line-volume counter, labeled `{logger}`.
11. Backtest/replay invocation count + parameter-grid size, labeled `{type}`.

**P3 — optional:**
12. Cache hit-rate gauge for the AI TTL cache broken out from the existing aggregate (`STORE.ai_usage.cacheHits` exists per ADR 003 but wasn't confirmed as a distinct Prometheus metric).
13. RSS source fetch-latency histogram, labeled `{source}` (currently only success/failure counters exist).

**Label design constraint honored:** every proposed label above is a bounded enum (`endpoint`, `table`, `field`, `cycle`, `route`, `logger`, `source`) — none introduce `symbol` as a label (714 distinct values would be high-cardinality and was deliberately avoided, consistent with the task's instruction). Per-symbol detail, if ever needed, should go to logs/traces, not Prometheus labels.

**Nothing above has been implemented** — this is a specification only, per Rule 9.

---

## 17. Production Measurement Plan

| Metric | Source | Collection method | Aggregation interval | Expected cardinality | Retention | Dashboard rec. |
|---|---|---|---|---|---|---|
| Ourbit outbound bytes/requests | New Prometheus counter in `ourbit/rest.py` (wrap `public_get`/`private_get`) | Code instrumentation | 15-60s scrape | Low (~15 endpoints) | 30-90d in Prometheus/long-term store | Per-endpoint request-rate + bytes-rate panel |
| proxy-lan relayed bytes | New counter in `infra/proxy_lan_forward.py`, exposed via a small `/metrics` on that container, or OS-level `iftop`/`nethogs`/cgroup net stats as a stopgap | Code instrumentation or host-level tool | 60s | Trivial (1 service) | 30-90d | Single time-series panel; compare against hosting provider's billed bandwidth |
| Redis bandwidth | `redis-cli INFO` `total_net_output_bytes`/`total_net_input_bytes`, scraped via `redis_exporter` | External exporter (not in this repo) | 15-60s | Trivial | 30-90d | Redis network I/O panel |
| WS connection count | New gauge, incremented/decremented in `main.py` websocket accept/disconnect handlers | Code instrumentation | Real-time (gauge) | Low (per endpoint) | 30-90d | Connected-clients-over-time panel, correlated with fanout traffic |
| Postgres/ClickHouse table sizes | `pg_total_relation_size()` / ClickHouse `system.parts`, scraped by `postgres_exporter`/`clickhouse-exporter` or a small cron script | External exporter or scheduled script | Hourly | Low (~25 tables total) | 90d+ (slow-moving metric) | Storage-growth-by-table panel, sorted descending |
| CPU-time per ingest cycle | Python `time.process_time()` wrapped around `cycle()`, `enrich_klines()`, `enrich_micro()`, `enrich_news()`, exported as histogram | Code instrumentation | Per-cycle (event) | Trivial (4 cycles) | 30-90d | CPU-time-by-cycle panel |
| In-memory STORE field sizes | Periodic (e.g. every 60s) `len()`/`sys.getsizeof()` sample of each `STORE.*` field, exported as gauge | Code instrumentation (background sampler task) | 60s | Low (~30 fields) | 30-90d | RAM-footprint-by-field panel |
| Feature/route usage | FastAPI middleware incrementing a counter per route | Code instrumentation | Real-time | Low (~100 routes, bounded enum) | 90d+ | Top-routes-by-traffic panel |

**Before any of this exists, the fastest non-code path to a first answer on the 400GB question** is host-level network accounting (`iftop`, `nethogs`, or the hosting provider's own per-container/per-process bandwidth dashboard if available) run for a short window, cross-referenced against which of the four ingest timers (ticker/kline/micro/news) or the `proxy-lan` relay is dominant. This requires no code changes and directly targets Rule 13 ("Requires production measurement").

---

## 18. Unknowns — "What we do not know"

- Actual traffic (GB) generated by the ticker/kline/micro polling loops — only request-*counts* are derivable from code; payload size is not.
- Actual bytes relayed through `proxy-lan` / the OpenRouter VPN path — zero instrumentation exists on this component today.
- Whether ClickHouse is actually enabled (`CLICKHOUSE_ENABLED`) in the deployed environment that produced the 400GB figure — only the *default* (`false`) is known from `.env.example`; the live `.env` wasn't read.
- Whether any of the 23 Postgres tables are actually written to at runtime — no writer was found in `persist.py`, and no other writer location was confirmed in this audit's scope.
- How many RSS news sources are configured in the live deployment, and their actual poll intervals.
- Actual CPU/RAM consumption of any process, in absolute terms (cores, MB, %) — nothing in this audit produces those numbers.
- Actual ClickHouse/Postgres database sizes on disk today.
- Actual Redis memory usage today (config caps it at 128mb with `allkeys-lru` eviction — but whether it's hitting that ceiling and evicting is unknown).
- Actual number of concurrently connected WebSocket clients in production.
- Actual feature usage / page-view / API-call distribution across users — no analytics exist in this codebase.
- Whether the reported "400GB in 2 days" was measured at the host/VPS level, the container level, or some subset of traffic (e.g. only the VPN-relayed AI traffic) — the report gave no scope, and nothing in-repo can resolve that ambiguity.
- Actual OpenRouter/AI spend and request volume against the $10/day budget cap in the live deployment.

All of the above: **requires production measurement.**

---

## 19. Highest-Risk Cost Areas

Ranked by (evidence strength × plausible traffic contribution), all `INFERRED`/`ESTIMATED`, none `FACT` in GB terms:

1. **Ticker poll frequency vs. cache TTL mismatch** (2s poll, 300s cache) — the single most concrete, code-provable redundancy found.
2. **Kline enrichment fetching long-period intervals (Day1, Hour4) on the same 60s cadence as short ones** — likely refetching unchanged historical data at high frequency.
3. **`proxy-lan` / OpenRouter VPN relay** — completely uninstrumented; plausible but unconfirmed contributor, especially if AI usage or VPN protocol overhead is higher than expected.
4. **Micro enrichment (depth+deals) at 10s for 20 symbols** — legitimate need (order books change fast) but still a sustained, uninstrumented traffic source.
5. **Full-universe payload with no delta encoding**, compounding all of the above — every poll ships the whole dataset, not just changes.
6. **Unbounded in-memory history growth** (RAM/cost risk, not network, but relevant to the user's "storage growth" concern) — no cap in `memory.py` for several per-symbol history fields.
7. **Whether ClickHouse is enabled in production** — if it is (contrary to the coded default), every 2s ticker insert compounds the ticker-poll issue into a storage-write issue too.
8. **Unconfirmed Postgres write path** — if writes are happening outside the files read here, their volume/frequency is entirely unassessed.
9. **WebSocket fanout scaling with connected clients** — no visibility into how many clients are typically connected; could be a meaningful multiplier on top of items 1-2.
10. **Uvicorn default access logging** at every HTTP request, uninstrumented, format not optimized (plain text vs JSON) — a logging-volume, not network-traffic, cost, but relevant to the user's stated "logging volume" concern.

---

## 20. Recommended Investigation Order

1. **Host-level network accounting first** (§17's fast path) — determine, without any code change, whether Ourbit REST traffic, the proxy-lan/VPN relay, or something else entirely dominates the 400GB figure. This single step disambiguates most of §19 in one pass.
2. **Confirm the live `.env`** — is `CLICKHOUSE_ENABLED` actually true in production? Is `RUN_INGEST_IN_API` true (single process) or is a separate worker running (double-check no double-ingest from both `api` and `worker` processes simultaneously — not verified as impossible in this audit, since `RUN_INGEST_IN_API` gates it in code but the deployed compose override wasn't read for actual `.env` values).
3. **Instrument P0 metrics** (§16) — Ourbit request bytes, proxy-lan bytes, Redis bandwidth, WS connection count — the minimum set to make §5's table move from `STATIC CODE ESTIMATE` to `RUNTIME MEASUREMENT`.
4. **Resolve the Postgres write-path unknown** — grep the full `apps/api/app/` tree (beyond the files read in this audit) for `asyncpg`/raw SQL writes, to determine whether the 23-table schema is live or dormant.
5. **Once P0 data exists, revisit the Cost/Value Matrix (§12)** with real numbers before making any KEEP/OPTIMIZE/REMOVE decision — this audit's classifications are all provisional pending that data.

---

## Final Deliverable Tables

### TABLE A — Feature → Components → Data → Cost → Value

| Feature | Components | Data | Cost (INFERRED) | Value (HYPOTHESIS) |
|---|---|---|---|---|
| F1 Market Scanner | `analytics/engine.py`, ingest cycle | Redis `intel:universe`, in-mem `STORE.intel` | High | High |
| F2 Symbol Detail | `ourbit/rest.py` passthrough + cached klines/micro | in-mem, live passthrough | Medium | High |
| F3 Alerts | `analytics/alerts.py` | Redis `intel:alerts`, PG `intel_alerts`? | Low | Medium |
| F8 AI Sidecar | `ai/*`, proxy-lan | Redis `intel:trading` (AI fields), PG `ai_*` | Low-Medium (self-capped) | Medium |
| F9 News Pipeline | `news/engine.py`, `news/fetch.py` | Redis, PG `ai_news_*`? | Low | Medium |
| F13/14/15 Activity/Flow/VolExp | `trading/activity|flow|vol_expansion/` | Redis (capped), in-mem (uncapped) | Low | Medium |
| F16 Strategies & Signals | `trading/strategies.py`, `signals.py`, `lifecycle.py` | Redis, PG `signals`+lifecycle tables? | Low-Medium | High |
| F17 Paper Trading | `trading/paper.py` | in-mem, PG `paper_positions`? | Low | Medium-High |
| F18 Backtesting | `trading/backtest.py` | PG `backtest_runs`? | High | Medium-High |
| F19 Performance Analytics | `trading/performance/*` | in-mem cache + live Ourbit | Low-Medium | Medium-High |
| F21 Ingest Worker | `workers/ingest.py` | writes all stores | **Highest — root cause of most §5/§6 findings** | Infrastructure (enables everything) |
| F22 WebSocket Fanout | `main.py` | reads `STORE` | Unknown (scales with clients) | High (UX) |
| F24 AI VPN Proxy | `infra/proxy_lan_forward.py` | none (relay only) | Unknown | Infrastructure enabler |

*(remaining 11 features omitted from this summary table for length — full detail in §3/§11/§12 above)*

### TABLE B — Data → Storage → Traffic → Retention → Value

| Data | Storage | Traffic | Retention | Value |
|---|---|---|---|---|
| Ticker universe | Redis + (CH if enabled) | Every 2s, full payload | 300s (Redis) / 30d (CH) | High (Tier 1) |
| Klines (Min5-Day1) | Redis + in-mem (CH table dead) | Every 60s, up to 300 req | 300s (Redis) / none persisted long-term | Medium-High |
| Depth/Deals | in-mem only | Every 10s, up to 40 req | None (ephemeral) | Medium |
| `intel:trading` composite | Redis | 2s/60s/300s mixed | 300s | High |
| Postgres 23 tables | Postgres | Write path unconfirmed | Unbounded (no TTL defined) | Unknown |
| In-mem STORE history fields | RAM | N/A (internal) | Unbounded (no cap in code) | Unknown |
| AI/news data | Redis + PG audit | Event-driven, budget-capped | 300s (Redis) / unbounded (PG) | Medium |

### TABLE C — Feature → Current Metrics → Missing Metrics

| Feature | Current metrics | Missing metrics |
|---|---|---|
| F21 Ingest Worker | `market_events_total`, `feature_calculation_latency`, `alerts_total` | Bytes-per-request to Ourbit; per-cycle CPU-time |
| F8 AI Sidecar | `ai_requests_total`, `ai_request_latency`, `ai_tokens_total`, `ai_cost_usd`, `ai_cache_hits`, `ai_failures_total`, `ai_circuit_open`, `ai_queue_depth` | Bytes-on-wire (not just token counts); proxy-lan relay bytes |
| F9 News Pipeline | `news_sources_total/healthy`, `news_fetch_success/failure`, `news_articles_ingested`, `news_signals_generated` | Per-source fetch latency |
| F13/14/15 Activity/Flow/VolExp | `flow_calculation_latency`, `flow_symbols_processed`, `flow_events_total` (flow only — activity/vol-exp latency not confirmed) | Activity/vol-expansion-specific latency; per-symbol history size |
| F18 Backtesting | `backtests_running`, `backtest_duration` | Parameter-grid-size / invocation-frequency |
| F22 WebSocket Fanout | none | Connection-count gauge, bytes-sent counter |
| F24 AI VPN Proxy | none | Bytes-relayed counter |
| Ourbit REST client (all features) | `ourbit_api_requests_total`/`_request_latency`/`_errors_total` **defined but dead** | Just needs wiring up, plus a bytes dimension |

### TABLE D — Feature → Cost Level → Value Level → Decision Status

*(full table already presented as §12 — reproduced compactly here)*

| Feature | Cost | Value | Decision |
|---|---|---|---|
| F1 Market Scanner | High | High | OPTIMIZE |
| F2 Symbol Detail | Medium | High | OPTIMIZE |
| F13/14/15 Activity/Flow/VolExp | Low | Medium | KEEP |
| F16 Strategies & Signals | Low-Medium | High | KEEP |
| F17 Paper Trading | Low | Medium-High | KEEP |
| F18 Backtesting | High | Medium-High | MEASURE FIRST |
| F8 AI Sidecar | Low-Medium | Medium | KEEP |
| F9 News Pipeline | Low | Medium | KEEP |
| F11 Replay | Medium-High | Medium | REVIEW |
| F19 Performance Analytics | Low-Medium | Medium-High | KEEP |
| F5 Live Account/Positions | Low | High | KEEP |
| F22 WebSocket Fanout | Unknown | High | MEASURE FIRST |
| F24 AI VPN Proxy | Unknown | Infrastructure | MEASURE FIRST |
| ClickHouse `ticker_snapshots` | Low (if disabled) / High (if enabled) | Medium | MEASURE FIRST |
| ClickHouse `klines` (dead table) | Zero | Zero | REMOVE CANDIDATE |
| 8 dead Prometheus metrics | Zero | Zero | REMOVE CANDIDATE |

### TABLE E — Metric → Why Needed → Source → Priority

| Metric | Why needed | Source | Priority |
|---|---|---|---|
| Ourbit outbound bytes/requests by endpoint | Directly resolves §5/§19's top-ranked cost hypothesis | `ourbit/rest.py` instrumentation | P0 |
| proxy-lan relayed bytes | Only way to confirm/rule out the VPN relay as a 400GB contributor | `infra/proxy_lan_forward.py` or host net stats | P0 |
| Redis bandwidth | Confirms whether the full-payload-every-2s pattern is a Redis-side cost too | `redis_exporter` | P0 |
| WS connection count | Needed to know if fanout cost scales with real client load | `main.py` instrumentation | P0 |
| Postgres/ClickHouse write bytes+count by table | Resolves the "is Postgres even written to" unknown | `persist.py` instrumentation + exporters | P1 |
| Table-size-over-time | Answers "which table grows fastest" (§10 Q6) | `postgres_exporter`/`clickhouse-exporter` | P1 |
| Per-cycle CPU-time | Answers "which job consumes the most resources" (§10 Q5) | `workers/ingest.py` instrumentation | P1 |
| In-memory STORE field sizes | Resolves unbounded-growth unknowns (§6/§15/§19 item 6) | background sampler task | P1 |
| Feature/route usage counter | Partially answers business-value question (§10 Q10, §11) | FastAPI middleware | P2 |
| Log-line-volume | Addresses the user's stated logging-volume concern | logging handler wrapper | P2 |
| Backtest/replay invocation + grid-size | Needed before deciding F18/F11's MEASURE FIRST/REVIEW status | `api/trading.py`, `replay.py` instrumentation | P2 |
| AI cache hit-rate (dedicated metric) | Confirms the existing cost-control design is working as intended | `ai/cache.py` instrumentation | P3 |
| RSS per-source fetch latency | Minor gap, low urgency | `news/fetch.py` instrumentation | P3 |

---

## TOP 10 THINGS WE SHOULD MEASURE FIRST

1. Actual bytes-on-wire for the Ourbit ticker poll (single most concrete redundancy found: 2s poll vs. 300s cache).
2. Bytes relayed through `proxy-lan` (currently zero visibility; directly relevant to the AI/OpenRouter cost path).
3. Whether `CLICKHOUSE_ENABLED` is true in the live deployment (changes the entire storage-cost picture if so).
4. Whether any of the 23 Postgres tables are actually written to at runtime.
5. Redis network bandwidth and memory-eviction behavior (is it hitting the 128mb `allkeys-lru` ceiling?).
6. Number of concurrently connected WebSocket clients.
7. In-memory `STORE` field sizes over time (klines/depths/deals/history fields with no code-enforced cap).
8. Kline-enrichment actual request volume for long-period intervals (Day1/Hour4) vs. short ones.
9. Backtest/replay invocation frequency and parameter-grid sizes in real usage.
10. Host-level (VPS/hosting-provider) bandwidth breakdown by process/container, as the fastest non-code path to disambiguating all of the above.

## TOP 10 POTENTIAL COST DRIVERS

1. Ticker poll (2s) refetching the full universe far more often than its own 300s cache needs.
2. Kline enrichment refetching long-period candles (Day1/Hour4) on the same 60s cadence as short ones.
3. `proxy-lan` VPN relay for AI traffic — completely uninstrumented.
4. Micro enrichment (depth+deals, 10s, 20 symbols) — legitimate need, but uninstrumented volume.
5. No delta/diff encoding anywhere — every poll ships the full dataset, not just changes.
6. Unbounded in-memory history growth (`activity_history`, `flow_history`, `vol_exp_oi_hist`, `klines`, `depths`, `deals`) — RAM/storage-growth risk.
7. ClickHouse ticker inserts, if enabled in production, compounding the ticker-poll issue into storage writes.
8. Unconfirmed Postgres write volume, if writes exist outside the audited files.
9. WebSocket fanout scaling with connected-client count, with no visibility into that count.
10. Uvicorn default per-request access logging + plain-text (non-JSON) log format, relevant to the stated logging-volume concern.

---

**Confirmation: no source code, configuration, database, migration, or dependency was modified during this audit.** `git status` shows only this new file (`docs/ai/COST_VALUE_AUDIT.md`) as untracked; nothing else changed.

---

## Verification addendum (2026-08-29, second pass)

This audit was re-requested and found already complete at this location, dated today. Rather than duplicate it, the following load-bearing `FACT` claims were spot-checked directly against current source. All confirmed accurate:

- `config.py:39-53` — `ticker_poll_seconds=2.0`, `kline_enrich_seconds=60.0`, `ingest_micro_seconds=10.0`, `kline_top_n=50`, `depth_top_n=20`, `ingest_kline_concurrency=4`, `ingest_micro_concurrency=4`, `ingest_kline_intervals` includes `Day1`/`Hour4` alongside `Min5/15/30/60`, `clickhouse_enabled=false` — all match §5/§8's claims exactly.
- `persist.py:51,53,134` — `redis.set(..., ex=300)` confirmed on all three keys (`intel:universe`, `intel:alerts`, `intel:trading`) exactly as cited.
- `observability/deps.py:48-81` (`ping_postgres`) — confirmed this is the *only* `asyncpg` usage found in `apps/api/app` (repo-wide grep), and it is a health-check only (`SELECT 1`, `SHOW server_version`, `pg_database_size`, `pg_stat_activity`) — no `INSERT`/`session.add`/SQLAlchemy write path anywhere in the tree. This *strengthens* (does not overturn) §6's "Postgres write path unconfirmed" finding: it's not just unconfirmed, no writer of any kind was found repo-wide in this second pass either.
- `ourbit/ws.py` — `ContractSocket` class confirmed defined but not referenced anywhere else in `apps/api/app` (repo-wide grep) — dead code, as claimed.

**One correction:** §9 states "30 Prometheus metrics defined... 22 active, 8 dead." A repo-wide count (`grep -cE '= (Counter|Histogram|Gauge)\(' observability/metrics.py`) finds **46** metric definitions, all in this one file (confirmed no metrics defined elsewhere, including `observability/usage.py`). 22+8=30 does not reconcile with 46 — roughly 16 metrics exist that this audit's §9 did not explicitly classify as either active or dead. The 8 named dead metrics were not re-verified individually as still-dead in this pass; if the exact active/dead split matters for a decision, re-run the classification against all 46 names, not 30.

**One clarifying addition (not a correction):** `online_bytes_total` / `online_requests_allowed` (`online/policy.py:184-187`) already implement a working per-`feature`-label response-bytes counter — this exists today and is wired up (§9 already listed it as active). However, it only fires from `app.online.gate.authorize()`, and the ingest worker (`workers/ingest.py`, the dominant traffic source per §5/§19) has **no `app.online` import at all** — its ticker/kline/micro polling never calls `authorize()`, so none of that traffic is counted by `online_bytes_total` today. Two implications for later decisions, not acted on here: (1) §16's P0 item 1 ("Ourbit outbound bytes/requests") can likely **reuse** this existing counter/labeling pattern rather than building bytes-counting from nothing, which lowers its estimated engineering cost, not its priority; (2) this is also a live gap against `AGENTS.md`'s own hard rule #10, "every external data fetch must pass through `app/online/`" — the highest-volume fetch path in the system does not. Flagged as an observation for the team to reconcile; no fix proposed or made here (out of scope for a read-only audit).

No other sections were re-derived. The rest of this document's findings stand as originally written.

**Confirmation (this pass): no source code, configuration, database, migration, or dependency was modified.**
