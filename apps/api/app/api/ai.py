"""AI intelligence HTTP API. No order or position routes."""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.ai.news.pipeline import news_as_of
from app.ai.provider import OpenRouterProvider
from app.ai.prompts import system_prompt
from app.ai.runtime import get_runtime
from app.ai.tasks import TASKS
from app.ai.test_lab import (
    DEFAULT_PAYLOADS,
    RAW_MODE_SYSTEM_PROMPT,
    RawTextOut,
    classify_error,
    health_check,
    record_test_usage,
)
from app.config import get_settings
from app.ourbit.rest import mask_key
from app.rate_limit import limiter
from app.security.deps import require_user
from app.storage.memory import STORE

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])


class CoinIn(BaseModel):
    symbol: str = Field(min_length=3, max_length=32)


class ChartIn(BaseModel):
    symbol: str = Field(min_length=3, max_length=32)
    timeframe: str = "15m"


class ResearchIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    symbol: str | None = None


class FeedbackIn(BaseModel):
    targetId: str
    kind: str = Field(pattern="^(CORRECT|INCORRECT|USEFUL)$")
    note: str | None = Field(default=None, max_length=500)


def _as_of(as_of_ts: float | None) -> float | None:
    return float(as_of_ts) if as_of_ts is not None else None


@router.get("/status")
async def status(_: str = Depends(require_user)):
    return get_runtime().snapshot()


@router.get("/usage")
async def usage(_: str = Depends(require_user)):
    rt = get_runtime()
    return {**STORE.ai_usage, "queueDepth": rt.queue.depth, "dropped": rt.queue.dropped}


@router.get("/cost")
async def cost(_: str = Depends(require_user)):
    rt = get_runtime()
    snap = rt.snapshot()
    return {
        "spendToday": snap["spendToday"],
        "budgetUsd": snap["budgetUsd"],
        "remaining": max(0.0, snap["budgetUsd"] - snap["spendToday"]),
        "byTask": STORE.ai_usage.get("byTask") or {},
        "byModel": STORE.ai_usage.get("byModel") or {},
        "requests": STORE.ai_requests[-50:],
    }


@router.get("/news")
async def news(
    symbol: str | None = None,
    as_of_ts: float | None = Query(default=None),
    _: str = Depends(require_user),
):
    rows = news_as_of(STORE.ai_news_articles, _as_of(as_of_ts), "publishedTs")
    if symbol:
        u = symbol.upper()
        rows = [r for r in rows if u in [str(a).upper() for a in (r.get("assets") or [])] or r.get("symbol") == u]
    return {"items": rows[:100]}


@router.get("/events")
async def events(
    as_of_ts: float | None = Query(default=None),
    _: str = Depends(require_user),
):
    rows = news_as_of(STORE.ai_news_signals, _as_of(as_of_ts))
    return {"items": rows[:100]}


@router.get("/coins/{symbol}/analysis")
async def coin_analysis(
    symbol: str,
    as_of_ts: float | None = Query(default=None),
    _: str = Depends(require_user),
):
    u = symbol.upper()
    rows = [a for a in STORE.ai_analyses if a.get("symbol") == u]
    if as_of_ts is not None:
        rows = [a for a in rows if float(a.get("asOfTs") or 0) <= float(as_of_ts)]
    return {"items": rows[-10:], "latest": rows[-1] if rows else None}


@router.get("/coins/{symbol}/news")
async def coin_news(
    symbol: str,
    as_of_ts: float | None = Query(default=None),
    _: str = Depends(require_user),
):
    u = symbol.upper()
    rows = news_as_of(STORE.ai_news_signals, _as_of(as_of_ts))
    rows = [r for r in rows if u in [str(a).upper() for a in (r.get("assets") or [])] or r.get("symbol") == u]
    return {"items": rows[:40]}


@router.get("/signals")
async def ai_signals(_: str = Depends(require_user)):
    items = []
    for s in STORE.signals:
        ai = s.get("aiContext")
        if not ai:
            continue
        items.append(
            {
                "id": s.get("id"),
                "symbol": s.get("symbol"),
                "direction": s.get("direction"),
                "status": s.get("status"),
                "ruleScore": s.get("confidenceScore"),
                "aiContext": ai,
            }
        )
    return {"items": items[:200]}


@router.get("/signals/{sid}")
async def ai_signal(sid: str, _: str = Depends(require_user)):
    sig = next((s for s in STORE.signals if s.get("id") == sid), None)
    if not sig:
        raise HTTPException(404, "signal not found")
    traces = [t for t in STORE.ai_traces if t.get("signalId") == sid]
    return {"signal": sig, "aiContext": sig.get("aiContext"), "traces": traces}


