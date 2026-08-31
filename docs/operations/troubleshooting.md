# Troubleshooting

| Symptom | Check |
| --- | --- |
| Empty rankings | Worker/API ingest; `/health/ready` universe=0 means ticker poll failing |
| 401 | Login `/login`; or set `DASHBOARD_AUTH_REQUIRED=false` |
| 409 on positions | No `OURBIT_API_KEY` |
| 429 Ourbit | Worker logs pause 15s |
| `1h` kline 400 | Use mapped Min60; UI buttons already map |
| contract.ourbit.com | Dead DNS; use `futures.ourbit.com` |
