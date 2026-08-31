# Runbook

1. `docker compose up --build`
2. Open http://localhost:3000/dashboard
3. If auth on: admin / change-me from env
4. Confirm `/health/ready` scored > 0 within ~10s
5. BTW_USDT should appear in high-vol sort
6. Scale: do not lower `TICKER_POLL_SECONDS` below 1s
7. Incident: set `OURBIT_CONTRACT_WS_ENABLED=false`, REST only
