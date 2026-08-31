# Testing

```bash
cd apps/api && pytest -q
```

Mocks: FastAPI TestClient, no live Ourbit in CI. Signing HMAC unit tests. Write-path deny. Engine BTW vs quiet. Tags/alerts. `/api/v1` + `/metrics`.

Do not point tests at a funded account.
