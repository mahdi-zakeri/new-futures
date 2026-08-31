<!-- Updated: 2026-08-29 -->

# Project Brain — Ourbit Intelligence

> Persistent context for AI agents joining this project. This document does not replace [`AGENTS.md`](../../AGENTS.md) (invariants, read first, every session) or [`docs/adr/`](../adr/) (the project's existing, append-only decision log). It adds a layer those don't cover: product philosophy, a conceptual vocabulary for "opportunity," and a data-cost/value framework — most of which is **not yet implemented**, and is marked accordingly.

**Tagging legend** — every non-trivial claim below carries one of:

| Tag | Meaning |
|---|---|
| `[FACT]` | Confirmed by reading current code/config in this repo |
| `[DECISION]` | Explicitly approved, evidenced by an ADR or hard-coded invariant |
| `[WORKING MODEL]` | A conceptual model currently being explored — not fully implemented, not yet decided against |
| `[HYPOTHESIS]` | A proposed idea requiring validation before acting on it |
| `[UNKNOWN]` | Not currently known; needs measurement or a decision |
| `[DEPRECATED]` | Previously considered/documented, no longer active |

A hypothesis never gets promoted to a decision inside this file — that requires a real ADR.

---

## 0. Relationship to existing project docs — read this first

Before adding anything here, check whether it already exists:

- **Invariants** (things that must never change without a new ADR) → [`AGENTS.md`](../../AGENTS.md)
- **Decisions** (accepted, dated, with alternatives considered) → [`docs/adr/`](../adr/) — **do not duplicate these here**
- **Code maps / dependency maps / terminology** → [`docs/knowledge/`](../knowledge/)
- **Data schemas** → [`docs/data/`](../data/), [`docs/architecture/data-contracts.md`](../architecture/data-contracts.md)

[`docs/adr/005-ai-engineering-os.md`](../adr/005-ai-engineering-os.md) is itself a decision that **"one fact, one file"** — that duplicating invariants across many AI-facing documents wastes tokens without adding truth, and explicitly rejected "one mega-prompt per domain." This Project Brain is scoped to stay out of that trap: it holds only content genuinely absent elsewhere (product philosophy, the opportunity taxonomy, the data-cost/value framework). See [§27](#27-source-of-truth) and the Known Conflicts section at the end for how this was reconciled.

---

## 1. Project identity

**Project:** Ourbit Intelligence (internal doc name "Ourbit Intel").

`[FACT]` It is a market-intelligence and **paper**-trading workstation for Ourbit USDT-M perpetual futures — public market data first, optional read-only private-account data second. It is explicitly **not** an execution venue (`write_paths_denied` hard-blocks every Ourbit order/position-mutation endpoint — [ADR 004](../adr/004-write-paths-denied.md)) and explicitly **not** a price-prediction product ([`docs/product/overview.md`](../product/overview.md)).

**Current product direction — "Trading Data Decision Maker" framing:**

`[WORKING MODEL]` This session introduces a framing not present anywhere in existing docs: the product's job is to turn market data into *justified* decision support, not to maximize data/indicators/signals/AI/infrastructure for their own sake.

| Traditional Trading Dashboard | Trading Data Decision Maker (this framing) |
|---|---|
| Shows more charts, more indicators | Shows what changed, why it might matter, and what to do about it |
| Data collected because it's available | Data collected because a specific decision needs it |
| Success = feature count | Success = decision quality per unit of cost |

Conceptual objective chain: **Market Data → Information → Opportunity → Risk Understanding → Decision Support.**

The goal is **not**: more data, more indicators, more signals, more charts, more AI, more infrastructure.
The goal **is**: better trading decisions, with data/infrastructure cost that is justified by decision value.

`[FACT]` This framing is compatible with, but not yet expressed in, the existing product docs. `docs/product/overview.md` already states the product is "not a price-prediction product" and lists a `Score` → `Opportunity` → `Signal` pipeline ([`docs/knowledge/terminology.md`](../knowledge/terminology.md)), which is a narrower, already-implemented version of the chain above.

---

## 2. Product philosophy

`[WORKING MODEL]` Conceptual flow (aspirational — see §3 for how it maps onto what's actually implemented):

```
Market Data
    ↓
Data Analysis
    ↓
Market State / Regime
    ↓
Opportunity Detection
    ↓
Opportunity Type
    ↓
Evidence / Confidence
    ↓
Risk Analysis
    ↓
Decision Support
    ↓
Optional Execution
```

This is a conceptual model. It does **not** map 1:1 onto the current implementation — see the domain-model mapping below for what actually exists today.

---

## 3. Domain model

`[FACT]` Terms as they exist in code today ([`docs/knowledge/terminology.md`](../knowledge/terminology.md) is the canonical source; summarized here):

| Term | What it actually is today | Code |
|---|---|---|
| **Intel** | The scored universe of symbols — output of the scoring pipeline | `app/analytics/engine.py::score_universe()` |
| **Score** | 0–100 composite across volatility/momentum/volume/trend/liquidity/funding | `app/analytics/engine.py::score_row()` |
| **Opportunity** (existing meaning) | A *field* — the combined intelligence score for a symbol. **Not** a taxonomy, **not** a signal. | `scores.opportunity` |
| **Market State / Regime** | Deterministic classification: trending / ranging / volatile | `app/trading/regime.py::primary_regime()` |
| **Signal** | A concrete trading recommendation with entry/SL/TP | `app/trading/signals.py::build_signal()` |
| **Strategy** | A named, deterministic rule set (timeframe, filters, thresholds) | `app/trading/strategies.py::STRATEGIES` |
| **Risk Analysis** | Deterministic geometry + validation (ATR-based SL/TP, R:R, exposure) | `app/trading/risk.py` |
| **Paper Trading** | Simulated fills using the *same* functions as live, never touching the exchange | `app/trading/paper.py` |
| **Backtest / Replay** | Historical simulation using the same feature/strategy/risk functions, different clock/fill model | `app/trading/backtest.py`, `app/trading/replay.py` |

`[DECISION]` Explicit distinctions the codebase already enforces (`AGENTS.md` anti-patterns, ADR 004):

- **Opportunity ≠ Strategy** — Opportunity is a score field; Strategy is executable rule logic.
- **Opportunity ≠ Signal** — a high opportunity score does not itself create a Signal; `signals.build_signal()` is a separate step.
- **Signal ≠ Execution** — signals are paper-only; `write_paths_denied` makes real execution structurally impossible today.
- **Prediction ≠ Guarantee** — `docs/product/overview.md`: "It is not a price-prediction product."
- **Market State ≠ Opportunity** — Regime (`regime.py`) is a separate classification from the Opportunity score.
- **Activity ≠ Opportunity ≠ Signal** and **Volatility Expansion ≠ directional** — both explicit anti-patterns in `AGENTS.md`.

`[WORKING MODEL]` The taxonomy in §4 below ("Opportunity Type") is a *new* proposed sub-classification of what currently is just one scalar `scores.opportunity` field. It is not implemented. See Known Conflicts at the end — this is the single biggest terminology collision in this document.

---

## 4. Opportunity taxonomy `[WORKING MODEL] — not implemented, not finalized`

None of the six categories below exist in code today. They are a proposed way to later sub-classify *why* a symbol scored well, which the current single `opportunity` scalar cannot express.

### 1. Prediction
- **Question answered:** What may happen before the major move begins?
- **Evidence (typical):** early participation/volume divergence, compressing range, funding/OI build-up with no price move yet.
- **Example:** a low-volume coin shows early signs that participation may expand.
- **Potential strategies:** early accumulation entries, small size, wide invalidation.
- **Risks:** high false-positive rate; move may never materialize.
- **Character:** predictive / leading.

### 2. Momentum / Surfing
- **Question answered:** What is already happening, and can I participate in continuation?
- **Evidence (typical):** volume expansion already underway, strong directional price move, pullback structure.
- **Example:** volume expands, price moves strongly, pullback creates a continuation entry.
- **Potential strategies:** breakout-continuation, pullback entries in trend.
- **Risks:** chasing extended moves; regime reversal.
- **Character:** reactive / confirming.

### 3. Event Reaction
- **Question answered:** Did something (news, funding flip, listing, liquidation cascade) just change the picture?
- **Evidence (typical):** a discrete trigger correlated with a price/volume/funding discontinuity.
- **Example:** funding rate flips sign sharply alongside a volume spike.
- **Potential strategies:** fade-the-spike or ride-the-reaction, event-specific risk sizing.
- **Risks:** noisy attribution — the "event" may be coincidental.
- **Character:** reactive, discrete-trigger.

### 4. Mean Reversion
- **Question answered:** Has price moved further from a reference (VWAP, range mean) than is typically sustained?
- **Evidence (typical):** extreme z-score / percentile-rank reading with no trend confirmation, thin follow-through.
- **Example:** a low-liquidity name spikes on thin volume, then reverts.
- **Potential strategies:** fade extremes, range-bound entries.
- **Risks:** fighting a genuine regime change (fading a real breakout).
- **Character:** reactive / counter-trend.

### 5. Relative Value / Arbitrage
- **Question answered:** Is this symbol mispriced relative to a peer, index, or its own funding/spot basis?
- **Evidence (typical):** cross-symbol correlation breakdown, funding/basis divergence.
- **Example:** two historically correlated symbols diverge without a clear individual cause.
- **Potential strategies:** pairs/relative entries (not currently implementable — no cross-symbol strategy engine exists today).
- **Risks:** correlation regimes break; requires infrastructure not yet built.
- **Character:** relative / structural.

### 6. Capital Rotation
- **Question answered:** Is capital rotating between sectors/symbols (e.g., majors → alts) in a way that predicts which names get attention next?
- **Evidence (typical):** aggregate flow/volume-share shifts across the universe, not just one symbol.
- **Example:** alt-coin volume share rises broadly while BTC dominance in volume falls.
- **Potential strategies:** rotate ranked watchlist toward the receiving cohort.
- **Risks:** universe-wide noise; needs a robust flow baseline (existing `app/trading/flow/` is single-symbol-oriented today, per `docs/knowledge/terminology.md`: "Capital Flow — money flow direction from large/aggregate trades. NOT smart money").
- **Character:** universe-relative / macro.

`[WORKING MODEL]` This taxonomy is proposed, not decided. Do not build code against it without a real ADR.

---

## 5. Prediction vs. Surfing

This is the single most important distinction in the taxonomy above, called out separately because it drives materially different evidence, risk, and timing:

- **Prediction** — "What may happen *before* the major movement begins?" Example: a low-volume coin shows evidence that volume/participation may expand significantly in the future. Acting early, high uncertainty, asymmetric risk/reward if right.
- **Momentum / Surfing** — "What is already happening, and is there an opportunity to participate in continuation?" Example: volume suddenly expands, price moves strongly, a pullback creates a potential continuation opportunity. Acting on confirmed motion, lower uncertainty per-trade but the "easy" edge is already partly captured by the market.

`[WORKING MODEL]` No code today distinguishes these two modes; `scores.opportunity` and `regime.py` are blind to this axis.

---

## 6. Data decision philosophy `[WORKING MODEL]`

**More data ≠ better decisions.** The system should not collect data merely because it's available. For every dataset, ask:

1. What decision does it improve?
2. What opportunity type does it help detect?
3. What risk does it help understand?
4. Can it be recomputed?
5. Can it be acquired on demand?
6. What does it cost (network/storage/CPU/API budget)?
7. How long must it live?
8. Is permanent retention justified?

Core principle: **data should earn its storage.**

`[FACT]` The codebase already applies a partial version of this in one place: [`app/online/`](../architecture/ai-operating-system.md) — `ONLINE_DATA_ENABLED`, `ONLINE_DATA_FEATURES`, `ONLINE_DATA_SOURCES`, `ONLINE_DATA_HOURLY_REQUESTS`/`BYTES`, `ONLINE_DATA_DAILY_REQUESTS`/`BYTES` in `.env.example` — a budgeted, per-feature gate on external data fetches (`app/online/gate.py`, `app/online/policy.py`, `app/online/registry.py`). This is real, existing infrastructure for exactly the cost-awareness principle this section is arguing for — it is not merely aspirational. See §15.

---

## 7. Data value vs. data cost `[WORKING MODEL]`

**Data cost:** network, storage, CPU, RAM, DB I/O, external API usage, infrastructure, maintenance, operational complexity.

**Data value:** decision improvement, risk reduction, opportunity detection, backtesting, research, validation, performance analysis, uniqueness, reproducibility.

Conceptual relationship: `Data → Information → Opportunity → Decision Quality`. The objective is **not** maximum data volume — it is maximum useful decision intelligence per unit of cost.

`[UNKNOWN]` No feature-level cost/value scoring exists in code today (see §17–19 — this requires new observability, not yet built).

---

## 8. Data lifecycle `[WORKING MODEL]`

Conceptual tiers — **do not** conflate storage technology with lifetime (Redis ≠ automatically short-term; Postgres ≠ automatically long-term):

```
DATA
 ├── Persistent   — long-term value justifies retention
 ├── Cached       — fast/repeated access and/or expensive to re-acquire
 └── Ephemeral    — needed only for one job/computation
```

`Storage Tier = Lifetime + Access Pattern + Value + Recomputability + Acquisition Cost + Storage Cost`

**What's actually implemented today** `[FACT]` (per [ADR 002](../adr/002-data-storage-strategy.md), `infra/clickhouse/init.sql`, `apps/api/app/storage/persist.py`):

| Store | Role today | TTL / retention |
|---|---|---|
| Redis | Hot cache, cross-process sync (`intel:universe`, `intel:alerts`, `intel:trading`) | **300s**, set via `redis.set(..., ex=300)` in `persist.py` |
| ClickHouse `ticker_snapshots` | Historical analytics, append-only | 30 days (`infra/clickhouse/init.sql` TTL) |
| ClickHouse `klines` | Table exists, schema defined | 180 days TTL defined, but **worker does not insert into it** — table is unused at runtime (`docs/product/overview.md`) |
| PostgreSQL | Transactional (signals, strategies, AI audit) | Schema exists; **almost no runtime writes** today — described in the roadmap as "documentation schema" |
| In-memory (`STORE`) | Raw trades (last 50 prints), order book (last snapshot) | Not persisted |

`[WORKING MODEL]` Do not conclude all data should be ephemeral — the correct question per dataset is "what is the expected future value of retaining this data?", not a blanket policy.

---

## 9. On-demand data acquisition `[WORKING MODEL]`

Proposed flow, not implemented as a general mechanism today:

```
Backtest Request
    ↓
Symbol + Strategy + Time Range + Required Timeframes
    ↓
Determine Required Dataset
    ↓
Acquire
    ↓
Temporary Cache
    ↓
Run Backtest
    ↓
Return Result
    ↓
Expire
```

`[FACT]` Today, per `docs/product/overview.md` and the roadmap, backtest/replay depend on **live REST + in-memory series** — there is no persisted historical-kline store to acquire from on demand (klines table is unused, per §8). Roadmap P1 explicitly lists "Persist klines (ClickHouse) — Replay/backtest today depend on live REST + in-memory series" as an open priority, not a done decision.

---

## 10. Backtesting as the canonical lifecycle example

A backtest for `Coin X / Strategy Y / Time Range Z` does not automatically require permanent storage of historical candles for every asset/timeframe.

`[WORKING MODEL]` potential model: on-demand acquisition → temporary storage → backtest → result → expiration.

**Open questions (explicitly not decided):**
- Ourbit API rate limits for bulk historical kline pulls — `[UNKNOWN]`
- Download latency at backtest-request time — `[UNKNOWN]`
- How far back historical data is actually available from Ourbit — `[UNKNOWN]`
- Reproducibility: roadmap P1 flags "Dataset id on every backtest/replay" as an open requirement (§48 reference in `docs/product/roadmap.md`), not yet implemented
- Data consistency between a fresh on-demand pull and a previously cached run — `[UNKNOWN]`
- User experience impact of acquisition latency at request time — `[UNKNOWN]`

---

## 11. Current infrastructure context

`[FACT]` — verified against `docker-compose.yml`, `docker-compose.vps.yml`, `apps/api/pyproject.toml`, `apps/web/package.json`:

| Technology | Status |
|---|---|
| Python 3.11+, **FastAPI** (not Django) | `[FACT]` — [ADR 001](../adr/001-architecture-decisions.md) |
| PostgreSQL 16-alpine | `[FACT]` — always in `docker-compose.yml`; excluded by default on the VPS overlay |
| Redis 7-alpine (128mb, allkeys-lru) | `[FACT]` |
| ClickHouse 24.8 | `[FACT]` — **compose profile `clickhouse`, not started by default** |
| Kafka, Qdrant, Elasticsearch, Kong, Kubernetes, Grafana | **Not present anywhere in this repo** — do not assume they exist |
| Prometheus | `[FACT]` — compose profile `obs`, not started by default; `prometheus-client` used in `app/observability/metrics.py`, `/metrics` endpoint exists |
| Next.js 14.2, React 18.3, TypeScript 5.6 | `[FACT]` — `apps/web/package.json`; minimal extra UI deps (no Shadcn/TanStack in `package.json` despite being discussed in `architecture/ai-operating-system.md`) |
| SQLAlchemy async + asyncpg | `[FACT]` in `pyproject.toml` — **nuance**: ADR 001 states "No ORM," but `sqlalchemy[asyncio]` is a listed dependency. Not resolved here — see Known Conflicts. |
| Docker Compose (two variants: full stack, VPS-constrained) | `[FACT]` — no Kubernetes manifests found |

---

## 12. Trading data — implementation status

`[FACT]` unless noted:

| Category | Status | Notes |
|---|---|---|
| OHLCV / Klines | IMPLEMENTED (live enrichment) / PARTIALLY_IMPLEMENTED (historical) | CH `klines` table exists but unused; live series is in-memory only |
| Volume | IMPLEMENTED | ticker fields + volume anomaly scoring |
| Open Interest | PARTIALLY_IMPLEMENTED | "Component exists, usually UNAVAILABLE" — roadmap P2 |
| Funding Rate | IMPLEMENTED (current) / PLANNED (history) | current rate scored; funding-history-in-features is "stubs today" per roadmap |
| Liquidations | **NOT_SUPPORTED** (explicit product decision to leave unsupported) | roadmap: "Keep NOT_SUPPORTED until Ourbit path confirmed" |
| Order Book / Depth | IMPLEMENTED | `STORE.depths`, top-N |
| Trades / Deals | IMPLEMENTED | `STORE.deals`, aggregated from Ourbit deals endpoint |
| Market Structure / Regime | IMPLEMENTED | `app/trading/regime.py` |
| Position Data (private, read-only) | IMPLEMENTED | `private_get` — open/history positions, orders |
| Account Performance | IMPLEMENTED | `app/trading/performance/` |
| Historical Data (persisted) | PARTIALLY_IMPLEMENTED | only `ticker_snapshots` (30d); klines not persisted |
| Market-wide Statistics | IMPLEMENTED | universe percentile ranks |

---

## 13. Current analytical philosophy

`[DECISION]` — [ADR 003](../adr/003-ai-sidecar-pattern.md), `AGENTS.md`:

Core analytics are **rule-based, data-driven, deterministic, explainable**. `strategies.py`, `risk.py` (validate), `signals.py` evaluation must never call an LLM. AI (LangChain + OpenRouter) is a **sidecar**: it stamps signals asynchronously after the fact, is budget-capped ($10/day, 20 req/min default), circuit-broken (trips after 5 consecutive failures), and cannot affect signal generation, risk validation, position sizing, exit decisions, or scoring weights. Future AI capabilities (news analysis, NL interpretation, research assistance) are explicitly scoped to stay separate from core analytics unless a new ADR changes this.

---

## 14. Explainability `[WORKING MODEL]`

The system should ideally answer **why**, not merely **what**. Conceptual target output (not confirmed as an actual API/UI contract today — needs verification against `apps/api/app/api/v1.py` and the frontend before treating as fact):

```
Opportunity: Momentum / Surfing
Direction: LONG
Evidence: Volume expansion, OI expansion, trend continuation, relative strength
Risk: High volatility, nearby resistance
Invalidation: Structure breakdown, volume collapse
Decision: Monitor / Wait / Enter / Avoid
```

`[FACT]` Signals today do carry `reasons`/weights per `docs/implementation-plan.md` ("RSI ATR MACD tags reasons weights... reasons non-empty") and an `aiContext` stamp (ADR 003), which is a partial, already-implemented version of "evidence." The structured Opportunity-Type/Invalidation/Decision-output framing above is not confirmed as implemented and should be verified in `app/trading/signals.py` before being treated as current behavior.

---

## 15. Online data control

`[FACT]` — this is **already implemented**, not merely a working model: `app/online/gate.py` (master switch), `app/online/policy.py` (rules per data source, budget limits), `app/online/registry.py` (declared data sources), `app/online/scope.py` (per-request symbol/timeframe/feature scoping). Config: `ONLINE_DATA_ENABLED`, `ONLINE_DATA_MODE`, `ONLINE_DATA_FEATURES`, `ONLINE_DATA_SOURCES`, `ONLINE_DATA_TYPES`, `ONLINE_DATA_SYMBOL_MODE`, `ONLINE_DATA_SYMBOLS`, `ONLINE_DATA_TIMEFRAMES`, `ONLINE_DATA_MIN_INTERVAL_SECONDS`, `ONLINE_DATA_HOURLY_REQUESTS`/`BYTES`, `ONLINE_DATA_DAILY_REQUESTS`/`BYTES` (`.env.example`). `AGENTS.md` anti-pattern #10: "Do not bypass the online data policy gate. Every external data fetch must pass through `app/online/`."

Whether `ONLINE_DATA_FEATURES` supports fully independent per-feature ON/OFF toggling as granular as the conceptual `Feature A → ON / Feature B → OFF` diagram implies has **not** been verified line-by-line in this pass — worth a follow-up `Read` of `app/online/policy.py` before relying on the exact granularity.

---

## 16. Current cost problem

`[UNKNOWN — reported, not verified in this repo]`

The task that produced this document stated: *"The deployed system has generated approximately 400 GB network traffic within approximately two days."* This is recorded here as **reported operational context supplied outside this repository** — a targeted search of `docs/`, source code, and `git log --all` found **no mention** of this incident, no traffic/bandwidth monitoring code, and no CHANGELOG entry. If this happened, its cause is not yet established and must not be assumed. Candidate areas to investigate (not root-caused): API polling frequency (`TICKER_POLL_SECONDS`, `KLINE_ENRICH_SECONDS`, `INGEST_MICRO_SECONDS` in `.env.example`), duplicate downloads, background job frequency, ClickHouse/Postgres replication (unlikely — single-node compose, no replication configured), logging volume, metrics scrape frequency, cache misses forcing re-fetch, repeated historical downloads, data duplication, unbounded retention. **Measure before acting** — see §17.

---

## 17. Cost / value investigation strategy

Strategy: **measure first.** The system should eventually be able to answer: which feature consumes the most traffic? the most storage? generates the most DB writes? which API is called most? which job consumes the most CPU/memory? which feature provides the most decision value?

```
Production Metrics + Codebase Analysis + Database Statistics + Network Statistics + Feature Usage
        ↓
   Cost / Value Matrix
        ↓
    Optimization
```

`[UNKNOWN]` None of this attribution exists today. `app/observability/metrics.py` exposes Prometheus counters/gauges/histograms, but per-feature/per-data-source cost attribution has not been verified to exist — needs a direct read of that file's metric definitions before claiming otherwise.

---

## 18. Feature cost / value

Every major feature should eventually be evaluated on technical cost (network, storage, CPU, RAM, API, DB I/O, maintenance) against business/trading value (decision impact, risk reduction, opportunity quality, backtesting value, research value, user value). Where value is unknown: **measure first**. Never remove a feature solely because it looks expensive in static code; never keep one solely because it sounds useful.

---

## 19. Observability

`[FACT]` `/health`, `/health/live`, `/health/ready`, `/metrics` exist (`apps/api/app/main.py`); `prometheus_client` is used (`app/observability/metrics.py`); logging is stdlib `logging`, **not** structlog (verified — no structlog import found anywhere in `apps/api`).

`[WORKING MODEL]` Feature-level attribution dimensions (`feature`, `data_source`, `symbol`, `timeframe`, `operation`, `storage_tier`, `job_type`) are proposed, not confirmed as existing metric labels. No metrics were added as part of this documentation task — implementing them requires its own ADR/PR.

---

## 20. Future feature contract `[WORKING MODEL — proposed development guideline]`

Every future trading feature should conceptually define: Purpose · Opportunity Type · Market State dependency · Required Data · Data Lifetime · Storage Tier · Analysis Logic · Evidence · Confidence · Risk · Invalidation · Decision Output · Data Acquisition · Online Data Dependency · Expected Cost · Expected Value.

---

## 21. Development principles

**Prefer:** evidence, measurement, simplicity, explainability, reuse, existing architecture, cost awareness, incremental changes.

**Avoid:** data hoarding, premature abstraction, premature AI, unnecessary infrastructure, unbounded retention, duplicate pipelines, feature complexity without measurable value, refactoring without clear benefit.

`[FACT]` This aligns with the project's own existing principle in ADR 005: "Duplicating the same invariants in seven fat rules... increases tokens without increasing truth."

---

## 22. AI agent working style

Future AI agents must: understand existing architecture first (read `AGENTS.md`, then this file, then only the relevant `docs/knowledge/` entries); reuse existing patterns; avoid unnecessary refactoring; distinguish facts from assumptions; challenge questionable decisions; never invent runtime metrics; never claim an API exists without verification; never assume a feature is implemented without checking; consider production impact, cost, observability, rollback.

When uncertain, say **UNKNOWN / NEEDS MEASUREMENT** rather than guessing.

`[FACT]` This project already has its own, more detailed version of this instruction set — see `AGENTS.md` "Session Lifecycle" and "Token Optimization Rules," and the Codebase Memory MCP tools (`search_graph`, `trace_path`, `get_code_snippet`, `get_architecture`) which are preferred over raw file reads or grep for code discovery. Follow those mechanics; this section is the philosophy behind them.

---

## 23. Code change rule

If a decision requires code/config/database/API/infrastructure changes: **do not implement immediately.** First formulate Objective, Context, Current behavior, Desired behavior, Scope, Non-goals, Architecture impact, Data impact, Performance impact, Cost impact, Backward compatibility, Risks, Tests, Observability, Rollback — then produce an implementation prompt. If the discussion is conceptual and doesn't require code, do not generate an implementation prompt.

---

## 24. Decision recording

See [`docs/ai/DECISIONS.md`](DECISIONS.md) — and read its note about why it's a thin index into `docs/adr/` rather than a parallel decision log.

---

## Open Questions

- Which data genuinely improves decision quality? `[UNKNOWN]`
- What is causing the reported 400GB/2-day traffic? `[UNKNOWN — unverified in this repo, see §16]`
- Which data should be persistent vs. cached vs. ephemeral, dataset by dataset? `[UNKNOWN]` — only a coarse policy exists today (§8)
- What can safely be acquired on demand vs. must be pre-persisted? `[UNKNOWN]` — blocked on Ourbit historical-data availability/rate limits (§10)
- Which opportunity types (§4) have the highest value? `[UNKNOWN]` — taxonomy itself is unimplemented
- Which features justify their infrastructure cost? `[UNKNOWN]` — no cost/value attribution exists yet (§17)
- Which features should run continuously vs. on demand? `[UNKNOWN]`
- How should confidence be calculated for a signal/opportunity? `[UNKNOWN]` — `reasons`/weights exist (§14) but no unified confidence score was found
- How should market regime influence opportunity ranking? `[UNKNOWN]` — regime and opportunity are currently separate, per §3
- What data retention policies are justified beyond the current fixed TTLs (§8)? `[UNKNOWN]`

---

## Project evolution

```
Trading App → Trading Analytics → Trading Assistant → Data Decision Maker
```

`[WORKING MODEL]` This describes an intended direction of travel — moving from "collect and display data" toward "acquire the right data to improve decisions." The current implementation (§3, §12) sits closer to "Trading Analytics/Assistant" than to "Data Decision Maker": scoring, strategies, signals, paper trading, and AI sidecar all exist; the cost/value-driven data-acquisition framework (§6–§10, §16–§19) does not yet exist in code.

---

## 27. Source of truth

| Document | Role |
|---|---|
| This file (`PROJECT_BRAIN.md`) | High-level persistent context — product philosophy, proposed taxonomy, data philosophy. Not a substitute for the below. |
| [`DECISIONS.md`](DECISIONS.md) | Thin index into the real decision history |
| [`AGENTS.md`](../../AGENTS.md) | Invariants — always-on, read every session |
| [`docs/adr/`](../adr/) | **Canonical, append-only decision history** |
| [`docs/knowledge/`](../knowledge/) | Code maps, dependency maps, terminology — technical architecture truth |
| Source code | Implementation truth |
| Runtime metrics (Prometheus `/metrics`) | Production behavior truth — mostly unattributed per-feature today (§17, §19) |

---

## Known Conflicts / Needs Validation

Discovered while writing this document — **not silently resolved**:

1. **"Opportunity" terminology collision.** `docs/knowledge/terminology.md` defines `Opportunity` as an existing scalar field (`scores.opportunity`). This document's §4 proposes an "Opportunity Type" taxonomy (Prediction/Surfing/Event Reaction/Mean Reversion/Relative Value/Capital Rotation) as a *new*, unimplemented sub-classification of that same word. Anyone extending the taxonomy into code should rename one of the two concepts to avoid ambiguity — not yet decided which.
2. **Redis TTL discrepancy.** `docs/data/retention.md` states "Redis intel: 30s." Actual code (`apps/api/app/storage/persist.py`, `redis.set(..., ex=300)`) and two other docs (`docs/data/redis-schema.md`, `docs/architecture/data-contracts.md`) agree on **300s**. `retention.md` appears stale and should be corrected by whoever owns it — not corrected here, since this task is documentation-only and that file wasn't the target.
3. **ADR 001 "No ORM" vs. `pyproject.toml` — RESOLVED (2026-08-29, verification pass).** Repo-wide grep for `sqlalchemy|SQLAlchemy|create_engine|async_sessionmaker|Session\(|select\(|Table\(` across `apps/api/app/` (including `storage/persist.py`) found **zero usage**. `sqlalchemy[asyncio]` is a declared but dead dependency in `pyproject.toml` — ADR 001's "No ORM" is accurate for the code as it stands today. The dependency itself is unused weight, not evidence of hidden ORM usage. (Separately, the same verification pass found `observability/deps.py::ping_postgres()` is the *only* `asyncpg` usage anywhere in `apps/api/app`, and it's a health-check only — `SELECT 1`/size/activity — no writer of any kind exists in the codebase for the 23-table Postgres schema. See `docs/ai/COST_VALUE_AUDIT.md` verification addendum for the same finding from the cost-audit angle.)
4. **This task's own template vs. ADR 005.** The task instructions requested `docs/ai/PROJECT_BRAIN.md` and `docs/ai/DECISIONS.md` as new persistent-context files. ADR 005 already decided against exactly this kind of proliferation ("one mega-prompt per domain — rejected; copies invariants and rot"). Resolution taken here: `PROJECT_BRAIN.md` was scoped to hold *only* content that is genuinely new (product philosophy, taxonomy, data-cost framework) and cross-references rather than restates `AGENTS.md`/`docs/adr/`/`docs/knowledge/`; `DECISIONS.md` was written as a thin pointer, not a parallel log. Whether this new file should exist at all, long-term, is itself an open product/process question for the project owner — not decided unilaterally here.
5. **`docs/architecture/ai-operating-system.md` mentions Shadcn/TanStack** as part of a discussed UI direction, but `apps/web/package.json` has no such dependencies. Not investigated further in this pass — flagged for whoever owns frontend docs.
6. **Opportunity taxonomy now exists in two documents with independently-written wording.** [`docs/product/domain-model.md`](../product/domain-model.md) §3 was created as the canonical *product-doc* version of the same six-category Opportunity Type taxonomy this file's §4 describes (Prediction, Momentum/Surfing, Event Reaction, Mean Reversion, Relative Value/Arbitrage, Capital Rotation). Both exist, both are `[WORKING MODEL]`/`[CONCEPTUAL]`, and their per-category text differs (this file adds "Character: predictive/leading" style tags, typical evidence, and risks per category; `domain-model.md` instead maps each category to its closest existing strategy/code and carries the `terminology.md` disambiguation table). Neither has been deleted or merged — per ADR 005's "one fact, one file" principle this is exactly the kind of drift that document was meant to prevent, but reconciling two audience-different docs (AI-agent context here vs. product SSOT there) is a judgment call left to the project owner, not made unilaterally in this pass. Until reconciled: treat `docs/product/domain-model.md` §3 as canonical for the taxonomy's *definition and code-mapping*; treat this file's §4–§5 as supplementary color (evidence/risk/character framing, and the Prediction-vs-Surfing distinction) for an agent that needs the reasoning, not just the list.
