# Duplication / dead-code audit — 2026-09-03

> Full-repo inventory (backend `apps/api/app`, frontend `apps/web`). Relative-volume consolidation onto `features.py::compute_features()` is already done and is **not** re-opened here. `Klines.vol` vs `Klines.amount` is **out of scope** (separate follow-up).

**Author:** agent  
**Method:** AST import census of every `apps/api/app/**/*.py` module (prod vs tests), plus full-repo string search for each Tier 1 candidate. Frontend: every `page.tsx` (38) and every `lib/` / `lib/ui/` import site. Routes: every `@router` / `@app` path vs `apps/web` string hits (dynamic template URLs noted as false negatives).

---

## 1. Backend import-graph summary

Census: 135 Python files under `apps/api/app`. Empty package `__init__.py` files with no importers are **normal** (namespace packages) — not dead.

### 1a. Zero-importer modules (excluding `__init__.py`, entry points)

| Module | Status | Evidence |
|--------|--------|----------|
| `app.ai.agents` | **Removed (Tier 1)** | Zero `from`/`import` in prod and tests |
| `app.ai.router` | **Removed (Tier 1)** | Re-exported `TaskSpec`/`model_for` already imported from `ai.tasks`; FastAPI router is `api/ai.py` |
| `app.ourbit.clients` | **Removed (Tier 1)** | Aliases of `OurbitClient`; `PublicOurbitClient`/`PrivateOurbitClient` never referenced |
| `app.ourbit.ws` | **Removed (Tier 1)** | `ContractSocket` never constructed; ingest is REST-only. Config flags `OURBIT_CONTRACT_WS_*` remain inert (see `/system` `ourbitWsEnabled`) |
| `app.trading.vol_expansion.events` | **Removed (Tier 1)** | Engine writes `STORE.vol_exp_events` inline; API reads the list directly; `events_from_store`/`store_events` had no callers |
| `app.models/` (empty dir) | **Removed (Tier 1)** | No files; only mention was AGENTS.md anti-pattern “do not import `app/models/`” |
| `app.worker_main` | **Keep** | Compose/Docker entry: `python -m app.worker_main` — not imported |
| `app.main` | **Keep** | Uvicorn entry; tests import `app.main:app` |

All other modules have ≥1 production importer (router, ingest, pipeline, or sibling engine).

### 1b. Package-internal only (not dead)

Examples: `performance.rr` ← `performance.engine` only; `vol_expansion.score` ← `vol_expansion.engine` only. These are internal helpers on a live path.

### 1c. True computation duplicates (same formula, equivalent inputs)

| Quantity | Canonical | Also called from | Verdict |
|----------|-----------|------------------|---------|
| `relative_volume` / `volume_ratio` = `vol[-1]/sma(vol,20)` | `features.compute_features` | activity, vol_expansion (`volumeRatio`), flow | **Already consolidated** (prior task). Do not treat remaining *score maps* as duplicates. |
| `volume_zscore` | same | activity (UI remap), vol_expansion (raw) | Shared input; different presentation |
| `oiChange` = `(oi−oi_prev)/oi_prev` | reimplemented in each package with separate prev caches | activity, vol_expansion, flow | **Trivial formula, separate stores.** Merge only if a shared `oi_delta(store, symbol)` helper is wanted — product decision, not a silent-disagree risk like RVOL was. |

**Checked, not a duplicate:**

| Name collision | Why distinct |
|----------------|--------------|
| `volatilityRatio` | Activity/features: ATR÷prior ATR. Vol expansion: mean \|bar Δ\| ÷ 7D mean \|bar Δ\| (multi-horizon ladder). |
| `acceleration` | Activity: Δ activityScore. Vol expansion: horizon vol ladder. Flow: Δ capitalFlowScore. |
| `direction` / `flowBias` | Bar-return sign vs MTF+efficiency vs inflow/outflow hypothesis. |
| `analytics.engine` universe percentiles (24h ticker) vs tape packages (own-history closed bars). | Different question. |

`Klines.vol` is the shared volume *input* for RVOL in all three tape packages. Using `.amount` instead is a **separate** data-definition task — not duplication.

---

## 2. `ai/` live-usage determination

**Hub:** `runtime.py`. HTTP: `api/ai.py` mounted from `main.py`. Worker: `main.py` lifespan `run_worker()` only if `ai_enabled` (default **false**). `worker_main.py` does **not** start AI.

**Outside-`ai/` production callers:**

| Caller | What |
|--------|------|
| `main.py` | `get_runtime()`, optional worker, mount router |
| `api/ai.py` | status/cost/analyze/research/explain/news |
| `api/v1.py` | `/system` snapshot |
| `trading/pipeline.py` | `on_new_signals` → enqueue `SIGNAL_CONTEXT` |
| `workers/ingest.py` | `on_market_tick` → `maybe_enqueue_coins` |
| `trading/lifecycle.py`, `trading/paper.py` | `should_block_entry` (deterministic conflict hold; fail-open) |
| Web `/ai`, `AiPanel`, `SignalPriceChart` | status/news/research/analysis HTTP |

