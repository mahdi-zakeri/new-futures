from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.analytics.engine import DEFAULT_WEIGHTS
from app.config import Settings, get_settings
from app.domain.models import ticker_from_ourbit, trades_from_ourbit
from app.ourbit.rest import OurbitClient, OurbitDeniedError, OurbitHttpError
from app.online.exceptions import OnlineDeniedError
from app.online.scope import online_scope
from app.security.deps import get_client, require_user
from app.storage.memory import STORE

log = logging.getLogger("ourbit.routes")
router = APIRouter(prefix="/api/v1")


@router.get("/markets")
async def markets(
    request: Request,
    limit: int = 200,
    q: str | None = None,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    items = STORE.rankings(limit=limit, q=q)
    return {"items": items, "updatedAt": STORE.updated_at, "universe": len(STORE.tickers)}


@router.get("/markets/rankings")
async def market_rankings(
    request: Request,
    by: str = Query("overall"),
    limit: int = 100,
    q: str | None = None,
    tag: str | None = None,
    regime: str | None = None,
    min_score: float | None = None,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    alias = {"breakouts": "opportunity", "breakdowns": "opportunity"}
    sort = alias.get(by, by)
    if by == "breakouts":
        tag = tag or "BREAKOUT"
    if by == "breakdowns":
        tag = tag or "BREAKDOWN"
    items = STORE.rankings(limit=limit, q=q, regime=regime, tag=tag, sort=sort, min_score=min_score)
    return {"by": by, "items": items, "updatedAt": STORE.updated_at}


@router.get("/markets/{symbol}")
async def market_symbol(symbol: str, _: str = Depends(require_user)):
    row = STORE.symbol(symbol.upper())
    if not row:
        raise HTTPException(404, "symbol not found")
    t = STORE.tickers.get(symbol.upper())
    if t:
        row["normalizedTicker"] = ticker_from_ourbit(t).model_dump()
    return row


@router.get("/markets/{symbol}/candles")
async def market_candles(
    symbol: str,
    interval: str = "1h",
    start: int | None = None,
    end: int | None = None,
    client: OurbitClient = Depends(get_client),
    settings: Settings = Depends(get_settings),
    _: str = Depends(require_user),
):
    """start/end (epoch seconds, optional) request a specific historical window — used by the
    "View on chart" trade overlay to fetch candles around a closed trade's own entry/exit,
    since Ourbit's default (no start/end) response is always "latest N bars" and won't cover an
    older trade. When either is set, the result is NOT written to STORE.klines: that cache is
    the shared "latest live window" fallback read by the normal live-browsing chart AND by
    trading.py's pipeline/backtest/strategy code (STORE.klines.get(symbol) — see those call
    sites) — writing a historical window there would silently corrupt every other consumer's
    live data. When start/end are absent, behavior is unchanged from before this parameter
    existed (including the STORE.put_kline() write)."""
    mapped = settings.interval_map.get(interval, interval)
    if mapped not in settings.kline_allowlist:
        raise HTTPException(400, f"unsupported interval {interval}")
    ranged = start is not None and end is not None
    try:
        with online_scope("api_candles", data_type="candles", symbol=symbol.upper(), timeframe=mapped, refresh="on_demand"):
            data = await client.kline(symbol.upper(), mapped, start=start, end=end) if ranged else await client.kline(symbol.upper(), mapped)
    except OnlineDeniedError:
        if ranged:
            raise HTTPException(503, "online candles denied for this historical range")
        cached = (STORE.klines.get(symbol.upper()) or {}).get(mapped)
        if cached:
            return {"interval": mapped, "data": cached, "source": "cache", "online": False}
        raise HTTPException(503, "online candles denied and no cache")
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc
    if ranged:
        return {"interval": mapped, "data": data}
    STORE.put_kline(symbol.upper(), mapped, data if isinstance(data, dict) else {})
    return {"interval": mapped, "data": data}


@router.get("/markets/{symbol}/trades")
async def market_trades(symbol: str, _: str = Depends(require_user)):
    raw = STORE.deals.get(symbol.upper()) or []
    return {"items": [t.model_dump() for t in trades_from_ourbit(symbol.upper(), raw)]}


@router.get("/markets/{symbol}/orderbook")
async def market_orderbook(symbol: str, client: OurbitClient = Depends(get_client), _: str = Depends(require_user)):
    try:
        with online_scope("api_orderbook", data_type="orderbook", symbol=symbol.upper(), refresh="on_demand"):
            book = await client.depth(symbol.upper(), limit=20)
    except OnlineDeniedError:
        book = STORE.depths.get(symbol.upper())
        return {"data": book, "source": "cache", "online": False}
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc
    if isinstance(book, dict):
        STORE.put_depth(symbol.upper(), book)
    return {"data": book}


@router.get("/markets/{symbol}/funding")
async def market_funding(symbol: str, client: OurbitClient = Depends(get_client), _: str = Depends(require_user)):
    try:
        with online_scope("api_funding", data_type="funding", symbol=symbol.upper(), refresh="on_demand"):
            current = await client.funding_rate(symbol.upper())
            history = await client.funding_history(symbol.upper(), page_size=20)
    except OnlineDeniedError:
        intel = STORE.symbol(symbol.upper()) or {}
        return {"current": intel.get("fundingRate"), "history": [], "source": "cache", "online": False}
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc
    return {"current": current, "history": history}


@router.get("/markets/{symbol}/scores")
async def market_scores(symbol: str, _: str = Depends(require_user)):
    row = STORE.symbol(symbol.upper())
    if not row:
        raise HTTPException(404, "symbol not scored")
    return {
        "symbol": symbol.upper(),
        "scores": row.get("scores"),
        "reasons": row.get("reasons"),
        "tags": row.get("tags"),
        "features": row.get("features"),
        "answers": row.get("answers"),
    }


@router.get("/alerts")
async def list_alerts(status: str | None = None, _: str = Depends(require_user)):
    items = STORE.alerts
    if status:
        items = [a for a in items if a.get("status") == status]
    return {"items": items[:200]}


class AckIn(BaseModel):
    id: str


@router.post("/alerts/ack")
async def ack_alert(body: AckIn, _: str = Depends(require_user)):
    for a in STORE.alerts:
        if a.get("id") == body.id:
            a["acknowledged"] = True
            a["status"] = "acked"
            return {"ok": True}
    raise HTTPException(404, "alert not found")


@router.get("/watchlists")
async def watchlists(_: str = Depends(require_user)):
    return {"items": STORE.watchlists}


class WatchIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    symbol: str = Field(min_length=3, max_length=32)


@router.post("/watchlists/add")
async def watch_add(body: WatchIn, _: str = Depends(require_user)):
    lst = STORE.watchlists.setdefault(body.name, [])
    sym = body.symbol.upper()
    if sym not in lst:
        lst.append(sym)
    return {"items": STORE.watchlists}


@router.post("/watchlists/remove")
async def watch_remove(body: WatchIn, _: str = Depends(require_user)):
    lst = STORE.watchlists.get(body.name, [])
    STORE.watchlists[body.name] = [s for s in lst if s != body.symbol.upper()]
    return {"items": STORE.watchlists}


@router.get("/account")
async def account(client: OurbitClient = Depends(get_client), _: str = Depends(require_user)):
    try:
        with online_scope("api_account", data_type="account", refresh="on_demand"):
            assets = await client.assets()
    except OnlineDeniedError as exc:
        raise HTTPException(503, f"online account denied ({exc.code})") from exc
    except OurbitDeniedError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc
    return {"assets": assets}


@router.get("/positions")
async def positions(client: OurbitClient = Depends(get_client), _: str = Depends(require_user)):
    try:
        with online_scope("api_account", data_type="account", refresh="on_demand"):
            open_pos = await client.open_positions()
            hist = await client.history_positions(page_num=1, page_size=20)
    except OnlineDeniedError as exc:
        raise HTTPException(503, f"online account denied ({exc.code})") from exc
    except OurbitDeniedError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc

    # Additive only: capital-at-risk over real closed history. Its own try/except so a failure
    # here never breaks the existing open/history response above.
    risk_analysis: dict[str, object] = {"available": False}
    try:
        from app.trading.performance.ourbit_live import fetch_live_closed_trades

        with online_scope("api_account", data_type="account", refresh="on_demand"):
            risk_trades, risk_meta = await fetch_live_closed_trades(client)
        risk_analysis = {
            "available": True,
            "trades": risk_trades,
            "summary": risk_meta.get("capitalAtRisk"),
            "note": risk_meta.get("note"),
        }
    except (OnlineDeniedError, OurbitHttpError, OurbitDeniedError) as exc:
        risk_analysis = {"available": False, "reason": type(exc).__name__}

    return {
        "source": "live",
        "label": "Live Ourbit account — not paper simulation",
        "open": open_pos,
        "history": hist,
        "riskAnalysis": risk_analysis,
    }


@router.get("/orders")
async def orders(symbol: str = "BTC_USDT", client: OurbitClient = Depends(get_client), _: str = Depends(require_user)):
    try:
        with online_scope("api_account", data_type="account", symbol=symbol.upper(), refresh="on_demand"):
            open_o = await client.open_orders(symbol.upper())
            hist = await client.history_orders(symbol=symbol.upper(), page_num=1, page_size=20)
            deals = await client.order_deals(symbol=symbol.upper(), page_num=1, page_size=20)
    except OnlineDeniedError as exc:
        raise HTTPException(503, f"online account denied ({exc.code})") from exc
    except OurbitDeniedError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc
    return {
        "source": "live",
        "label": "Live Ourbit account orders — not paper simulation",
        "open": open_o,
        "history": hist,
        "deals": deals,
    }


@router.get("/settings/scoring")
async def get_weights(_: str = Depends(require_user)):
    w = STORE.scoring_weights or DEFAULT_WEIGHTS
    return {"weights": w, "defaults": DEFAULT_WEIGHTS}


class WeightsIn(BaseModel):
    weights: dict[str, float]


@router.post("/settings/scoring")
async def set_weights(body: WeightsIn, _: str = Depends(require_user)):
    STORE.scoring_weights = body.weights
    return {"weights": STORE.scoring_weights}


@router.get("/settings/live-capital-override")
async def get_live_capital_override(request: Request, _: str = Depends(require_user)):
    """User-entered "known starting capital" for the LIVE performance source only — tier 3 of
    the capital-basis chain in app/trading/performance/engine.py. Never applied to paper."""
    persist = getattr(request.app.state, "persist", None)
    value = await persist.get_live_capital_override() if persist else None
    return {"value": value}


class LiveCapitalOverrideIn(BaseModel):
    value: float | None = None


@router.post("/settings/live-capital-override")
async def set_live_capital_override(body: LiveCapitalOverrideIn, request: Request, _: str = Depends(require_user)):
    if body.value is not None and body.value <= 0:
        raise HTTPException(400, "value must be a positive number, or omitted/null to clear")
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.set_live_capital_override(body.value)
    return {"value": body.value}


@router.get("/system")
async def system_status(request: Request, _: str = Depends(require_user)):
    from app.observability.deps import ping_clickhouse, ping_postgres, ping_redis
    from app.observability.host import snapshot as host_snapshot
    from app.observability.metrics import snapshot
    from app.observability.usage import usage

    settings: Settings = request.app.state.settings
    persist = getattr(request.app.state, "persist", None)
    redis = await ping_redis(persist)
    postgres = await ping_postgres(settings)
    clickhouse = ping_clickhouse(persist, settings)
    dbs = [redis, postgres, clickhouse]
    worst = "ok"
    if any(d["status"] == "down" for d in dbs):
        worst = "degraded"
    return {
        "api": "up",
        "status": worst,
        "ourbitRest": settings.ourbit_contract_rest_url,
        "ourbitWsEnabled": settings.ourbit_contract_ws_enabled,
        "memoryStore": settings.memory_store,
        "credentialsConfigured": bool(settings.ourbit_api_key),
        "universe": len(STORE.tickers),
        "scored": len(STORE.intel),
        **snapshot(),
        "host": host_snapshot(),
        "databases": {"redis": redis, "postgres": postgres, "clickhouse": clickhouse},
        "usage": usage(),
        "ai": _ai_status(),
    }


def _ai_status() -> dict:
    try:
        from app.ai.runtime import get_runtime

        return get_runtime().snapshot()
    except Exception:
        return {"status": "UNAVAILABLE"}


@router.get("/system/stats")
async def system_stats(request: Request, user: str = Depends(require_user)):
    """Alias of /system — ops dashboard payload."""
    return await system_status(request, user)


@router.get("/system/traffic")
async def system_traffic(request: Request, _: str = Depends(require_user)):
    """Feature-level Ourbit REST traffic attribution, cumulative since this process started.

    Window choice: cumulative-since-start, not a rolling window. The feature-label key space is
    fixed and small (~10 values from the online_scope call sites — never per-symbol), so this dict
    cannot grow unbounded regardless of uptime; a rolling window (ring buffer) would need real
    bookkeeping for a "recent activity" view this task doesn't ask for, and drift over long uptime
    is mitigated by returning uptimeSeconds alongside the counts so an operator can judge the span.
    """
    from app.observability.metrics import PROCESS_STARTED_AT

    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    settings: Settings = request.app.state.settings
    rows = [
        {"feature": feature, **{k: row.get(k) for k in ("requests", "bytes", "errors", "lastStatus", "lastAt")}}
        for feature, row in sorted(STORE.traffic_rollup.items(), key=lambda kv: -(kv[1].get("bytes") or 0))
    ]
    return {
        "enabled": settings.traffic_metrics_enabled,
        "since": PROCESS_STARTED_AT,
        "uptimeSeconds": round(time.time() - PROCESS_STARTED_AT, 1),
        "rows": rows,
        "note": "Cumulative since this process started, merged across worker (ingest_*) and api (api_*) processes via Redis.",
    }
