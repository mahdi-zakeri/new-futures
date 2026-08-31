# Prompt: New FastAPI Endpoint

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Create a new FastAPI endpoint in the Ourbit Intelligence backend.

## Instructions

1. **Determine the router** — Place the endpoint in the correct file:
   - Market data / rankings → `apps/api/app/api/v1.py`
   - Signals / strategies / backtests / paper → `apps/api/app/api/trading.py`
   - AI analysis → `apps/api/app/api/ai.py`
   - News → `apps/api/app/api/news.py`
   - Online data → `apps/api/app/api/online.py`
   - Health / metrics → `apps/api/app/main.py`
   - New domain: create `apps/api/app/api/{name}.py` and register in `main.py` with `app.include_router()`

2. **Define request/response models** — Use Pydantic `BaseModel` for request bodies. Return plain dicts or Pydantic models.

3. **Auth** — Add `_: str = Depends(require_user)` to protect the endpoint. Use `Depends(get_client)` if calling `OurbitClient`.

4. **Online scope** — If the endpoint calls Ourbit exchange APIs, wrap in `online_scope()` context manager:
   ```python
   from app.online.scope import online_scope
   from app.online.exceptions import OnlineDeniedError
   try:
       with online_scope("name", data_type="ticker", refresh="on_demand"):
           data = await client.some_method()
   except OnlineDeniedError as exc:
       raise HTTPException(status_code=503, detail=f"online denied ({exc.code})") from exc
   ```

5. **Error handling** — Catch `OurbitHttpError` (→ 502), `OurbitDeniedError` (→ 409). Log with `logging.getLogger("ourbit.routes")`.

6. **Metrics** — If the endpoint has performance implications, add a Prometheus metric in `observability/metrics.py`.

7. **Rate limiting** — Use `@limiter.limit("N/minute")` for expensive or mutation-adjacent endpoints.

## Constraints
- **Never** create endpoints that submit, cancel, or modify exchange orders — `write_paths_denied` blocks this.
- **Never** call LLMs from within scoring or strategy evaluation endpoints.
- Keep endpoints thin — delegate business logic to domain modules (`trading/`, `analytics/`, etc.).
- Use `STORE` (from `storage.memory`) for reading cached data; call `persist.hydrate_store()` first if freshness matters.

## Anti-Patterns
- Bypassing `require_user` dependency
- Importing `STORE` and mutating it directly in a route handler
- Hardcoding configuration values instead of using `Settings`
- Catching `Exception` broadly without logging

## Example Template
```python
@router.get("/my-endpoint")
async def my_endpoint(
    param: str = "default",
    client: OurbitClient = Depends(get_client),
    _: str = Depends(require_user),
):
    try:
        with online_scope("my_endpoint", data_type="ticker", refresh="on_demand"):
            data = await client.some_method(param)
    except OnlineDeniedError as exc:
        raise HTTPException(status_code=503, detail=f"denied ({exc.code})") from exc
    except OurbitHttpError as exc:
        raise HTTPException(status_code=502, detail="upstream error") from exc
    return {"data": data}
```
