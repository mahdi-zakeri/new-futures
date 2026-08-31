# Product overview

**Ourbit Intel** is a futures market-intelligence and **paper** trading workstation for Ourbit perpetual contracts. It ranks a universe, computes per-timeframe features, evaluates deterministic strategies, manages a signal lifecycle, and optionally attaches LLM/news context.

It is **not** an execution venue. Private Ourbit order paths are denied in config. It is **not** a price-prediction product.

## Users

| User | Job |
|------|-----|
| Discretionary trader | Scanner, activity (تحرک), chart, alerts, watchlist |
| Rule designer | Strategy catalog, custom AND-conditions, backtest, replay |
| Operator | `/system`, Prometheus `/metrics`, AI cost, ingest health |

## Runtime (verified)

```
Ourbit REST  →  ingest worker  →  MemoryStore (+ Redis intel:* cache)
                                      ↓
                         API process hydrates Redis on request
                                      ↓
                         Next.js dashboard (rewrites /api/v1 → API)
```

| Process | Role |
|---------|------|
| `worker` | Tickers, scoring, klines, depth, deals, activity refresh, signal overlay, paper mark |
| `api` | HTTP/WS; hydrates `intel:universe` / `intel:trading`; does not ingest when `RUN_INGEST_IN_API=false` |
| `web` | Production Next.js; **must be rebuilt** to pick up new pages (API/worker bind-mount Python) |
| Redis | Hot snapshot TTL 300s |
| Postgres | Schema exists; **almost no runtime writes** |
| ClickHouse | `ticker_snapshots` inserts; `klines` table unused |

## What the product already does

- Universe scoring (opportunity) and scanner boards
- Per-TF technical features and MTF alignment
- Cash sessions (Asia / London / New York + overlaps)
- Four catalog strategies + custom AND builder
- Signal lifecycle + paper fills (fee/slippage)
- Historical replay (closed bars, no look-ahead)
- Backtest + walk-forward + ablation + sensitivity + param sweep
- Market activity engine (تحرک) per TF
- AI sidecar: news, coin/chart analysis, explain, research, cost caps

## What it does not do

- Live exchange orders
- Liquidation feed (activity component `NOT_SUPPORTED`)
- Tick-level replay (config field exists; unused)
- Monte Carlo / Bayesian optimization
- Dataset versioning as a first-class store
- Durable strategy/signal persistence in Postgres
- Spot markets as a first-class product (Ourbit spot URL exists in config; ingest is futures)

## Shared engines (must stay shared)

| Engine | Live paper | Replay | Backtest |
|--------|------------|--------|----------|
| `compute_features` | yes | yes | yes |
| `evaluate_all` | yes | yes | yes |
| `risk.geometry` / `validate` | yes | yes | yes (spread/depth often skipped) |
| `apply_signal` / `apply_position` | yes | yes | **no** (bar-close fills) |
| Activity `score_timeframe` | yes (closed slice) | via snapshot | not a backtest fill input unless strategy keys set |

See [capabilities](capabilities.md) and [capability matrix](../reference/capability-matrix.md).
