# Playbook: Adding a New Feature End-to-End

> Step-by-step for adding a new feature from backend to frontend.

## Prerequisites

- Feature is clearly defined (what data, what behavior)
- No conflicting changes in progress (check `docs/working-memory/current-focus.md`)
- Feature does not violate security boundaries (`docs/architecture/security-boundary.md`)

## Steps

### 1. Domain Model (if new data type)
**File**: `apps/api/app/domain/models.py`

Add a Pydantic model for the new data type. Follow existing patterns:
```python
class NewFeature(BaseModel):
    symbol: str
    value: float
    ts: float
```

### 2. Storage (if stateful)
**File**: `apps/api/app/storage/memory.py`

Add attribute to `MemoryStore.__init__()`:
```python
self.new_feature: dict[str, Any] = {}
```

If Redis persistence needed, add cache/hydrate methods in `apps/api/app/storage/persist.py`.

### 3. Business Logic
**File**: `apps/api/app/trading/<module>/` (new or existing)

Create engine with pure functions:
- `apps/api/app/trading/<module>/engine.py` — scoring, computation
- `apps/api/app/trading/<module>/rank.py` — ranking, sorting
- `apps/api/app/trading/<module>/events.py` — event emission

**Rule**: No LLM calls in business logic. No HTTP calls in scoring functions.

### 4. API Endpoint
**File**: `apps/api/app/api/trading.py` (or appropriate router)

Add endpoint following existing patterns:
```python
@router.get("/new-feature")
async def new_feature(
    request: Request,
    symbol: str | None = None,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    items = compute_new_feature(STORE, symbol)
    return {"items": items}
```

Update `docs/architecture/service-contracts.md` with the new endpoint.

### 5. Ingest Integration (if periodic refresh needed)
**File**: `apps/api/app/workers/ingest.py`

Add enrichment call in the appropriate interval:
- Every tick: in `cycle()` after scoring
- Every 60s: in `enrich_klines()`
- Every 10s: in `enrich_micro()`

### 6. Online Data Policy (if external data needed)
**File**: `apps/api/app/online/registry.py`

Register the feature's data needs:
```python
"new_feature": {
    "data_types": ["new_type"],
    "default_online": True,
}
```

### 7. Frontend Page
**File**: `apps/web/app/new-feature/page.tsx`

Create page following existing patterns:
```tsx
"use client";
import { useEffect, useState } from "react";

export default function NewFeaturePage() {
  const [data, setData] = useState(null);
  useEffect(() => {
    fetch("/api/v1/trading/new-feature")
      .then(r => r.json())
      .then(setData);
  }, []);
  return <div>{/* render data */}</div>;
}
```

Add nav link in `apps/web/app/layout.tsx`.

### 8. Tests
**File**: `apps/api/tests/test_new_feature.py`

```python
import pytest
from httpx import AsyncClient
from app.main import app

@pytest.mark.asyncio
async def test_new_feature():
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.get("/api/v1/trading/new-feature")
        assert resp.status_code == 200
```

### 9. Metrics (if observable)
**File**: `apps/api/app/observability/metrics.py`

Add Prometheus metrics:
```python
from prometheus_client import Counter, Histogram

new_feature_total = Counter("new_feature_total", "Total new feature events")
new_feature_latency = Histogram("new_feature_latency_seconds", "New feature computation time")
```

### 10. Documentation
- Update `docs/architecture/service-contracts.md` with new endpoint
- Update `docs/architecture/data-contracts.md` if new storage
- Add entry to `docs/working-memory/recent-changes.md`
- Update `docs/architecture/system-map.md` if new component

## Verification

```bash
# Run tests
cd apps/api && pytest tests/ -v

# Run linting
cd apps/api && python -m ruff check app/

# Run type checking
cd apps/api && python -m mypy app/

# Test frontend
cd apps/web && npm run build
```

## Last Updated

2026-08-26 | @mahdi
