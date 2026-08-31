# Service Contracts

> API endpoint definitions, request/response schemas, auth requirements.

## Authentication

All endpoints under `/api/v1/` and `/v1/` require session cookie `ourbit_session` (JWT, HS256).
Login: `POST /v1/auth/login` → sets cookie. Rate limited 10/minute.
Public: `GET /health`, `GET /health/live`, `GET /health/ready`, `GET /metrics`

## Core Endpoints

### Intel Summary
```
GET /v1/intel/summary
Auth: required
Response: { updatedAt, revision, universe, scored, unusualCount, breakoutCount, top[], alerts[] }
```

### Intel Rankings
```
GET /v1/intel/rankings?limit=100&q=&regime=
Auth: required
Response: { items[], updatedAt }
```

### Intel Alerts
```
GET /v1/intel/alerts
Auth: required
Response: { items[] }  // max 100
```

### Symbol Detail
```
GET /v1/intel/symbols/{symbol}
Auth: required
Response: { symbol, ticker, scores, tags, features, depth, deals, klines }
```

## Market Endpoints (api/v1)

```
GET  /api/v1/markets                    → { items[], updatedAt, universe }
GET  /api/v1/markets/rankings           → { by, items[], updatedAt }
GET  /api/v1/markets/{symbol}           → { symbol, ticker, normalizedTicker, scores }
GET  /api/v1/markets/{symbol}/candles   → { interval, data, source?, online? }
GET  /api/v1/markets/{symbol}/trades    → { items[] }
GET  /api/v1/markets/{symbol}/orderbook → { data, source?, online? }
GET  /api/v1/markets/{symbol}/funding   → { current, history[] }
GET  /api/v1/markets/{symbol}/scores    → { symbol, scores, reasons, tags, features }
```

## Trading Endpoints (api/v1/trading)

```
GET  /api/v1/trading/overview                   → strategy/signal overview
GET  /api/v1/trading/sessions                   → active sessions state
GET  /api/v1/trading/sessions/dashboard         → session analytics
GET  /api/v1/trading/scanner                    → { items[], by }
GET  /api/v1/trading/activity                   → { items[], timeframe, board }
GET  /api/v1/trading/activity/{symbol}          → { item, aiContext, breakdown }
GET  /api/v1/trading/activity/history/{symbol}  → { scores[] }
GET  /api/v1/trading/activity/matrix            → { items[] }
GET  /api/v1/trading/activity/events            → { items[] }
GET  /api/v1/trading/flow                       → { items[], timeframe, board }
GET  /api/v1/trading/flow/{symbol}              → { item, decision, breakdown }
GET  /api/v1/trading/flow/timeline/{symbol}     → { items[] }
GET  /api/v1/trading/flow/matrix                → { items[] }
GET  /api/v1/trading/flow/events                → { items[] }
GET  /api/v1/trading/vol-expansion              → { items[], freshness }
GET  /api/v1/trading/vol-expansion/{symbol}     → { item }
GET  /api/v1/trading/vol-expansion/rankings     → { items[] }
GET  /api/v1/trading/vol-expansion/heatmap      → { items[], columns[] }
GET  /api/v1/trading/vol-expansion/signals      → { items[] }
GET  /api/v1/trading/vol-expansion/performance  → performance data
GET  /api/v1/trading/strategies                 → { items[], provider }
POST /api/v1/trading/strategies                 → { ok, id, version }
GET  /api/v1/trading/strategies/{sid}           → strategy detail + health
GET  /api/v1/trading/signals                    → { items[], dataAgeSeconds }
GET  /api/v1/trading/signals/{sid}              → signal detail + monitor
GET  /api/v1/trading/signals/{sid}/validation   → { items[] }
GET  /api/v1/trading/signals/{sid}/events       → { items[] }
GET  /api/v1/trading/signals/{sid}/outcome      → outcome
POST /api/v1/trading/signals/evaluate/{symbol}  → { items[] }
GET  /api/v1/trading/positions                  → { items[], closed[] }
GET  /api/v1/trading/positions/{pid}            → position detail
GET  /api/v1/trading/positions/{pid}/events     → { items[] }
GET  /api/v1/trading/positions/{pid}/performance → performance metrics
GET  /api/v1/trading/paper                      → paper trading book
GET  /api/v1/trading/performance                → trader performance snapshot
GET  /api/v1/trading/performance/overview       → overview only
GET  /api/v1/trading/performance/equity         → equity curve
GET  /api/v1/trading/performance/risk-reward    → R:R metrics
GET  /api/v1/trading/performance/behavior       → behavioral metrics
GET  /api/v1/trading/performance/alerts         → risk alerts
GET  /api/v1/trading/performance/insights       → insights + scorecard
GET  /api/v1/trading/performance/symbols        → per-symbol breakdown
GET  /api/v1/trading/performance/trades         → trade log (paginated)
GET  /api/v1/trading/notifications              → { items[] }
GET  /api/v1/trading/compare                    → backtest comparison
GET  /api/v1/trading/lifecycle/policy           → lifecycle policy config
GET  /api/v1/trading/lifecycle/metrics          → signal lifecycle stats
POST /api/v1/trading/backtests                  → run backtest
GET  /api/v1/trading/backtests                  → list backtests
GET  /api/v1/trading/backtests/{bid}            → backtest detail
POST /api/v1/trading/backtests/walk-forward     → walk-forward analysis
POST /api/v1/trading/backtests/sensitivity      → parameter sensitivity
POST /api/v1/trading/backtests/ablation         → feature ablation
POST /api/v1/trading/backtests/sweep            → parameter sweep
GET  /api/v1/trading/research/events            → event study
POST /api/v1/trading/research/query             → custom event study
GET  /api/v1/trading/research/analogues/{symbol} → pattern analogues
```

