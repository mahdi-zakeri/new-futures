# Implementation plan

Repo was **not empty**. Prior pass delivered API analysis, FastAPI ingest, feature scores, Next.js rankings, tests. This plan extends that spine. Do not rewrite adapters.

## Milestone A — contract + domain

| Task | Files | Depends | Accept |
| --- | --- | --- | --- |
| Keep `docs/ourbit-api-analysis.md` as SoT | docs/api copy | — | No invented endpoints |
| Normalized Ticker/Trade/OrderBook | `app/domain/models.py` | analysis | Tests convert live-shaped JSON |
| Public/Private alias | `app/ourbit/clients.py` | rest.py | Writes still denied |

## Milestone B — intelligence

| Task | Files | Accept |
| --- | --- | --- |
| RSI ATR MACD tags reasons weights | `analytics/engine.py` | BTW tagged HIGH_VOLATILITY; reasons non-empty |
| Alert rules + ack | `analytics/alerts.py` | VOLATILITY_SPIKE id/status |
| Configurable weights | `/api/v1/settings/scoring` | POST updates STORE |

## Milestone C — storage / realtime

| Task | Files | Accept |
| --- | --- | --- |
| Redis/CH best-effort persist | `storage/persist.py` | Failures do not crash ingest |
| Fan-out WS | `/ws/markets` `/ws/alerts` `/ws/orderbook/{symbol}` | Cookie auth same as HTTP |
| Worker process | `worker_main.py` | Compose service |

## Milestone D — API + UX

| Task | Files | Accept |
| --- | --- | --- |
| `/api/v1/markets*` | `app/api/v1.py` | Rankings by score/tag |
| Pages dashboard/markets/symbol/alerts/… | `apps/web/app/*` | Desktop dark terminal |
| Metrics + ready | `/metrics` `/health/ready` | Prometheus text |

## Milestone E — quality

Unit tests mock Ourbit. No production account. pytest must stay green.

Testing strategy: signing, deny-writes, engine ranks, tags/alerts, `/api/v1` + metrics, FastAPI TestClient.