@router.get("/markers")
async def markers(
    symbol: str | None = None,
    as_of_ts: float | None = Query(default=None),
    _: str = Depends(require_user),
):
    """Chart markers: NEWS / CONFIRM / WARN / CONFLICT. Never BUY_NOW."""
    out: list[dict[str, Any]] = []
    news_rows = news_as_of(STORE.ai_news_signals, _as_of(as_of_ts))
    for n in news_rows:
        if symbol and symbol.upper() not in [str(a).upper() for a in (n.get("assets") or [])] and n.get("symbol") != (symbol or "").upper():
            continue
        ts = float(n.get("publishedAt") or n.get("asOfTs") or 0)
        if ts < 1e11:
            ts *= 1000
        out.append(
            {
                "ts": ts,
                "label": n.get("eventType") or "NEWS",
                "kind": "NEWS",
                "color": "#6aa8ff",
                "shape": "dot",
                "symbol": n.get("symbol"),
                "title": n.get("title") or n.get("summary"),
                "impact": n.get("impactScoreNow") or n.get("impact"),
                "confidence": n.get("confidenceScore") or n.get("confidence"),
                "event": n.get("eventType"),
                "direction": n.get("direction"),
                "newsId": n.get("id"),
            }
        )
    for s in STORE.signals:
        if symbol and s.get("symbol") != symbol.upper():
            continue
        ai = s.get("aiContext") or {}
        st = ai.get("status")
        if st not in ("CONFIRMED", "CONFLICT", "WATCH", "NEWS_ALERT"):
            continue
        ts = float(ai.get("analyzedAt") or s.get("createdAt") or 0)
        if ts and ts < 1e11:
            ts *= 1000
        color = {"CONFIRMED": "#3ee0c5", "CONFLICT": "#ff6b7a", "WATCH": "#f5c542", "NEWS_ALERT": "#6aa8ff"}.get(st, "#8b9bb0")
        out.append(
            {
                "ts": ts,
                "label": st,
                "kind": st,
                "color": color,
                "shape": "up" if s.get("direction") == "LONG" else "down",
                "symbol": s.get("symbol"),
                "price": s.get("entry"),
            }
        )
    return {"items": out[:200]}


@router.post("/analyze/coin")
async def analyze_coin(body: CoinIn, _: str = Depends(require_user)):
    rt = get_runtime()
    if not rt.enabled:
        raise HTTPException(503, "AI unavailable")
    return await rt.analyze_coin(body.symbol.upper(), force=True)


@router.post("/analyze/chart")
async def analyze_chart(body: ChartIn, _: str = Depends(require_user)):
    rt = get_runtime()
    if not rt.enabled:
        raise HTTPException(503, "AI unavailable")
    return await rt.analyze_chart(body.symbol.upper(), body.timeframe)


@router.post("/research")
async def research(body: ResearchIn, _: str = Depends(require_user)):
    rt = get_runtime()
    if not rt.enabled:
        raise HTTPException(503, "AI unavailable")
    return await rt.research(body.question, body.symbol.upper() if body.symbol else None)


@router.post("/explain/signal/{sid}")
async def explain_signal(sid: str, _: str = Depends(require_user)):
    sig = next((s for s in STORE.signals if s.get("id") == sid), None)
    if not sig:
        raise HTTPException(404, "signal not found")
    rt = get_runtime()
    if not rt.enabled:
        raise HTTPException(503, "AI unavailable")
    return await rt.explain_signal(sig)


@router.post("/feedback")
async def feedback(body: FeedbackIn, _: str = Depends(require_user)):
    row = {"targetId": body.targetId, "kind": body.kind, "note": body.note, "ts": __import__("time").time()}
    STORE.ai_feedback.append(row)
    del STORE.ai_feedback[:-200]
    return {"ok": True, "item": row}


# ---- Diagnostic "AI test lab" — deliberately separate from the production pipeline above.
# Never gated by ai_enabled/get_runtime().enabled; never touches Budget/CircuitBreaker; every
# call builds a throwaway OpenRouterProvider from exactly what the caller submits. See
# app/ai/test_lab.py's module docstring for the full rationale. ----


class AiTestRunIn(BaseModel):
    apiKey: str | None = Field(default=None, description="Falls back to the configured key if blank.")
    baseUrl: str | None = Field(default=None, description="Falls back to the configured base URL if blank.")
    proxy: str | None = Field(default=None, description="Falls back to the configured proxy if blank.")
    model: str = Field(min_length=1, max_length=200)
    mode: Literal["raw", "task"] = "raw"
    prompt: str | None = Field(default=None, max_length=8000)
    task: str | None = None
    payload: dict[str, Any] | None = None