**On the live path (via runtime, even when `ai_enabled` is false the objects exist):** budget, cache, circuit, policy, priority, provider, queue, tasks, schemas, prompts, context, tools (`research()` helpers only), gate.

**LangChain:** only `OpenRouterProvider.chat` (`ChatOpenAI` + `with_structured_output`). No AgentExecutor, no `@tool`.

**Unrelated:** `trading/intelligence.py` `RuleBasedIntelligenceProvider` — deterministic overlay; **no** `app.ai` imports. Docstring forbids future LLM providers in that file.

**Removed scaffolding:** `agents.py` (thin wrappers around `rt.complete`, zero callers), `ai/router.py` (not the FastAPI router).

**Partial / unused task kinds:** `NEWS_CLASSIFICATION`, `NEWS_IMPACT`, `NEWS_EVENT_CLUSTER` are never enqueued in prod; HTTP covers analyze/explain/research. Production RSS is `app.news.engine` via ingest, not `ai.news.RssProvider.ingest_news()`.

**Recommendation:** **keep** the sidecar. Do **not** delete `ai/` as a package. Optional later: drop unused NEWS_* task specs (needs product sign-off; they are reachable from `handle_job` if something enqueued them).

---

## 3. Tier 1 executed

| Item | Proof of zero references | BREAKING |
|------|--------------------------|----------|
| `apps/api/app/models/` | Empty directory; grep `app.models` / `app/models` only hits AGENTS.md warning | **NO** |
| `app/ai/agents.py` | No imports of `app.ai.agents` or `classify_news(` except the file itself | **NO** |
| `app/ai/router.py` | No imports; real router is `api/ai.py` | **NO** |
| `app/ourbit/clients.py` | No `PublicOurbitClient` / `PrivateOurbitClient` / `ourbit.clients` | **NO** |
| `app/ourbit/ws.py` | No `ContractSocket` instantiation; documented dead in `docs/ai/COST_VALUE_AUDIT.md` | **NO** (settings flags unused before and after) |
| `app/trading/vol_expansion/events.py` | No importers; engine+API use `STORE.vol_exp_events` directly | **NO** |

`websockets` stays in `pyproject.toml` (Uvicorn `/ws/*` endpoints).

Stale doc mentions of deleted files (not updated here): `docs/architecture/realtime-architecture.md`, `docs/api/websocket.md`, `docs/architecture/module-ownership.md`, `docs/implementation-plan.md`, `docs/ai/COST_VALUE_AUDIT.md`. Code-map + dependency-map **were** updated.

---

## 4. Tier 2 — used, overlapping, or low-value (do not implement without sign-off)

### 4.1 Tape packages `activity` / `vol_expansion` / `flow`

**Product questions (docs):** activity = unsigned intensity vs own baseline; vol expansion = current abs-vol ≫ multi-day baseline, not BUY/SELL; flow = capital-flow hypotheses (“Not activity”).

**UI:** `/activity`, `/vol-expansion`, `/flow` hit different APIs and boards. **Keep separate.**

**Architecture:** `engine+score+rank+schema+events` is a **package pattern**, not copied scoring math. Flow/activity `events.py` *are* similar alert emitters (`_alert` + `store_events`) — a shared `append_capped_events(store, attr, items, cap=500)` helper would be a small DRY win, not a scoring merge.

**Sketch if merging events helper (not implemented):**

```python
def append_events(store, attr: str, events: list, cap: int = 500) -> None: ...
```

Do **not** merge headline scores.

**Risk:** `needs product decision` only for extracting OI-delta / event-ring helpers. **keep-as-is** for the three products.

### 4.2 `PriceChart` vs `SignalPriceChart`

**Not forks.** `SignalPriceChart` **imports** `PriceChart`.

| | `PriceChart.tsx` (~843) | `SignalPriceChart.tsx` (~393) |
|--|--|--|
| Role | Canvas renderer (candles, pan/zoom, overlays) | Fetch + flags + MAs/SR/VE + `ChartVolPanel` + `AiPanel` |
| Consumers | SignalPriceChart, ReplayWorkspace | `/chart`, `/symbol/[symbol]`, `/signals/[id]` |

**Recommendation:** **keep-as-is**. Merging would push I/O into the renderer replay needs to stay pure.

### 4.3 SVG curves: `EquityCurve` / `DrawdownCurve` / `MomentumFlowChart`

Shared: SVG path, hover index, `.eq-wrap` / `.eq-tip`. Drawdown already imports `sliceEquityRange` from EquityCurve.

Load-bearing differences: dual equity+peak vs inverted DD vs signed momentum with clipPaths and state markers.

