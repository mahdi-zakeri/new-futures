# Playbook: Adding a New API Endpoint

> Step-by-step for adding a new HTTP endpoint to the FastAPI backend.

## Prerequisites

- Feature is defined
- Data source identified (STORE, Ourbit API, PostgreSQL)
- Auth requirement decided (all endpoints default to `require_user`)

## Steps

### 1. Choose Router

| Endpoint Category | Router File | Prefix |
|-------------------|-------------|--------|
| Market data, alerts, watchlists | `apps/api/app/api/v1.py` | `/api/v1` |
| Trading signals, backtests, paper | `apps/api/app/api/trading.py` | `/api/v1/trading` |
| AI analysis, news, research | `apps/api/app/api/ai.py` | `/api/v1/ai` |
| News feed | `apps/api/app/api/news.py` | `/api/v1/news` |
| Online data policy | `apps/api/app/api/online.py` | `/api/v1/online-data` |
| Replay sessions | `apps/api/app/api/replay.py` | (check file) |
| Auth, intel, system | `apps/api/app/main.py` | `/v1` |

### 2. Define Request Schema (if POST/PATCH)
**File**: Choose appropriate router file

```python
from pydantic import BaseModel, Field

class NewFeatureIn(BaseModel):
    symbol: str = Field(min_length=3, max_length=32)
    timeframe: str = "15m"
```

### 3. Write Endpoint
**File**: Choose appropriate router file

```python
@router.get("/new-endpoint")
async def new_endpoint(
    request: Request,
    symbol: str | None = None,
    limit: int = 100,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    # Business logic here
    return {"items": []}
```

**Patterns to follow**:
- Always hydrate from Redis if the data may come from the worker process
- Use `require_user` dependency for auth
- Handle `OnlineDeniedError` with 503 status
- Handle `OurbitHttpError` with 502 status
- Handle `OurbitDeniedError` with 409 status
- Raise `HTTPException(404)` for not-found

### 4. Handle Online Data (if calling Ourbit)
**File**: Same router file

```python
from app.online.exceptions import OnlineDeniedError
from app.online.scope import online_scope
from app.ourbit.rest import OurbitHttpError

try:
    with online_scope("feature_name", data_type="candles", symbol=symbol.upper(), refresh="on_demand"):
        data = await client.kline(symbol.upper(), mapped)
except OnlineDeniedError:
    # Return cached data or 503
    raise HTTPException(503, "online data denied")
except OurbitHttpError as exc:
    raise HTTPException(502, "upstream error") from exc
```

### 5. Write Tests
**File**: `apps/api/tests/test_<module>.py`

```python
import pytest
from httpx import AsyncClient
from app.main import app

@pytest.mark.asyncio
async def test_new_endpoint():
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.get("/api/v1/trading/new-endpoint")
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
```

### 6. Update Service Contracts
**File**: `docs/architecture/service-contracts.md`

Add endpoint to the appropriate section with method, path, and response shape.

## Error Handling Template

```python
@router.get("/symbol/{symbol}")
async def symbol_detail(
    symbol: str,
    client: OurbitClient = Depends(get_client),
    _: str = Depends(require_user),
):
    try:
        with online_scope("feature_name", data_type="candles", symbol=symbol.upper(), refresh="on_demand"):
            data = await client.some_endpoint(symbol.upper())
    except OnlineDeniedError as exc:
        # Try cache fallback
        cached = STORE.some_cache.get(symbol.upper())
        if cached:
            return {"data": cached, "source": "cache", "online": False}
        raise HTTPException(503, f"online denied ({exc.code})") from exc
    except OurbitDeniedError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc
    return {"data": data}
```

## Verification

```bash
cd apps/api && pytest tests/ -v
```

## Last Updated

2026-08-26 | @mahdi
