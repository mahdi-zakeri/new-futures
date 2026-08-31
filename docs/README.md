# Ourbit Intelligence — documentation

This tree is the **single source of truth** for trading and market-analysis capabilities.

**Inspected:** August 2026, from `apps/api` and `apps/web` source. Status values are never inferred from comments or old plans.

| Status | Meaning |
|--------|---------|
| IMPLEMENTED | Present in code and used on a live/replay/backtest path |
| PARTIALLY_IMPLEMENTED | Present but incomplete, stubbed, or unused at runtime |
| EXPERIMENTAL | In code, not a product guarantee |
| PLANNED | Written in a plan/doc, not in code |
| MISSING | Specified as a product need, not in code |
| DEPRECATED | Exists but must not be treated as current |
| UNKNOWN | Not verified |

## Start here

### For AI agents (read first)

1. [`AGENTS.md`](../AGENTS.md) — Always-on index and invariants (do not Read again in-session).
2. [`architecture/ai-operating-system.md`](architecture/ai-operating-system.md) — AI-OS spec (humans / OS work only).
3. [`knowledge/retrieval-protocol.md`](knowledge/retrieval-protocol.md) — Graph-first discovery.
4. [`prompts/README.md`](prompts/README.md) — Task prompts; [`prompts/agents/`](prompts/agents/) — one role per chat.
5. [`playbooks/ai-session.md`](playbooks/ai-session.md) — Start/end a session.

### For humans

1. [Product overview](product/overview.md)
2. [Domain model](product/domain-model.md) — conceptual vocabulary: Opportunity Detection, Opportunity Type taxonomy, data lifecycle
3. [Terminology](product/terminology.md)
4. [Capability map](product/capabilities.md)
5. [Feature inventory](reference/feature-inventory.md)
6. [Capability matrix](reference/capability-matrix.md)
7. [Roadmap](product/roadmap.md)
8. [UI/UX design system](product/design/README.md)

## Knowledge System

Working-memory files for AI agents and quick reference:

| File | Purpose |
|------|---------|
| [`knowledge/README.md`](knowledge/README.md) | Knowledge management index — update frequencies, owner |
| [`knowledge/code-map.md`](knowledge/code-map.md) | Every module's responsibility in 1-2 lines |
| [`knowledge/dependency-map.md`](knowledge/dependency-map.md) | What imports what, data flow between modules |
| [`knowledge/terminology.md`](knowledge/terminology.md) | Business term → code location mapping |
| [`knowledge/error-catalog.md`](knowledge/error-catalog.md) | Every error code/message, cause, and fix |

## Product layers (do not collapse)

```
Market Data → Features → Market State → Rules → Strategy → Signal
    → Validation → Risk → Paper position
```

Parallel, non-executing: News → AI context/policy stamp. AI never places orders.

Replay and backtest call the **same** feature/strategy/risk functions as live paper, with different clocks and fill models. They are not forecasts.

## Index

