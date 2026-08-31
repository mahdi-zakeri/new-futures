# AGENTS.md — Ourbit Intelligence

> **Read this file first. Every session. Every agent. No exceptions.**

Ourbit Intelligence is a trading intelligence dashboard for the Ourbit USDT-M perpetual futures exchange. It monitors public market data, scores symbols by unusual volatility/momentum/volume/liquidity/order-flow, and provides a paper-trading signal lifecycle with risk management. A sidecar AI layer (LangChain + OpenRouter) provides optional market analysis — never placed in the main trading path.

**AI-OS:** conversation is disposable; repo is memory. Kernel rule `.cursor/rules/00-ai-os.mdc`. Retrieval: `docs/knowledge/retrieval-protocol.md`. New chat protocol: `docs/working-memory/conversation-protocol.md`. One agent file from `docs/prompts/agents/`. Spec: `docs/architecture/ai-operating-system.md`.

Graph project name: **`home-mahdi-w-futures`** (not `futures`). Docs are not in the graph.

## Repository Structure

```
futures/
├── apps/
│   ├── api/                     # Python FastAPI backend
│   │   └── app/
│   │       ├── main.py          # FastAPI entry point (http server + ingest lifecycle)
│   │       ├── worker_main.py   # Standalone worker entry (no HTTP)
│   │       ├── config.py        # Pydantic Settings (all env vars)
│   │       ├── ourbit/          # Ourbit exchange client (REST, WS, signing)
│   │       ├── analytics/       # Scoring engine, alerts (pure functions)
│   │       ├── trading/         # Strategies, risk, lifecycle, paper, backtest, sessions, regime
│   │       │   ├── activity/    # Market activity (تحرک) scoring
│   │       │   ├── flow/        # Capital flow scoring
│   │       │   ├── vol_expansion/ # Volatility expansion detection
│   │       │   └── performance/ # Trader performance analytics (closed P&L, R:R, behavior)
│   │       ├── ai/              # AI sidecar (LangChain, budget, policy, cache) — NEVER in main path
│   │       ├── news/            # RSS ingestion, sentiment, reactions, event extraction
│   │       ├── workers/         # IngestWorker (ticker poll, kline enrich, depth, deals)
│   │       ├── storage/         # Persistence (Redis/PG/CH) + MemoryStore (tests)
│   │       ├── security/        # Auth (cookie JWT), dependency injection
│   │       ├── observability/   # Prometheus metrics, usage tracking
│   │       ├── online/          # Online data policy gate (budget, scope, registry)
│   │       ├── domain/          # Pydantic domain models (Ticker, Candle, Trade, OrderBook)
│   │       ├── models/          # (empty — models live in domain/)
│   │       └── api/             # API routers: v1, ai, news, online, replay, trading
│   └── web/                     # Next.js App Router — `app/*/page.tsx` (nav: `layout.tsx`)
├── docs/                        # SSOT: architecture, adr, knowledge, prompts, playbooks, working-memory
├── infra/                       # Docker init scripts, Prometheus config
├── scripts/                     # Utility scripts
├── docker-compose.yml           # Full stack: postgres, redis, clickhouse, api, worker, web
└── docker-compose.vps.yml       # VPS deployment variant
```

## Key Conventions

- **No LLM in strategy evaluation.** `strategies.py`, `risk.validate`, `evaluate_symbol` are pure deterministic functions.
- **No exchange writes.** `write_paths_denied` blocks all Ourbit private order endpoints. The adapter refuses trading/cancel/leverage paths.
- **AI is a sidecar.** `app/ai/` never runs in the main scoring or signal path. It is gated, budgeted, and optional.
- **Activity ≠ Opportunity ≠ Signal.** Activity (تحرک) is a market metric. It is not a trade signal.
- **Volatility Expansion ≠ BUY/SELL.** Expansion detection is informational, not directional.
- **Historical data integrity.** At time T, only data with close-time ≤ T may affect decisions (`mtf.slice_completed`).
- **Redis is the cross-process cache.** When ingest runs in the worker, Redis is the source of truth for the API process.
- **MemoryStore for tests.** `MEMORY_STORE=true` uses in-memory dicts; no external DBs needed.
- **Session cookie auth.** JWT in httpOnly cookie. Browser never talks to Ourbit directly.
- **Ourbit intervals use exchange naming.** `Min1`, `Min5`, `Min60`, `Hour4`, `Day1`. Never `1h` or `1d` in API calls.
- **orjson everywhere.** Serialization uses `orjson`, not `json`.

## Topic → File Map

| Topic | Read this first |
|-------|----------------|
| Architecture overview | `docs/architecture/overview.md`, `docs/architecture/system-architecture.md` |
| Backend entry point | `apps/api/app/main.py` |
| Worker entry point | `apps/api/app/worker_main.py` |
| Configuration | `apps/api/app/config.py` |
| Ourbit client | `apps/api/app/ourbit/rest.py`, `apps/api/app/ourbit/signing.py` |
| Scoring engine | `apps/api/app/analytics/engine.py` |
| Strategies | `apps/api/app/trading/strategies.py` |
| Risk management | `apps/api/app/trading/risk.py` |
| Signal lifecycle | `apps/api/app/trading/lifecycle.py`, `apps/api/app/trading/signals.py` |
| Paper trading | `apps/api/app/trading/paper.py` |
| Backtesting | `apps/api/app/trading/backtest.py` |
| Features | `apps/api/app/trading/features.py` |
| Regime detection | `apps/api/app/trading/regime.py` |
| Multi-timeframe | `apps/api/app/trading/mtf.py` |
| Sessions | `apps/api/app/trading/sessions.py` |
| Activity scoring | `apps/api/app/trading/activity/` |
| Flow scoring | `apps/api/app/trading/flow/` |
| Vol expansion | `apps/api/app/trading/vol_expansion/` |
| Performance analytics | `apps/api/app/trading/performance/` |
| AI sidecar | `apps/api/app/ai/runtime.py`, `apps/api/app/ai/gate.py` |
| News pipeline | `apps/api/app/news/engine.py` |
| Ingest worker | `apps/api/app/workers/ingest.py` |
| Storage / persistence | `apps/api/app/storage/persist.py` (Redis/PG/CH), `apps/api/app/storage/memory.py` |
| Auth & security | `apps/api/app/security/auth.py`, `apps/api/app/security/deps.py` |
| Online data policy | `apps/api/app/online/policy.py`, `apps/api/app/online/gate.py` |
| Domain models | `apps/api/app/domain/models.py` |
| API routers | `apps/api/app/api/v1.py` |
| Frontend pages | `apps/web/app/*/page.tsx` |
| UI/UX contract | `docs/product/design/DESIGN_SYSTEM.md` |
| Domain model / Opportunity taxonomy | `docs/product/domain-model.md` (conceptual — not a code contract) |
| Docker | `docker-compose.yml` |
| Data model | `docs/data/data-model.md` |
| Redis schema | `docs/data/redis-schema.md` |
| ClickHouse schema | `docs/data/clickhouse-schema.md` |
| AI-OS / retrieval | `docs/knowledge/retrieval-protocol.md` |
| Agent roles | `docs/prompts/agents/README.md` |

## Anti-Patterns — DO NOT

1. **Do not add LLM calls to `strategies.py`, `risk.py`, or `signals.py`.** These must remain deterministic.
2. **Do not add Ourbit write endpoints.** The `write_paths_denied` blocklist is intentional. The adapter is read-only.
3. **Do not use `json` module.** Use `orjson` for all serialization.
4. **Do not use Ourbit interval names like `1h` or `1d` in API calls.** Use `Min60`, `Day1`.
5. **Do not call Ourbit private endpoints from the browser.** All exchange calls go through the API.
6. **Do not assume Redis keys.** Check `docs/data/redis-schema.md`. Keys evolve; grep the code if unsure.
7. **Do not treat Activity as a signal.** Activity is a market metric, not a trading recommendation.
8. **Do not treat Volatility Expansion as directional.** It does not mean BUY or SELL.
9. **Do not import from `app/models/`.** Domain models are in `app/domain/models.py`.
10. **Do not bypass the online data policy gate.** Every external data fetch must pass through `app/online/`.

## Codebase Memory (MCP)

The project has `codebase-memory-mcp` configured in `.cursor/mcp.json`. Use it for code discovery:

```
# Find a function, class, or variable
search_graph(query="volatility scoring", project="home-mahdi-w-futures")

