"""News intelligence HTTP API. Rule-based; does not place orders."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.news.engine import ensure_sources, poll_sources
from app.news.signals import news_as_of, symbol_news
from app.news.sources import new_source, source_due
from app.security.deps import require_user
from app.storage.memory import STORE

router = APIRouter(prefix="/api/v1/news", tags=["news"])


def _as_of(as_of_ts: float | None) -> float | None:
    return float(as_of_ts) if as_of_ts is not None else None


class SourceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=8, max_length=800)
    language: str = "en"
    category: str = "CRYPTO_NEWS"
    publisher: str | None = None
    enabled: bool = True
    priority: int = 50
    poll_interval: float = 300
    trust_score: int = Field(default=60, ge=0, le=100)
    trust_tier: str = "unknown_source"


class SourcePatch(BaseModel):
    enabled: bool | None = None
    poll_interval: float | None = None
    trust_score: int | None = Field(default=None, ge=0, le=100)
    priority: int | None = None
    category: str | None = None
    name: str | None = None


def _filter_articles(
    rows: list[dict[str, Any]],
    *,
    q: str | None,
    symbol: str | None,
    source: str | None,
    event: str | None,
    direction: str | None,
    language: str | None,
    min_impact: float | None,
    min_confidence: float | None,
    market_wide: bool | None,
    confirmed: bool | None,
) -> list[dict[str, Any]]:
    out = rows
    if q:
        needle = q.lower()
        out = [r for r in out if needle in str(r.get("title") or "").lower() or needle in str(r.get("excerpt") or "").lower()]
    if symbol:
        out = symbol_news(out, symbol)
    if source:
        s = source.lower()
        out = [r for r in out if s in str(r.get("source_id") or "").lower() or s in str(r.get("source") or "").lower()]
    if event:
        e = event.upper()
        out = [r for r in out if str(r.get("eventType") or "").upper() == e]
    if direction:
        d = direction.upper()
        out = [r for r in out if str(r.get("direction") or "").upper() == d]
    if language:
        out = [r for r in out if str(r.get("language") or "") == language]
    if min_impact is not None:
        out = [r for r in out if float(r.get("impactScore") or 0) >= min_impact]
    if min_confidence is not None:
        out = [r for r in out if float(r.get("confidenceScore") or r.get("trust_score") or 0) >= min_confidence]
    if market_wide is True:
        out = [r for r in out if r.get("marketWide")]
    if confirmed is True:
        out = [r for r in out if int(r.get("sourceCount") or 1) >= 2]
    return out


@router.get("")
async def list_news(
    q: str | None = None,
    symbol: str | None = None,
    source: str | None = None,
    event: str | None = None,
    direction: str | None = None,
    language: str | None = None,
    min_impact: float | None = None,
    min_confidence: float | None = None,
    market_wide: bool | None = None,
    confirmed: bool | None = None,
    board: str | None = None,
    as_of_ts: float | None = Query(default=None),
    limit: int = Query(default=80, ge=1, le=200),
    _: str = Depends(require_user),
):
    rows = news_as_of(list(STORE.ai_news_articles), _as_of(as_of_ts), "publishedTs")
    rows = _filter_articles(
        rows,
        q=q,
        symbol=symbol,
        source=source,
        event=event,
        direction=direction,
        language=language,
        min_impact=min_impact,
        min_confidence=min_confidence,
        market_wide=market_wide,
        confirmed=confirmed,
    )
    b = (board or "").upper()
    if b == "BREAKING":
        rows = sorted(rows, key=lambda r: float(r.get("discovered_at") or r.get("publishedTs") or 0), reverse=True)
    elif b == "HIGH_IMPACT":
        rows = [r for r in rows if float(r.get("impactScore") or 0) >= 70]
        rows.sort(key=lambda r: float(r.get("impactScore") or 0), reverse=True)
    elif b in ("BULLISH", "BEARISH"):
        rows = [r for r in rows if str(r.get("direction") or "").upper() == b]
    elif b == "MARKET_WIDE":
        rows = [r for r in rows if r.get("marketWide")]
    elif b in ("BTC", "ETH"):
        rows = symbol_news(rows, f"{b}_USDT")
    elif b == "WATCHLIST":
        watched = {s for xs in STORE.watchlists.values() for s in xs}
        rows = [r for r in rows if any(str(a).upper() in watched for a in (r.get("assets") or []))]
    elif b == "TRENDING":
        rows.sort(key=lambda r: (int(r.get("sourceCount") or 1), float(r.get("impactScore") or 0)), reverse=True)
    return {"items": rows[:limit], "metrics": STORE.news_metrics}


@router.get("/sources")
async def list_sources(_: str = Depends(require_user)):
    from app.config import get_settings

    srcs = ensure_sources(STORE, get_settings().news_rss_list)
    items = []
    for s in srcs.values():
        items.append({**s, "due": source_due(s), "healthy": not s.get("last_error")})
    items.sort(key=lambda x: int(x.get("priority") or 50))
    return {"items": items}


@router.post("/sources")
async def add_source(body: SourceIn, _: str = Depends(require_user)):
    from app.news.fetch import url_allowed

    if not url_allowed(body.url):
        raise HTTPException(400, "url rejected")
    srcs = ensure_sources(STORE)
    row = new_source(**body.model_dump())
    srcs[row["source_id"]] = row
    STORE.news_sources = srcs
    return {"item": row}


@router.patch("/sources/{source_id}")
async def patch_source(source_id: str, body: SourcePatch, _: str = Depends(require_user)):
    srcs = ensure_sources(STORE)
    row = srcs.get(source_id)
    if not row:
        raise HTTPException(404, "source not found")
    data = body.model_dump(exclude_none=True)
    row.update(data)
    import time

    row["updated_at"] = time.time()
    return {"item": row}


@router.post("/sources/{source_id}/test")
async def test_source(source_id: str, _: str = Depends(require_user)):
    from app.news.fetch import fetch_source

    srcs = ensure_sources(STORE)
    row = srcs.get(source_id)
    if not row:
        raise HTTPException(404, "source not found")
    result = await fetch_source(row)
    return {
        "ok": result.get("ok"),
        "status": result.get("status"),
        "error": result.get("error"),
        "itemCount": len(result.get("items") or []),
        "notModified": result.get("not_modified"),
    }


@router.post("/poll")
async def poll_now(_: str = Depends(require_user)):
    from app.config import get_settings

    m = await poll_sources(STORE, rss_urls=get_settings().news_rss_list, force=True)
    return {"ok": True, "metrics": m}


@router.get("/events")
async def list_events(as_of_ts: float | None = Query(default=None), _: str = Depends(require_user)):
    rows = news_as_of(list(STORE.ai_news_events), _as_of(as_of_ts))
    return {"items": rows[:100]}


@router.get("/signals")
async def list_signals(
    symbol: str | None = None,
    as_of_ts: float | None = Query(default=None),
    _: str = Depends(require_user),
):
    rows = news_as_of(list(STORE.ai_news_signals), _as_of(as_of_ts))
    if symbol:
        rows = symbol_news(rows, symbol)
    return {"items": rows[:100]}


@router.get("/watchlist")
async def watchlist_news(_: str = Depends(require_user)):
    watched = [s for xs in STORE.watchlists.values() for s in xs]
    rows = list(STORE.ai_news_signals)
    by_sym: dict[str, Any] = {}
    for sym in watched:
        items = symbol_news(rows, sym)[:8]
        top = items[0] if items else {}
        by_sym[sym] = {
            "symbol": sym,
            "newsScore": float(top.get("impactScoreNow") or top.get("impactScore") or 0),
            "latest": items[:5],
            "highImpact": [i for i in items if float(i.get("impactScoreNow") or i.get("impactScore") or 0) >= 70],
        }
    return {"items": list(by_sym.values())}


@router.get("/timeline/{symbol}")
async def timeline(symbol: str, as_of_ts: float | None = Query(default=None), _: str = Depends(require_user)):
    rows = symbol_news(news_as_of(list(STORE.ai_news_signals), _as_of(as_of_ts)), symbol.upper())
    rows.sort(key=lambda r: float(r.get("publishedAt") or 0))
    return {"symbol": symbol.upper(), "items": rows[:80]}


@router.get("/reactions/{event_id}")
async def reaction(event_id: str, _: str = Depends(require_user)):
    row = next((r for r in STORE.news_reactions if r.get("eventId") == event_id), None)
    if not row:
        raise HTTPException(404, "reaction not found")
    return {"item": row}


@router.get("/markers")
async def markers(symbol: str | None = None, as_of_ts: float | None = Query(default=None), _: str = Depends(require_user)):
    rows = news_as_of(list(STORE.ai_news_signals), _as_of(as_of_ts))
    if symbol:
        rows = symbol_news(rows, symbol)
    out = []
    for n in rows:
        ts = float(n.get("publishedAt") or n.get("asOfTs") or 0)
        if ts < 1e11:
            ts *= 1000
        direction = str(n.get("direction") or "")
        color = "#3ee0c5" if direction == "BULLISH" else "#ff6b7a" if direction == "BEARISH" else "#6aa8ff"
        out.append(
            {
                "ts": ts,
                "label": n.get("eventType") or "NEWS",
                "kind": "NEWS",
                "color": color,
                "shape": "dot",
                "symbol": n.get("symbol"),
                "title": n.get("title") or n.get("summary"),
                "source": n.get("sourceCount"),
                "impact": n.get("impactScoreNow") or n.get("impactScore"),
                "confidence": n.get("confidenceScore"),
                "event": n.get("eventType"),
                "direction": n.get("direction"),
                "newsId": n.get("id"),
            }
        )
    return {"items": out[:200]}


@router.get("/{news_id}")
async def get_news(news_id: str, _: str = Depends(require_user)):
    row = next((a for a in STORE.ai_news_articles if a.get("id") == news_id), None)
    if not row:
        row = next((s for s in STORE.ai_news_signals if s.get("id") == news_id), None)
    if not row:
        raise HTTPException(404, "news not found")
    return {"item": row}