| Area | Canonical docs | Older engine notes (keep; some stale) |
|------|----------------|----------------------------------------|
| Product | [overview](product/overview.md), [domain model](product/domain-model.md), [capabilities](product/capabilities.md), [terminology](product/terminology.md), [journeys](product/user-journeys.md), [roadmap](product/roadmap.md), [design system](product/design/README.md) | — |
| Market | [market-data](market/market-data.md) … [liquidations](market/liquidations.md), [volatility-expansion](market/volatility-expansion.md) | [analytics/scoring](analytics/scoring.md) |
| Strategy | [strategy/overview](strategy/overview.md) | [trading/strategy-engine](trading/strategy-engine.md) |
| Signals | [signals/signal-engine](signals/signal-engine.md) | [signals-lifecycle/](signals-lifecycle/architecture.md) |
| Trading | [risk](trading/risk-management.md), [entry](trading/entry.md), [exit](trading/exit.md) | [trading/risk-engine](trading/risk-engine.md) |
| Backtest / replay | [backtesting/overview](backtesting/overview.md) | [backtesting/architecture](backtesting/architecture.md), [replay](backtesting/replay.md) |
| Intelligence | [intelligence/overview](intelligence/overview.md), [news](intelligence/news/overview.md), [capital-flow](intelligence/capital-flow/overview.md) | [future/ai-extension](future/ai-extension.md) (partially superseded) |
| API | [api/](api/market.md) | [api/backend-api](api/backend-api.md) |
| Architecture | [architecture/overview](architecture/overview.md), [online-data](architecture/online-data.md), [AI-OS](architecture/ai-operating-system.md) | [architecture/system-architecture](architecture/system-architecture.md) — **stale Redis/PG claims** |
| AI-OS | [retrieval](knowledge/retrieval-protocol.md), [conversation](working-memory/conversation-protocol.md), [ADR 005](adr/005-ai-engineering-os.md), [prompts](prompts/README.md) | — |

## Quick Reference by Task

### I'm changing backend code

- Start: [`knowledge/code-map.md`](knowledge/code-map.md) for module responsibilities
- Impact: [`knowledge/dependency-map.md`](knowledge/dependency-map.md) for what depends on the changed module
- Terms: [`knowledge/terminology.md`](knowledge/terminology.md) for domain meaning
- Errors: [`knowledge/error-catalog.md`](knowledge/error-catalog.md) if you see errors

### I'm changing frontend code

- Pages: `apps/web/app/*/page.tsx` (36 routes)
- API contracts: [`api/backend-api.md`](api/backend-api.md)
- Backend entry: `apps/api/app/main.py`

### I'm debugging an error

- Errors: [`knowledge/error-catalog.md`](knowledge/error-catalog.md) — search by error message or code
- Architecture: [`architecture/overview.md`](architecture/overview.md) for runtime topology
- Data flow: [`architecture/data-flow.md`](architecture/data-flow.md)

### I'm adding a new feature

- Terminology: [`knowledge/terminology.md`](knowledge/terminology.md) — map your concept to existing code
- Code map: [`knowledge/code-map.md`](knowledge/code-map.md) — find where similar features live
- Dependencies: [`knowledge/dependency-map.md`](knowledge/dependency-map.md) — understand cross-module impact
- Update working memory after implementing

### I'm changing database schema

- Data model: [`data/data-model.md`](data/data-model.md)
- Redis: [`data/redis-schema.md`](data/redis-schema.md)
- ClickHouse: [`data/clickhouse-schema.md`](data/clickhouse-schema.md)
- Code map (storage): [`knowledge/code-map.md`](knowledge/code-map.md) → `storage/` section

## Stale documents (do not use as SSOT)

- [`docs/scoring.md`](scoring.md) — weights and alert names do not match `app/analytics/engine.py`
- [`docs/architecture.md`](architecture.md) — claims Postgres score persist and Redis `ticker:{symbol}`
- [`docs/trading/architecture.md`](trading/architecture.md) — says this phase has no AI; AI sidecar now exists
- [`docs/data/clickhouse-schema.md`](data/clickhouse-schema.md) — `klines` table exists; worker does not insert
- [`docs/data/redis-schema.md`](data/redis-schema.md) — omits `activity` and AI fields in `intel:trading`

## Hard rules (product)

- No LLM in `strategies.py`, `risk.validate`, or `evaluate_symbol` strategy evaluation.
- `write_paths_denied` blocks Ourbit private order endpoints from this app.
- At historical time T, only data with close-time ≤ T may affect a decision (`mtf.slice_completed`).
- Activity (حرکت) is not opportunity scoring and is not a trade signal.
- Volatility Expansion is not the opportunity scanner: expansion ≠ high vol ≠ BUY/SELL.
- Capital flow is not activity and is not smart money. Missing liquidations/spot/other venues stay NOT_SUPPORTED.