## AI Endpoints (api/v1/ai)

```
GET  /api/v1/ai/status               → AI runtime status
GET  /api/v1/ai/usage                → usage stats
GET  /api/v1/ai/cost                 → cost breakdown
GET  /api/v1/ai/news                 → AI-classified news
GET  /api/v1/ai/events               → news events
GET  /api/v1/ai/coins/{symbol}/analysis → coin analysis
GET  /api/v1/ai/coins/{symbol}/news  → coin-specific news
GET  /api/v1/ai/signals              → AI-stamped signals
GET  /api/v1/ai/signals/{sid}        → signal AI context + traces
GET  /api/v1/ai/markers              → chart markers (NEWS/CONFIRM/WARN)
POST /api/v1/ai/analyze/coin         → trigger coin analysis
POST /api/v1/ai/analyze/chart        → trigger chart analysis
POST /api/v1/ai/research             → ask AI question
POST /api/v1/ai/explain/signal/{sid} → explain a signal
POST /api/v1/ai/feedback             → submit feedback
```

## Account Endpoints

```
GET  /api/v1/account                 → { assets }
GET  /api/v1/positions               → { open[], history }
GET  /api/v1/orders                  → { open[], history[], deals[] }
GET  /v1/account/overview            → { assets, positions }
GET  /v1/market/contracts/{symbol}   → contract metadata
```

## System Endpoints

```
GET  /api/v1/system                  → full system status + databases + AI
GET  /api/v1/system/stats            → alias of /system
GET  /api/v1/watchlists              → { items }
POST /api/v1/watchlists/add          → { items }
POST /api/v1/watchlists/remove       → { items }
GET  /api/v1/alerts                  → { items }
POST /api/v1/alerts/ack              → { ok }
GET  /api/v1/settings/scoring        → { weights, defaults }
POST /api/v1/settings/scoring        → { weights }
GET  /api/v1/online-data             → online policy status
PATCH /api/v1/online-data            → update online policy overlay
```

## WebSocket Endpoints

```
WS /v1/intel/ws      → { type: "summary", data: {...} }
WS /ws/markets       → { type: "markets", data: [...] }
WS /ws/alerts        → { type: "alerts", data: [...] }
WS /ws/orderbook/{s} → { type: "orderbook", symbol, data }
```

All WebSocket endpoints check cookie auth when `dashboard_auth_required=true`.

## Error Response Format

```json
{ "detail": "error message" }
```
Status codes: 400 (bad request), 401 (auth), 404 (not found), 409 (conflict), 429 (rate limit), 502 (upstream), 503 (service unavailable).

## Rate Limits

- Global: 120 requests/minute per IP
- Login: 10 requests/minute
- Online data: controlled by `online_data_min_interval_seconds`, hourly/daily request caps

## Last Updated

2026-08-26 | @mahdi
