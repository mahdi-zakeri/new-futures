# Testing

```bash
cd apps/api && pytest -q
cd apps/web && npm run lint   # tsc --noEmit
```

CI (`.github/workflows/deploy.yml`) runs Ruff (`F,E9,E722` on `apps/api`) + pytest, then web `npm run lint`. Deploy to the VPS runs only after that job succeeds on `main`.

Mocks: FastAPI TestClient, no live Ourbit in CI. Signing HMAC unit tests. Write-path deny. Engine BTW vs quiet. Tags/alerts. `/api/v1` + `/metrics`.

Do not point tests at a funded account.