@router.get("/test/tasks")
async def ai_test_tasks(_: str = Depends(require_user)):
    """Single source of truth for the test lab's task catalog — reads directly from
    app/ai/tasks.py's TASKS dict, never a separately hardcoded list."""
    settings = get_settings()
    items = [
        {
            "id": task_id,
            "tier": spec.tier,
            "schemaFields": spec.schema.model_json_schema().get("properties", {}),
            "defaultPayload": DEFAULT_PAYLOADS.get(task_id, {}),
        }
        for task_id, spec in TASKS.items()
    ]
    return {
        "items": items,
        "defaults": {
            "baseUrl": settings.openrouter_base_url,
            "proxy": settings.openrouter_proxy,
            "apiKeyConfigured": bool(settings.openrouter_api_key),
        },
    }


class AiTestHealthIn(BaseModel):
    apiKey: str | None = Field(default=None, description="Falls back to the configured key if blank.")
    baseUrl: str | None = Field(default=None, description="Falls back to the configured base URL if blank.")
    proxy: str | None = Field(default=None, description="Falls back to the configured proxy if blank.")


@router.post("/test/health")
@limiter.limit("20/minute")
async def ai_test_health(request: Request, body: AiTestHealthIn, _: str = Depends(require_user)):
    """Raw, LangChain-independent connectivity/auth check (app/ai/test_lab.py::health_check) —
    a bare httpx GET to OpenRouter's real GET /api/v1/key, no ChatOpenAI involved at all. This
    is a POST (not the GET the task brief suggested as an example) specifically so the api key
    never appears in a URL query string: uvicorn's default access log records the full request
    path+query verbatim, which would otherwise write the key straight into container logs —
    exactly what this whole test surface is required never to do. Same non-cached-singleton
    override pattern as /test/run: settings are read only as the fallback for a blank field."""
    settings = get_settings()
    effective_key = body.apiKey or settings.openrouter_api_key
    effective_base_url = body.baseUrl or settings.openrouter_base_url
    effective_proxy = body.proxy or settings.openrouter_proxy
    result = await health_check(api_key=effective_key, base_url=effective_base_url, proxy=effective_proxy)
    return {
        **result,
        "keyUsed": mask_key(effective_key) if effective_key else None,
        "baseUrlUsed": effective_base_url,
        "proxyUsed": effective_proxy or None,
    }


@router.post("/test/run")
@limiter.limit("10/minute")
async def ai_test_run(request: Request, body: AiTestRunIn, _: str = Depends(require_user)):
    """Real, billed OpenRouter call using exactly the api key/base url/proxy/model submitted
    here — never the cached get_settings()/get_runtime() singleton (only used as the fallback
    default for a field the caller left blank). Not gated by settings.ai_enabled."""
    settings = get_settings()
    effective_key = body.apiKey or settings.openrouter_api_key
    effective_base_url = body.baseUrl or settings.openrouter_base_url
    effective_proxy = body.proxy or settings.openrouter_proxy

    if body.mode == "task":
        if not body.task or body.task not in TASKS:
            raise HTTPException(400, f"task must be one of {sorted(TASKS.keys())}")
        spec = TASKS[body.task]
        messages = [
            {"role": "system", "content": system_prompt(spec.prompt_id, spec.prompt_version)},
            {"role": "user", "content": json.dumps(body.payload or {}, default=str)[:12_000]},
        ]
        schema = spec.schema
        timeout_s = spec.timeout_s
        max_tokens = spec.max_tokens
        task_label = body.task
    else:
        if not body.prompt:
            raise HTTPException(400, "prompt is required in raw mode")
        messages = [
            {"role": "system", "content": RAW_MODE_SYSTEM_PROMPT},
            {"role": "user", "content": body.prompt},
        ]
        schema = RawTextOut
        timeout_s = 30.0
        max_tokens = 500
        task_label = "RAW"

    provider = OpenRouterProvider(api_key=effective_key, base_url=effective_base_url, proxy=effective_proxy)
    result = await provider.chat(messages=messages, model=body.model, schema=schema, timeout=timeout_s, max_tokens=max_tokens)
    record_test_usage(task_label, body.model, result)

    return {
        **result.model_dump(),
        "errorDetail": classify_error(result.error) if not result.ok else None,
        "keyUsed": mask_key(effective_key) if effective_key else None,
        "baseUrlUsed": effective_base_url,
        "proxyUsed": effective_proxy or None,
    }