**Recommendation:** **defer** a Spark/Axis primitive until a 4th curve appears. Files are small (≈80–140 lines).

### 4.4 `RankTable` vs `PayloadTable` vs inline tables

Typed intel rows vs opaque exchange JSON vs domain columns. **keep-as-is.**

`indicators.ts` / `chartAnalytics.ts` / `ChartVolPanel.tsx` are a pipeline, not copies.

### 4.5 Frontend page content overlap (38 `page.tsx`)

| Finding | Evidence | Recommendation |
|---------|----------|----------------|
| `/account` ≡ `/positions` | `export { default } from "../positions/page"`; **not in nav** | **needs product decision:** redirect `/account` → `/positions` or delete alias |
| `/analytics` ⊂ `/markets` | Same `RankTable` + `GET /markets/rankings?by=anomaly` | **needs product decision:** deep-link Markets with `by=anomaly` and drop `/analytics` from Ops nav |
| `/scanner` ≈ `/markets` | Same table component, **different API** (`/trading/scanner` vs `/markets/rankings`) | **keep** until scanner payload is proven redundant |
| `/` re-exports dashboard | Intentional root | **keep** |
| Trader group | Paper vs live vs orders vs public funding — already source-separated | **keep** |
| Tape trio | Different scores/APIs | **keep** |
| `/chart` vs `/signals` vs `/replay` | Shared chart engine, different jobs | **keep** |
| Research hub / events / analogues | Three endpoints | **keep** |

No unused `lib/` modules (every file has ≥1 importer). Single-consumer UI widgets (TradeDetail, InsightCard, …) are still live.

### 4.6 `vol_expansion.performance_stub`

`GET /vol-expansion/performance` returns a stub. Frontend does not call this path. **needs product decision:** implement or unmount the route. Not deleted (reachable API).

### 4.7 `ai/` unused NEWS_* enqueue paths

See §2. Keep package; optional later prune of unused task kinds.

---

## 5. Backend routes with no frontend string caller

False negatives (dynamic URLs — **do use** from web):  
`/api/v1/trading/performance/${source}` → `/live` and `/paper`.

Infra / not expected from SPA: `/health/live`, `/health/ready`, `/v1/auth/*`, WebSockets.

**Likely unused by this SPA** (static path never appears in `apps/web`; may still be used by tests, curl, or future UI):

| Route | Notes |
|-------|--------|
| `GET /api/v1/ai/usage`, `/markers`, `POST /feedback`, `GET /ai/signals/{sid}` | AI page uses status/news/events/cost/research |
| `PATCH/POST /news/sources/{id}*`, `GET /news/events`, `/signals`, `/timeline`, `/reactions` | News page uses list/sources/poll; chart uses `/news/markers` |
| `GET /trading/activity/weight-ranking`, `/activity/history/{symbol}` | Activity page uses list + matrix + symbol |
| `GET /trading/flow/scanner`, `/flow/matrix` | Flow page uses list + symbol + timeline (has boards, not matrix endpoint) |
| `GET /vol-expansion/signals/history`, `/vol-expansion/performance` | Stub/history unused in UI |
| `GET /trading/features/{symbol}` | Debug/feature dump |
| `GET /sessions/heatmap` | Sessions page builds heatmap client-side from dashboard API |
| `GET /trading/positions*` (paper) | UI uses `/api/v1/positions` (live) and `/trading/paper` |
| `GET /lifecycle/policy`, `/lifecycle/metrics` | No page |
| `POST /signals/evaluate/{symbol}` | No page |
| `POST /backtests/{walk-forward,sensitivity,ablation,sweep}` | Backtest UI uses create/list/get |
| Performance **sub**routes (`/overview`, `/equity`, `/trades`, …) | UI uses full snapshot `/performance/{source}` |
| `POST /watchlists/remove` | Check watchlists page (add exists; remove may be missing) |
| `GET /api/v1/account` | Positions page uses `/positions` |
| `GET /system/stats` | System page may use `/system` + `/traffic` |
| Duplicate intel aliases on `main.py` (`/v1/intel/rankings`, …) | Web uses `/api/v1/markets*` |

**Recommendation:** **do not delete** these routes in this audit. Treat as a follow-up “unmount or document as API-only” list after product review.

---

## 6. CSS

`apps/web/app/globals.css` class selectors were checked against `apps/web/**/*.{ts,tsx}`. **No unused class names** found (`.eq-wrap`, `.tl`, `.heat-cell`, `.life`, `.abar-track`, `.banner` all have TSX users). Near-duplicate *rule blocks* were not found at a copy-paste scale; chart hover chrome is shared via `.eq-wrap` / `.eq-tip` by design.

---

## 7. CI / behavior

Tier 1 only removes unreferenced modules. User-visible behavior unchanged. See test run in the implementing session (`pytest -q`, `npm run lint`).