# Trace who calls a function or what it calls
trace_path(function_name="evaluate_all", project="home-mahdi-w-futures", direction="outbound")

# Read specific function/class source
get_code_snippet(qualified_name="app.trading.strategies.evaluate_all", project="home-mahdi-w-futures")

# Complex graph queries (Cypher)
query_graph(query="MATCH (f:Function) WHERE f.name STARTS WITH 'validate' RETURN f.qualified_name", project="home-mahdi-w-futures")

# High-level architecture
get_architecture(project="home-mahdi-w-futures")

# Detect changes since a git ref
detect_changes(project="home-mahdi-w-futures", since="HEAD~5")
```

**Always prefer graph search over grep/glob for code discovery.** Fall back to grep only for string literals, error messages, or non-code files.

## Working Memory

At session start, after reading this file, read only the working-memory files relevant to your task:

| Task area | Read |
|-----------|------|
| Backend changes | `docs/knowledge/code-map.md`, `docs/knowledge/dependency-map.md` |
| Frontend changes | `docs/product/design/DESIGN_SYSTEM.md`, `docs/knowledge/code-map.md` (frontend section) |
| Strategy / signal work | `docs/knowledge/terminology.md` |
| Database changes | `docs/knowledge/code-map.md` (storage section), `docs/data/data-model.md` |
| Error debugging | `docs/knowledge/error-catalog.md` |
| Architecture decisions | `docs/architecture/overview.md` |
| Incident / empty UI | `docs/working-memory/known-issues.md` |
| Chat hygiene | `docs/working-memory/conversation-protocol.md` |

Do not read all working-memory files — only the ones relevant to your current task.

## Prompt Library

Index: `docs/prompts/README.md`. Facts: `docs/prompts/shared-context.md`. Do not duplicate:
- Business rules → `docs/README.md` (Hard Rules)
- API contracts → `docs/api/backend-api.md`
- Data schemas → `docs/data/data-model.md`
- Strategy parameters → `docs/strategy/overview.md`

Paste one task prompt + one agent file. Not the whole library.

## Session Lifecycle

```
1. START  → This file is already loaded. Do not Read it again.
2. orient → One row from the Working Memory table
3. plan   → search_graph / trace_path (project=home-mahdi-w-futures)
4. do     → StrReplace; reuse existing modules
5. verify → cd apps/api && pytest -q
6. update → docs/prompts/session-end.md
```

New chat: task done, domain switch, or the thread is being used as a notebook (`conversation-protocol.md`).

## Token Optimization Rules

1. **Prefer graph search over file read.** Use `search_graph` before `Read`. Reading a full file costs tokens; a graph hit costs far less.
2. **Prefer symbol over file.** Use `get_code_snippet(qualified_name=...)` instead of reading an entire file to find one function.
3. **Prefer incremental over rewrite.** Use `Edit` tool with `oldString/newString` instead of `Write` for the entire file.
4. **Batch parallel reads.** When you need multiple files, read them in one parallel call, not sequentially.
5. **Limit context windows.** When reading large files, use `offset`/`limit` parameters. Read only the section you need.
6. **Do not re-read AGENTS.md** in the same session. Load it once, cache the key points.
