# Backend API

Auth: httpOnly cookie from `POST /v1/auth/login`. If `DASHBOARD_AUTH_REQUIRED=false`, all GETs open.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` `/health/live` `/health/ready` | liveness/readiness |
| GET | `/metrics` | Prometheus |
| GET | `/api/v1/markets` | scored universe |
| GET | `/api/v1/markets/rankings?by=` | sort: overall,volatility,momentum,volume,trend,orderFlow,funding,liquidity,anomaly,breakouts,breakdowns |
| GET | `/api/v1/markets/{symbol}` | intel + ticker + book cache |
| GET | `/api/v1/markets/{symbol}/candles?interval=1h` | mapped to Min60 etc |
| GET | `/api/v1/markets/{symbol}/trades` | normalized deals |
| GET | `/api/v1/markets/{symbol}/orderbook` | live REST depth |
| GET | `/api/v1/markets/{symbol}/funding` | current + history |
| GET | `/api/v1/markets/{symbol}/scores` | scores + reasons + tags |
| GET/POST | `/api/v1/alerts` `/api/v1/alerts/ack` | stream + ack |
| GET/POST | `/api/v1/watchlists*` | lists |
| GET | `/api/v1/account` `/positions` `/orders` | read-only private |
| GET/POST | `/api/v1/settings/scoring` | weights |
| GET | `/api/v1/system` | health snapshot |

Legacy `/v1/intel/*` still works.
