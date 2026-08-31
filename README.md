# Ourbit Trading Intelligence Dashboard

Production-oriented monitor for Ourbit **USDT-M perpetual** markets. It does not dump raw tickers. It ranks symbols by unusual volatility, momentum, volume, liquidity, order-flow, trend, and funding.

Public market mode needs **no Ourbit keys**. Private account panels are optional and **read-only**. The adapter **refuses** every trading/cancel/leverage-change path even if a trade-enabled key is configured.

## What it answers

For names like `BTW_USDT` (wide 24h range, violent 7d/30d move):

- is volatility unusual vs the whole Ourbit universe?
- is it persisting on 4h/1d bars?
- is volume confirming, is funding extreme, is the book tradeable, breakout vs chop?

See `docs/scoring.md`. API source of truth: `docs/ourbit-api-analysis.md`.

## Official API facts this repo follows

- Contract REST live host: `https://futures.ourbit.com` (Postman `contract.ourbit.com` did not resolve on 2026-08-20).
- Prompt URL `https://ourbitdevelop.github.io/apidocs/contract_en/` is **404**. Futures paths come from official Postman `OURBIT V1 contract` + live probes.
- Contract kline intervals: `Min1 … Day1` (`1h` is invalid; use `Min60`).
- Spot V3: `https://api.ourbit.com`. Spot `1h`/`1W` klines rejected live.
- Browser never talks to Ourbit. Secrets only in API env: `OURBIT_API_KEY`, `OURBIT_API_SECRET`.

## Quick start (dev)

```bash
cp .env.example .env
# optional: DASHBOARD_AUTH_REQUIRED=false for local
cd apps/api
pip install -e ".[dev]"
APP_ENV=development DASHBOARD_AUTH_REQUIRED=false MEMORY_STORE=true \
  uvicorn app.main:app --reload --port 8000
```

Second terminal:

```bash
cd apps/web
npm install
npm run dev
```

Open http://localhost:3000/dashboard — Next rewrites `/api/v1` and `/v1` to FastAPI.

Default login when auth is on: `admin` / `change-me` (override via env).

## Tests

```bash
cd apps/api
pytest -q
```

## Docker

```bash
docker compose up --build
```

Optional Prometheus: `docker compose --profile obs up`.

## Docs

`docs/architecture/`, `docs/api/`, `docs/data/`, `docs/analytics/`, `docs/operations/`, `docs/development/`.

## Layout

```
docs/                 analysis + architecture
apps/api/             FastAPI, adapter, engine, worker
apps/web/             Next.js terminal
infra/                Postgres, ClickHouse, Prometheus
```
