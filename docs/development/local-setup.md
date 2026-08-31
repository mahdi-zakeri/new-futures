# Local setup

```bash
cp .env.example .env
cd apps/api && pip install -e ".[dev]"
DASHBOARD_AUTH_REQUIRED=false MEMORY_STORE=true uvicorn app.main:app --port 8000 --reload
cd apps/web && npm install && npm run dev
```

API http://127.0.0.1:8000  UI http://localhost:3000

راهنمای کاربری فارسی: [`docs/fa/user-guide.md`](../fa/user-guide.md)
