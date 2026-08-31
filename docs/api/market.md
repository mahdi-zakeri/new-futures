# Market APIs

Auth: `require_user` except health/login.

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/v1/markets` | list |
| GET | `/api/v1/markets/rankings` | sort/filter |
| GET | `/api/v1/markets/{symbol}` | intel |
| GET | `/api/v1/markets/{symbol}/candles` | klines |
| GET | `/api/v1/markets/{symbol}/trades` | deals cache |
| GET | `/api/v1/markets/{symbol}/orderbook` | live depth |
| GET | `/api/v1/markets/{symbol}/funding` | funding |
| GET | `/api/v1/markets/{symbol}/scores` | reasons |
| GET | `/api/v1/trading/scanner` | scanner + signal strength |
| GET | `/api/v1/trading/activity` | boards |
| GET | `/api/v1/trading/activity/matrix` | MTF matrix |
| GET | `/api/v1/trading/activity/events` | events |
| GET | `/api/v1/trading/activity/history/{symbol}` | ring |
| GET | `/api/v1/trading/activity/{symbol}` | breakdown |
| GET | `/api/v1/trading/features/{symbol}` | snapshot |
| GET | `/api/v1/watchlists` | lists |
| POST | `/api/v1/watchlists/add` | add |
| POST | `/api/v1/watchlists/remove` | remove |
| GET | `/api/v1/alerts` | alerts |
| POST | `/api/v1/alerts/ack` | ack |

Rate limit: `API_RATE_LIMIT_PER_MINUTE` (default 120) on API app.

Examples: authenticated cookie `ourbit_session`. Response shapes follow handlers in `app/api/v1.py` and `trading.py`.
