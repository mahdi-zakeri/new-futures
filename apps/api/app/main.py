from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response as RawResponse
from pydantic import BaseModel, Field
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from app.api.v1 import router as v1_router
from app.api.ai import router as ai_router
from app.api.news import router as news_router
from app.api.online import router as online_router
from app.api.replay import router as replay_router
from app.api.trading import router as trading_router
from app.config import Settings, get_settings
from app.online.exceptions import OnlineDeniedError
from app.online.scope import online_scope
from app.ourbit.rest import OurbitClient, OurbitDeniedError, OurbitHttpError, mask_key
from app.security.auth import COOKIE, create_token, read_token
from app.security.deps import get_client, require_user
from app.storage.memory import STORE
from app.storage.persist import Persistence
from app.workers.ingest import IngestWorker

log = logging.getLogger("ourbit.api")
limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    client = OurbitClient(settings)
    app.state.settings = settings
    app.state.client = client
    worker = IngestWorker(settings, client)
    app.state.worker = worker
    persist = Persistence(settings)
    app.state.persist = persist
    from app.ai.runtime import get_runtime

    ai_rt = get_runtime()
    app.state.ai = ai_rt
    task = None
    hydrate_task = None
    ai_task = None
    if settings.app_env != "test" and settings.run_ingest_in_api:
        import asyncio

        task = asyncio.create_task(worker.run())
    if settings.app_env != "test" and settings.ai_enabled:
        import asyncio

        ai_task = asyncio.create_task(ai_rt.run_worker())
    if settings.app_env != "test" and not settings.memory_store:
        import asyncio

        async def _hydrate_loop() -> None:
            while True:
                try:
                    await persist.hydrate_store()
                except Exception:
                    log.exception("redis hydrate failed")
                await asyncio.sleep(max(1.0, settings.hydrate_interval_seconds))

        hydrate_task = asyncio.create_task(_hydrate_loop())
    log.info("api up contract_rest=%s key=%s", settings.ourbit_contract_rest_url, mask_key(settings.ourbit_api_key) or "none")
    try:
        yield
    finally:
        worker.stop()
        ai_rt.stop = True
        if task:
            task.cancel()
        if hydrate_task:
            hydrate_task.cancel()
        if ai_task:
            ai_task.cancel()
        await client.aclose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Ourbit Trading Intelligence", version="1.0.0", lifespan=lifespan)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_handler)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(v1_router)
    app.include_router(trading_router)
    app.include_router(replay_router)
    app.include_router(ai_router)
    app.include_router(news_router)
    app.include_router(online_router)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health")
    async def health():
        snap = STORE.snapshot()
        return {"ok": True, "scored": snap["scored"], "universe": snap["universe"]}

    @app.get("/health/live")
    async def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    async def ready():
        snap = STORE.snapshot()
        return {"status": "ok", "universe": snap["universe"], "scored": snap["scored"]}

    @app.get("/metrics")
    async def metrics():
        from app.observability.metrics import render_metrics

        body, ctype = render_metrics()
        return RawResponse(content=body, media_type=ctype)

    @app.post("/v1/auth/login")
    @limiter.limit("10/minute")
    async def login(request: Request, body: LoginIn, response: Response, settings: Settings = Depends(get_settings)):
        if body.username != settings.dashboard_username or body.password != settings.dashboard_password:
            raise HTTPException(status_code=401, detail="invalid credentials")
        token = create_token(settings, body.username)
        cookie_secure = settings.session_cookie_secure if settings.session_cookie_secure is not None else settings.app_env == "production"
        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            samesite="lax",
            secure=cookie_secure,
            max_age=settings.session_ttl_seconds,
            path="/",
        )
        return {"ok": True, "user": body.username}

    @app.post("/v1/auth/logout")
    async def logout(response: Response):
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @app.get("/v1/auth/me")
    async def me(user: str = Depends(require_user)):
        return {"user": user}

    @app.get("/v1/intel/summary")
    async def summary(request: Request, _: str = Depends(require_user)):
        persist = getattr(request.app.state, "persist", None)
        if persist:
            await persist.hydrate_store()
        return STORE.snapshot()

    @app.get("/v1/intel/rankings")
    async def rankings(
        limit: int = 100,
        q: str | None = None,
        regime: str | None = None,
        _: str = Depends(require_user),
    ):
        limit = max(1, min(limit, 714))
        return {"items": STORE.rankings(limit, q, regime), "updatedAt": STORE.updated_at}

    @app.get("/v1/intel/alerts")
    async def alerts(_: str = Depends(require_user)):
        return {"items": STORE.alerts[:100]}

    @app.get("/v1/intel/symbols/{symbol}")
    async def symbol_detail(symbol: str, _: str = Depends(require_user)):
        row = STORE.symbol(symbol.upper())
        if not row:
            raise HTTPException(status_code=404, detail="symbol not scored yet")
        return row

    @app.get("/v1/market/contracts/{symbol}")
    async def contract_meta(symbol: str, client: OurbitClient = Depends(get_client), _: str = Depends(require_user)):
        try:
            with online_scope("api_contracts", data_type="contracts", symbol=symbol.upper(), refresh="on_demand"):
                data = await client.contract_detail(symbol.upper())
        except OnlineDeniedError as exc:
            raise HTTPException(status_code=503, detail=f"online contracts denied ({exc.code})") from exc
        except OurbitHttpError as exc:
            raise HTTPException(status_code=502, detail="upstream error") from exc
        return {"data": data}

    @app.get("/v1/account/overview")
    async def account_overview(client: OurbitClient = Depends(get_client), _: str = Depends(require_user)):
        try:
            with online_scope("api_account", data_type="account", refresh="on_demand"):
                assets = await client.assets()
                positions = await client.open_positions()
        except OnlineDeniedError as exc:
            raise HTTPException(status_code=503, detail=f"online account denied ({exc.code})") from exc
        except OurbitDeniedError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except OurbitHttpError as exc:
            raise HTTPException(status_code=502, detail="upstream error") from exc
        return {"assets": assets, "positions": positions}

    @app.websocket("/v1/intel/ws")
    async def intel_ws(ws: WebSocket):
        await _fanout(ws, "summary")

    @app.websocket("/ws/markets")
    async def ws_markets(ws: WebSocket):
        await _fanout(ws, "markets")

    @app.websocket("/ws/alerts")
    async def ws_alerts(ws: WebSocket):
        await _fanout(ws, "alerts")

    @app.websocket("/ws/orderbook/{symbol}")
    async def ws_book(ws: WebSocket, symbol: str):
        settings: Settings = ws.app.state.settings
        await ws.accept()
        if settings.dashboard_auth_required:
            token = ws.cookies.get(COOKIE)
            if not read_token(settings, token or ""):
                await ws.close(code=4401)
                return
        import asyncio

        try:
            while True:
                book = STORE.depths.get(symbol.upper())
                await ws.send_json({"type": "orderbook", "symbol": symbol.upper(), "data": book})
                await asyncio.sleep(1.0)
        except WebSocketDisconnect:
            return

    return app


async def _fanout(ws: WebSocket, kind: str) -> None:
    settings: Settings = ws.app.state.settings
    await ws.accept()
    if settings.dashboard_auth_required:
        token = ws.cookies.get(COOKIE)
        if not read_token(settings, token or ""):
            await ws.close(code=4401)
            return
    import asyncio

    try:
        last = -1
        while True:
            if STORE._rev != last:
                last = STORE._rev
                if kind == "alerts":
                    await ws.send_json({"type": "alerts", "data": STORE.alerts[:50]})
                elif kind == "markets":
                    await ws.send_json({"type": "markets", "data": STORE.rankings(80)})
                else:
                    await ws.send_json({"type": "summary", "data": STORE.snapshot()})
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        return


async def _rate_handler(request: Request, exc: RateLimitExceeded):
    from fastapi.responses import JSONResponse

    return JSONResponse({"detail": "rate limited"}, status_code=429)


app = create_app()
