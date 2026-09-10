"""Rule-based trading HTTP API. No AI providers."""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.analytics.engine import Klines
from app.observability.metrics import LAST_EVENT_TS, backtest_duration, backtests_running
from app.online.exceptions import OnlineDeniedError
from app.online.scope import online_scope
from app.ourbit.rest import OurbitClient, OurbitDeniedError, OurbitHttpError
from app.security.deps import get_client, require_user
from app.storage.memory import STORE
from app.trading.backtest import CONTINUATION_GRID, ablation, param_sweep, run_backtest, sensitivity, walk_forward
from app.trading.features import TF_MAP, compute_features
from app.trading.performance.capital_risk import fetch_contract_sizes
from app.trading.performance.discipline import counterfactual_loss, near_miss_equity_pct, reference_stop_distance
from app.trading.performance.ourbit_live import fetch_live_closed_trades
import app.trading.mae_reconstruction_jobs as mae_jobs
from app.trading.pattern_discovery_jobs import (
    DiscoveryBusy,
    DiscoveryUnavailable,
    get_job,
    list_jobs,
    start_job,
)
from app.trading.health import health
from app.trading.intelligence import get_provider
from app.trading.lifecycle import LIVE_UI, monitor_view
from app.trading.lifecycle_analytics import position_performance, summarize_signals, validation_performance
from app.trading.lifecycle_policy import LifecyclePolicy
from app.trading.paper import on_price
from app.trading.pipeline import build_snapshot, evaluate_symbol, klines_map, overview
from app.trading.research import analogues, default_predicates, event_study, parse_conditions
from app.trading.risk import RiskConfig
from app.trading.session_analytics import build_dashboard
from app.trading.describe import describe_signal
from app.trading.sessions import SESSION_ORDER, session_state
from app.trading.signals import merge_signals
from app.trading.strategies import STRATEGIES, catalog, custom_builder

router = APIRouter(prefix="/api/v1/trading", tags=["trading"])


def _age() -> float | None:
    return (time.time() - LAST_EVENT_TS) if LAST_EVENT_TS else None


def _kl(symbol: str, tf: str) -> Klines | None:
    ourbit = TF_MAP.get(tf, tf)
    raw = (STORE.klines.get(symbol) or {}).get(ourbit)
    if not raw:
        return None
    return raw if isinstance(raw, Klines) else Klines.from_api(ourbit, raw)


@router.get("/overview")
async def trading_overview(request: Request, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    return overview(STORE)


@router.get("/sessions")
async def sessions(request: Request, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    st = session_state()
    return {
        "active": list(st.active),
        "overlap": st.overlap,
        "overlapsActive": list(st.overlaps),
        "next": st.next_session,
        "countdownSeconds": st.seconds_to_next,
        "nowUtc": st.now_utc.isoformat(),
    }


@router.get("/sessions/dashboard")
async def sessions_dashboard(
    request: Request,
    metric: str = "count",
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    return build_dashboard(STORE, metric)


@router.get("/scanner")
async def scanner(
    request: Request,
    by: str = "overall",
    limit: int = 50,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    rows = STORE.rankings(limit=limit, sort=by if by != "signal" else "overall")
    conf = {s["symbol"]: s.get("confidenceScore") for s in STORE.signals if s.get("status") in LIVE_UI}
    for r in rows:
        r["signalStrength"] = conf.get(r.get("symbol"))
        r["activeSignal"] = next((s for s in STORE.signals if s.get("symbol") == r.get("symbol") and s.get("status") in LIVE_UI and s.get("status") != "CANDIDATE"), None)
    if by == "signal":
        rows.sort(key=lambda r: r.get("signalStrength") or 0, reverse=True)
    return {"items": rows, "by": by}


@router.get("/activity")
async def activity_board(
    request: Request,
    timeframe: str = "15m",
    board: str = "activity",
    liquidity: str = "ALL",
    min_score: float | None = Query(None),
    direction: str | None = None,
    state: str | None = None,
    session: str | None = None,
    sort: str | None = None,
    dir: Literal["asc", "desc"] = "desc",
    limit: int = 80,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.activity.rank import rank_board

    items = rank_board(
        STORE,
        timeframe=timeframe,
        board=board,
        liquidity=liquidity,
        min_score=min_score,
        direction=direction,
        state=state,
        session=session,
        sort=sort,
        dir=dir,
        limit=min(200, max(1, limit)),
    )
    return {"items": items, "timeframe": timeframe, "board": board, "liquidity": liquidity, "dir": dir}


@router.get("/activity/matrix")
async def activity_matrix(
    request: Request,
    symbols: str | None = None,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.activity.engine import matrix_for

    wanted = [s.strip().upper() for s in (symbols or "").split(",") if s.strip()] or None
    return {"items": matrix_for(STORE, wanted)}


@router.get("/activity/weight-ranking")
async def activity_weight_ranking(
    request: Request,
    timeframe: str = "15m",
    limit: int = 80,
    _: str = Depends(require_user),
):
    """Tier A: top-N admitted symbols by weight = min(volatilityRatio, volumeRatio) on this
    timeframe, backed by the Redis ZSET (O(log N)) when available; falls back to an in-memory
    sort over STORE.activity if Redis is unavailable (mirrors Persistence's own fallback)."""
    from app.trading.activity.schema import ACTIVITY_TFS

    limit = min(200, max(1, limit))
    tf = timeframe if timeframe in ACTIVITY_TFS else "15m"
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    redis = getattr(persist, "redis", None) if persist else None
    key = "activity:weight:best" if timeframe == "best" else f"activity:weight:{tf}"
    if redis is not None:
        try:
            raw = await redis.zrevrange(key, 0, limit - 1, withscores=True)
            if raw:
                items = []
                for i, (sym, score) in enumerate(raw, start=1):
                    cell = (STORE.activity.get(sym) or {}).get(tf) or {}
                    items.append(
                        {
                            "rank": i,
                            "symbol": sym,
                            "timeframe": tf,
                            "weight": float(score),
                            "regimeType": cell.get("regimeType"),
                        }
                    )
                return {"items": items, "timeframe": tf, "source": "zset"}
        except Exception:
            pass
    rows = []
    for sym, per in (STORE.activity or {}).items():
        cell = per.get(tf) or {}
        w = cell.get("weight")
        if w is None:
            continue
        rows.append({"symbol": sym, "timeframe": tf, "weight": float(w), "regimeType": cell.get("regimeType")})
    rows.sort(key=lambda r: r["weight"], reverse=True)
    for i, r in enumerate(rows[:limit], start=1):
        r["rank"] = i
    return {"items": rows[:limit], "timeframe": tf, "source": "memory"}


@router.get("/activity/events")
async def activity_events(
    request: Request,
    symbol: str | None = None,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    rows = list(STORE.activity_events)
    if symbol:
        u = symbol.upper()
        rows = [r for r in rows if r.get("symbol") == u]
    return {"items": rows[:100]}


@router.get("/activity/history/{symbol}")
async def activity_history(
    symbol: str,
    timeframe: str = "15m",
    as_of_ts: float | None = Query(default=None),
    _: str = Depends(require_user),
):
    from app.trading.activity.rank import history_as_of

    hist = history_as_of(STORE, symbol.upper(), timeframe, as_of_ts)
    if as_of_ts is not None:
        row = (STORE.activity.get(symbol.upper()) or {}).get(timeframe)
        if row and float(row.get("asOfTs") or 0) > float(as_of_ts):
            hist = hist[:-1] if hist else hist
    return {"symbol": symbol.upper(), "timeframe": timeframe, "scores": hist}


@router.get("/activity/{symbol}")
async def activity_symbol(
    symbol: str,
    timeframe: str = "15m",
    _: str = Depends(require_user),
):
    from app.trading.activity.engine import get_row
    from app.trading.activity.rank import ai_context

    row = get_row(STORE, symbol.upper(), timeframe)
    if not row:
        raise HTTPException(404, "no activity for symbol/timeframe")
    return {"item": row, "aiContext": ai_context(row), "breakdown": row.get("breakdown")}


_ROLLING_SOURCE_INTERVALS = ("Min1", "Min15", "Min60", "Hour4")  # what rolling_activity's own aggregation needs


@router.get("/activity/{symbol}/rolling")
async def activity_rolling(
    symbol: str,
    request: Request,
    client: OurbitClient = Depends(get_client),
    _: str = Depends(require_user),
):
    """Tier B: on-demand, single-symbol, all 13 timeframes, last-100-closed-candle rolling
    change-rate/anomaly-ratio/streak for price and volume. Never precomputed for the universe.
    Fetches whichever native source intervals aren't already cached — same on-demand pattern
    as GET /markets/{symbol}/candles, since this API process doesn't share the worker's
    in-memory STORE.klines and can't assume klines are already resident."""
    from app.config import get_settings
    from app.trading.activity.rolling import rolling_activity

    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    sym = symbol.upper()
    have = STORE.klines.get(sym) or {}
    for interval in _ROLLING_SOURCE_INTERVALS:
        if interval in have and have[interval]:
            continue
        try:
            with online_scope("api_candles", data_type="candles", symbol=sym, timeframe=interval, refresh="on_demand"):
                data = await client.kline(sym, interval)
        except (OnlineDeniedError, OurbitHttpError):
            continue  # degrade gracefully — use whatever intervals succeeded, never fabricate
        if isinstance(data, dict) and data:
            STORE.put_kline(sym, interval, data)
    raw = STORE.klines.get(sym) or {}
    if not raw:
        raise HTTPException(404, f"no candles on the API store for {sym}")
    settings = get_settings()
    return rolling_activity(
        sym,
        raw,
        int(time.time() * 1000),
        doji_body_pct=settings.candle_shape_doji_body_pct,
        hammer_max_body_pct=settings.candle_shape_hammer_max_body_pct,
        hammer_min_shadow_to_body=settings.candle_shape_hammer_min_shadow_to_body,
        hammer_max_opposite_shadow_pct=settings.candle_shape_hammer_max_opposite_shadow_pct,
        trend_lookback_bars=settings.candle_shape_trend_lookback_bars,
        trend_min_change_pct=settings.candle_shape_trend_min_change_pct,
    )


# ---- Candle drill-down explorer (standalone page, on-demand single-symbol). Candle DATA for
# every level comes from the existing GET /markets/{symbol}/candles (app/api/v1.py) — these two
# routes are purely additive: one exposes the config-driven interval chain, the other annotates
# an already-fetched bar array with shape (reusing app/trading/candle_shape.py, the same
# classifier rolling.py uses — never a second definition). Neither fetches candles itself. ----


@router.get("/candle-drill/config")
async def candle_drill_config(_: str = Depends(require_user)):
    from app.config import get_settings

    settings = get_settings()
    return {"chain": settings.candle_drill_chain_list}


class CandleBarIn(BaseModel):
    t: float
    o: float
    h: float
    low: float = Field(alias="l")
    c: float

    model_config = {"populate_by_name": True}


class CandleShapesIn(BaseModel):
    bars: list[CandleBarIn] = Field(max_length=2000)
    trendLookbackBars: int | None = None


@router.post("/candle-shapes")
async def candle_shapes(body: CandleShapesIn, _: str = Depends(require_user)):
    """Pure annotation over caller-supplied bars — no upstream fetch, no STORE access. `bars`
    should be exactly the array already shown for one drill level (trend context is computed
    relative to THIS array only, same self-contained convention as rolling.py's own window)."""
    from app.config import get_settings
    from app.trading.candle_shape import annotate_candle

    settings = get_settings()
    lookback = body.trendLookbackBars if body.trendLookbackBars is not None else settings.candle_shape_trend_lookback_bars
    closes = [b.c for b in body.bars]
    items = [
        annotate_candle(
            b.o,
            b.h,
            b.low,
            b.c,
            closes,
            i,
            doji_body_pct=settings.candle_shape_doji_body_pct,
            hammer_max_body_pct=settings.candle_shape_hammer_max_body_pct,
            hammer_min_shadow_to_body=settings.candle_shape_hammer_min_shadow_to_body,
            hammer_max_opposite_shadow_pct=settings.candle_shape_hammer_max_opposite_shadow_pct,
            trend_lookback_bars=lookback,
            trend_min_change_pct=settings.candle_shape_trend_min_change_pct,
        )
        for i, b in enumerate(body.bars)
    ]
    return {"items": items}


@router.get("/funnel")
async def symbol_funnel(
    request: Request,
    timeframe: str = "15m",
    top_k: int = Query(default=50, ge=1, le=200),
    min_activity_score: float | None = Query(default=None, ge=0, le=100),
    min_weight: float | None = Query(default=None, ge=0),
    patterns: str = "SUSTAINED,FULL_EXPANSION,HTF_EXPANSION",
    max_stage5_pairs: int = Query(default=60, ge=1, le=300),
    eliminated_sample: int = Query(default=15, ge=0, le=100),
    client: OurbitClient = Depends(get_client),
    _: str = Depends(require_user),
):
    """On-demand symbol drill-down funnel: eligibility -> activity -> coherence -> routing ->
    live gate evaluation. Read-only; never precomputed, never scheduled. See
    app/trading/funnel/engine.py — every stage composes an existing function."""
    from app.trading.funnel import run_funnel

    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    pattern_set = tuple(p.strip().upper() for p in patterns.split(",") if p.strip())
    redis = getattr(persist, "redis", None) if persist else None
    return await run_funnel(
        STORE,
        client,
        redis,
        timeframe=timeframe,
        top_k=top_k,
        min_activity_score=min_activity_score,
        min_weight=min_weight,
        patterns=pattern_set or ("SUSTAINED", "FULL_EXPANSION", "HTF_EXPANSION"),
        max_stage5_pairs=max_stage5_pairs,
        eliminated_sample=eliminated_sample,
    )


@router.get("/flow")
async def flow_board(
    request: Request,
    timeframe: str = "15m",
    board: str = "flow",
    dir: Literal["asc", "desc"] = "desc",
    limit: int = 80,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.flow.rank import rank_board

    items = rank_board(STORE, timeframe=timeframe, board=board, dir=dir, limit=min(200, max(1, limit)))
    return {"items": items, "timeframe": timeframe, "board": board, "dir": dir, "scope": "EXCHANGE_SPECIFIC", "venue": "ourbit"}


@router.get("/flow/scanner")
async def flow_scanner(
    request: Request,
    timeframe: str = "15m",
    board: str = "flow",
    dir: Literal["asc", "desc"] = "desc",
    limit: int = 80,
    _: str = Depends(require_user),
):
    return await flow_board(request, timeframe=timeframe, board=board, dir=dir, limit=limit)


@router.get("/flow/matrix")
async def flow_matrix(request: Request, symbols: str | None = None, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.flow.engine import matrix_for

    wanted = [s.strip().upper() for s in (symbols or "").split(",") if s.strip()] or None
    return {"items": matrix_for(STORE, wanted)}


@router.get("/flow/events")
async def flow_events(request: Request, symbol: str | None = None, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    rows = list(STORE.flow_events)
    if symbol:
        u = symbol.upper()
        rows = [r for r in rows if r.get("symbol") == u]
    return {"items": rows[:100]}


@router.get("/flow/timeline/{symbol}")
async def flow_timeline(symbol: str, timeframe: str = "15m", _: str = Depends(require_user)):
    from app.trading.flow.engine import timeline_for

    return {"symbol": symbol.upper(), "timeframe": timeframe, "items": timeline_for(STORE, symbol.upper(), timeframe)}


@router.get("/flow/{symbol}")
async def flow_symbol(symbol: str, timeframe: str = "15m", _: str = Depends(require_user)):
    from app.trading.flow.engine import get_row

    row = get_row(STORE, symbol.upper(), timeframe)
    if not row:
        raise HTTPException(404, "no capital flow for symbol/timeframe")
    return {"item": row, "decision": row.get("decision"), "breakdown": row.get("breakdown")}


@router.get("/leverage")
async def leverage_catalog(
    request: Request,
    tier: str | None = None,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.vol_expansion.leverage import TIER_ORDER, TIER_UNKNOWN, leverage_universe_summary, list_leverage_catalog

    summary = leverage_universe_summary(STORE)
    return {
        "items": list_leverage_catalog(STORE, tier=tier),
        "tierOrder": [*TIER_ORDER, TIER_UNKNOWN],
        "note": "Exchange max-leverage category from contract metadata. Not a BUY/SELL signal.",
        **summary,
    }


@router.get("/market")
async def market_board(
    request: Request,
    timeframe: str = "15m",
    sort: str = "signalScore",
    dir: Literal["asc", "desc"] = "desc",
    min_score: float | None = None,
    min_vol_ratio: float | None = None,
    min_volume_ratio: float | None = None,
    min_oi_change: float | None = None,
    direction: str | None = None,
    state: str | None = None,
    q: str | None = None,
    limit: int = 200,
    _: str = Depends(require_user),
):
    """Unified Activity | Vol-Expansion | Flow board — one row per symbol, composing each
    lens's already-computed output (see app/trading/market.py). Not a fourth scoring engine."""
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.market import build_rows, filter_rows, sort_rows
    from app.trading.vol_expansion.engine import ensure_vol_expansion

    ensure_vol_expansion(STORE, timeframe=timeframe, limit=max(limit, 80))

    rows = build_rows(STORE, timeframe=timeframe)
    total = len(rows)
    rows = filter_rows(
        rows,
        q=q,
        min_score=min_score,
        min_vol_ratio=min_vol_ratio,
        min_volume_ratio=min_volume_ratio,
        min_oi_change=min_oi_change,
        direction=direction,
        state=state,
    )
    rows = sort_rows(rows, sort=sort, dir=dir)
    for i, r in enumerate(rows[:limit], 1):
        r["rank"] = i
    return {
        "items": rows[:limit],
        "timeframe": timeframe,
        "sort": sort,
        "dir": dir,
        # Full merged universe (union of all three lenses) before the display `limit` — same
        # "Showing N of M" honesty contract as /vol-expansion's `total`.
        "total": total,
        "updatedAt": STORE.updated_at,
        "note": "Composed from Activity/Vol-Expansion/Flow's own scores. Not a new signal, not a BUY/SELL.",
    }


@router.get("/vol-expansion")
async def vol_expansion_scanner(
    request: Request,
    timeframe: str = "15m",
    sort: str = "signalScore",
    dir: Literal["asc", "desc"] = "desc",
    min_score: float | None = None,
    min_vol_ratio: float | None = None,
    min_volume_ratio: float | None = None,
    min_oi_change: float | None = None,
    direction: str | None = None,
    state: str | None = None,
    q: str | None = None,
    limit: int = 120,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.vol_expansion.engine import ensure_vol_expansion, ingest_meta
    from app.trading.vol_expansion.rank import rank_board

    ensure_vol_expansion(STORE, timeframe=timeframe, limit=max(limit, 80))

    items = rank_board(
        STORE,
        timeframe=timeframe,
        sort=sort,
        dir=dir,
        min_score=min_score,
        min_vol_ratio=min_vol_ratio,
        min_volume_ratio=min_volume_ratio,
        min_oi_change=min_oi_change,
        direction=direction,
        state=state,
        q=q,
        limit=limit,
    )
    freshness = "NO_DATA"
    if items:
        freshness = items[0].get("dataFreshness") or "STALE"
    elif STORE.updated_at:
        age = time.time() - float(STORE.updated_at)
        freshness = "LIVE" if age < 15 else "DELAYED" if age < 90 else "STALE"
    ingest = ingest_meta(STORE)
    return {
        "items": items,
        "timeframe": timeframe,
        "sort": sort,
        "dir": dir,
        # How much of the live universe rank_board() actually scanned before `limit` truncated
        # it — lets the frontend say "showing top N of M" honestly instead of implying `items`
        # is the whole market. See ingest.universeSize for the same figure.
        "total": ingest.get("universeSize", 0),
        "updatedAt": STORE.updated_at,
        "freshness": freshness,
        "ingest": ingest,
        "exchange": "Ourbit",
        "note": "Volatility expansion ≠ high volatility alone. Score is not a BUY/SELL.",
    }


@router.get("/vol-expansion/rankings")
async def vol_expansion_rankings(
    request: Request,
    by: str = "signalScore",
    timeframe: str = "15m",
    dir: Literal["asc", "desc"] = "desc",
    limit: int = 20,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.vol_expansion.engine import ensure_vol_expansion
    from app.trading.vol_expansion.rank import rank_board

    ensure_vol_expansion(STORE, timeframe=timeframe, limit=max(limit, 40))
    return {
        "by": by,
        "timeframe": timeframe,
        "dir": dir,
        "items": rank_board(STORE, timeframe=timeframe, sort=by, dir=dir, limit=limit),
    }


@router.get("/vol-expansion/heatmap")
async def vol_expansion_heatmap(request: Request, limit: int = 40, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.vol_expansion.engine import ensure_vol_expansion, matrix_for

    ensure_vol_expansion(STORE, limit=limit)
    return {"items": matrix_for(STORE, limit=limit), "columns": ["5m", "15m", "1h", "4h", "12h", "24h"]}


@router.get("/vol-expansion/signals")
async def vol_expansion_signals(
    request: Request,
    limit: int = 40,
    min_score: float = 55,
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    events = list(getattr(STORE, "vol_exp_events", None) or [])
    from app.trading.vol_expansion.engine import ensure_vol_expansion
    from app.trading.vol_expansion.rank import rank_board

    ensure_vol_expansion(STORE, limit=max(limit, 40))

    live = [
        {
            "kind": "VOL_EXPANSION_LIVE",
            "symbol": r["symbol"],
            "ts": r.get("timestamp") or r.get("lastUpdate"),
            "score": r.get("signalScore"),
            "to": r.get("signalState"),
            "direction": r.get("direction"),
            "volatilityRatio": r.get("volatilityRatio"),
            "volumeRatio": r.get("volumeRatio"),
            "oiChange": r.get("oiChange"),
            "entryStatus": "NONE",
        }
        for r in rank_board(STORE, timeframe="15m", sort="signalScore", min_score=min_score, limit=limit)
        if r.get("signalState") not in (None, "NORMAL", "NORMALIZATION")
    ]
    merged = events[:limit] + live
    return {"items": merged[:limit], "updatedAt": STORE.updated_at}


@router.get("/vol-expansion/signals/history")
async def vol_expansion_signal_history(limit: int = 100, _: str = Depends(require_user)):
    return {"items": list(getattr(STORE, "vol_exp_events", None) or [])[:limit]}


@router.get("/vol-expansion/performance")
async def vol_expansion_performance(_: str = Depends(require_user)):
    from app.trading.vol_expansion.engine import performance_stub

    return performance_stub(STORE)


@router.get("/vol-expansion/{symbol}")
async def vol_expansion_symbol(request: Request, symbol: str, timeframe: str = "15m", _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.vol_expansion.engine import analysis_payload, ensure_vol_expansion

    ensure_vol_expansion(STORE, symbols=[symbol.upper()], timeframe=timeframe, min_board=0)

    item = analysis_payload(STORE, symbol.upper(), timeframe)
    if not item:
        raise HTTPException(404, "insufficient klines for volatility expansion analysis")
    return {"item": item}


@router.get("/vol-expansion/{symbol}/volatility")
async def vol_expansion_volatility(symbol: str, timeframe: str = "15m", _: str = Depends(require_user)):
    from app.trading.vol_expansion.engine import get_row, score_symbol

    row = get_row(STORE, symbol.upper(), timeframe) or score_symbol(STORE, symbol.upper(), timeframe=timeframe)
    if not row:
        raise HTTPException(404, "no volatility data")
    return {
        "symbol": symbol.upper(),
        "avgAbsoluteChange": row.get("avgAbsoluteChange"),
        "historicalBaseline7d": row.get("historicalBaseline7d"),
        "historicalBaseline30d": row.get("historicalBaseline30d"),
        "volatilityRatio": row.get("volatilityRatio"),
        "volatilityBand": row.get("volatilityBand"),
        "horizonVolatility": row.get("horizonVolatility"),
        "accelerationLadder": row.get("accelerationLadder"),
        "accelerationComposite": row.get("accelerationComposite"),
        "maxLeverage": row.get("maxLeverage"),
        "leverageTier": row.get("leverageTier"),
        "minRelevantRangePct": row.get("minRelevantRangePct"),
        "lastUpdate": row.get("lastUpdate"),
        "freshness": row.get("dataFreshness"),
    }


@router.get("/vol-expansion/{symbol}/volume")
async def vol_expansion_volume(symbol: str, timeframe: str = "15m", _: str = Depends(require_user)):
    from app.trading.vol_expansion.engine import get_row, score_symbol

    row = get_row(STORE, symbol.upper(), timeframe) or score_symbol(STORE, symbol.upper(), timeframe=timeframe)
    if not row:
        raise HTTPException(404, "no volume data")
    return {
        "symbol": symbol.upper(),
        "volume": row.get("volume"),
        "avgVolume": row.get("avgVolume"),
        "volumeRatio": row.get("volumeRatio"),
        "volumeZscore": row.get("volumeZscore"),
        "thresholds": [1.5, 2.0, 3.0],
        "lastUpdate": row.get("lastUpdate"),
    }


@router.get("/vol-expansion/{symbol}/open-interest")
async def vol_expansion_oi(symbol: str, timeframe: str = "15m", _: str = Depends(require_user)):
    from app.trading.vol_expansion.engine import get_row, score_symbol

    row = get_row(STORE, symbol.upper(), timeframe) or score_symbol(STORE, symbol.upper(), timeframe=timeframe)
    if not row:
        raise HTTPException(404, "no analysis")
    return {
        "symbol": symbol.upper(),
        "openInterest": row.get("openInterest"),
        "oiChange": row.get("oiChange"),
        "oiChanges": row.get("oiChanges"),
        "oiRegime": row.get("oiRegime"),
        "note": "OI regimes are analytical labels, not confirmed positioning facts.",
        "lastUpdate": row.get("lastUpdate"),
    }


@router.get("/vol-expansion/{symbol}/signals")
async def vol_expansion_symbol_signals(symbol: str, timeframe: str = "15m", _: str = Depends(require_user)):
    from app.trading.vol_expansion.engine import timeline_for

    ev = [e for e in (getattr(STORE, "vol_exp_events", None) or []) if e.get("symbol") == symbol.upper()]
    return {"symbol": symbol.upper(), "timeline": timeline_for(STORE, symbol.upper(), timeframe), "events": ev[:50]}


@router.get("/vol-expansion/{symbol}/momentum-flow")
async def vol_expansion_momentum_flow(
    request: Request, symbol: str, timeframe: str = "15m", _: str = Depends(require_user)
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    from app.trading.vol_expansion.engine import (
        ensure_vol_expansion,
        get_row,
        momentum_flow_series,
        score_symbol,
    )

    sym = symbol.upper()
    ensure_vol_expansion(STORE, symbols=[sym], timeframe=timeframe, min_board=0)
    row = get_row(STORE, sym, timeframe) or score_symbol(STORE, sym, timeframe=timeframe)
    if not row:
        raise HTTPException(404, "no momentum-flow data")
    items = momentum_flow_series(STORE, sym, row.get("timeframe") or timeframe)
    if not items:
        items = [
            {
                "timestamp": row.get("timestamp") or row.get("lastUpdate"),
                "momentumFlowPct": row.get("momentumFlowPct"),
                "state": row.get("signalState"),
            }
        ]
    return {
        "symbol": sym,
        "timeframe": row.get("timeframe") or timeframe,
        "items": items,
        "freshness": row.get("dataFreshness") or "NO_DATA",
        "lastUpdate": row.get("lastUpdate"),
    }


@router.get("/features/{symbol}")
async def features(symbol: str, timeframe: str = "15m", _: str = Depends(require_user)):
    kl = _kl(symbol.upper(), timeframe)
    if not kl:
        raise HTTPException(404, "insufficient klines")
    intel = STORE.symbol(symbol.upper())
    depth = STORE.depths.get(symbol.upper())
    snap = build_snapshot(
        symbol.upper(),
        klines_map(STORE.klines.get(symbol.upper()) or {}),
        intel,
        depth,
        int(time.time() * 1000),
        timeframe,
        deals=STORE.deals.get(symbol.upper()),
        oi_prev=STORE.flow_oi_prev.get(symbol.upper()),
    )
    if not snap:
        feat = compute_features(symbol.upper(), timeframe, kl, int(time.time() * 1000))
        return feat
    return snap


@router.get("/strategies")
async def list_strategies(_: str = Depends(require_user)):
    custom = [{k: v for k, v in s.items() if k != "evaluate"} for s in STORE.custom_strategies]
    return {"items": catalog() + custom, "provider": get_provider().name}


class StrategyIn(BaseModel):
    id: str = Field(min_length=2, max_length=64)
    name: str
    direction: str = "LONG"
    timeframe: str = "15m"
    conditions: list[dict[str, Any]] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)


@router.post("/strategies")
async def create_strategy(body: StrategyIn, _: str = Depends(require_user)):
    spec = {
        "id": body.id,
        "name": body.name,
        "version": "v1.0",
        "kind": "custom",
        "direction": body.direction,
        "config": {**body.config, "conditions": body.conditions, "direction": body.direction, "timeframe": body.timeframe},
        "evaluate": custom_builder,
        "catalogVersion": "custom",
    }
    STORE.custom_strategies = [s for s in STORE.custom_strategies if s["id"] != body.id] + [spec]
    STORE.notifications.insert(0, {"ts": time.time(), "type": "STRATEGY_SAVED", "message": body.id})
    return {"ok": True, "id": body.id, "version": spec["version"]}


@router.get("/strategies/{sid}")
async def strategy_detail(sid: str, _: str = Depends(require_user)):
    spec = STRATEGIES.get(sid) or next((s for s in STORE.custom_strategies if s["id"] == sid), None)
    if not spec:
        raise HTTPException(404, "strategy not found")
    sigs = [s for s in STORE.signals if s.get("strategyId") == sid]
    trades = STORE.paper.get("closed") or []
    h = health([t for t in trades if t.get("strategy") == spec.get("name")], sigs, _age(), float(STORE.paper.get("drawdown") or 0))
    return {k: v for k, v in spec.items() if k != "evaluate"} | {"health": h, "signals": sigs[:40]}


@router.get("/signals")
async def list_signals(
    request: Request,
    strategy: str | None = None,
    status: str | None = None,
    symbol: str | None = None,
    session: str | None = None,
    min_confidence: float | None = Query(None),
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    items = list(STORE.signals)
    if strategy:
        items = [s for s in items if s.get("strategyId") == strategy]
    if status:
        items = [s for s in items if s.get("status") == status]
    if symbol:
        items = [s for s in items if s.get("symbol") == symbol.upper()]
    if session:
        items = [s for s in items if session in (s.get("sessions") or [])]
    if min_confidence is not None:
        items = [s for s in items if (s.get("confidenceScore") or 0) >= min_confidence]
    return {"items": [{**s, "description": describe_signal(s)} for s in items[:200]], "dataAgeSeconds": _age()}


@router.get("/sessions/heatmap")
async def session_heatmap(request: Request, metric: str = "net", _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    sessions = list(SESSION_ORDER)
    strategies: dict[str, dict[str, float]] = {}
    for b in STORE.backtests:
        sid = str(b.get("strategyId") or "unknown")
        row = strategies.setdefault(sid, {s: 0.0 for s in sessions})
        by = b.get("by_session") or {}
        for sess, stats in by.items():
            if sess not in row:
                row[sess] = 0.0
            if metric == "winRate":
                row[sess] += float(stats.get("winRate") or 0)
            elif metric == "count":
                row[sess] += float(stats.get("count") or 0)
            else:
                row[sess] += float(stats.get("net") or 0)
    return {"metric": metric, "sessions": sessions, "strategies": strategies}


@router.get("/signals/{sid}")
async def signal_detail(request: Request, sid: str, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    row = next((s for s in STORE.signals if s.get("id") == sid), None)
    if not row:
        raise HTTPException(404, "signal not found")
    last = next((r.get("last") for r in STORE.intel if r.get("symbol") == row.get("symbol")), None)
    return {**row, "monitor": monitor_view(row, last), "description": describe_signal(row)}


def _signal_or_404(sid: str) -> dict[str, Any]:
    row = next((s for s in STORE.signals if s.get("id") == sid), None)
    if not row:
        raise HTTPException(404, "signal not found")
    return row


@router.get("/signals/{sid}/validation")
async def signal_validation(request: Request, sid: str, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    row = _signal_or_404(sid)
    return {"items": row.get("validations") or [], "currentRuleScore": row.get("currentRuleScore"), "scoreKind": "RULE_VALIDATION_SCORE"}


@router.get("/signals/{sid}/events")
async def signal_events(request: Request, sid: str, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    return {"items": _signal_or_404(sid).get("events") or []}


@router.get("/signals/{sid}/outcome")
async def signal_outcome(request: Request, sid: str, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    row = _signal_or_404(sid)
    return row.get("outcome") or {"label": "OPEN"}


def _paper_positions() -> list[dict[str, Any]]:
    return list(STORE.paper.get("positions") or []) + list(STORE.paper.get("closed") or [])


def _last_marks() -> dict[str, Any]:
    return {r["symbol"]: r["last"] for r in STORE.intel if r.get("symbol") and r.get("last") is not None}


@router.get("/positions")
async def list_paper_positions(request: Request, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    marks = _last_marks()
    on_price(STORE.paper, marks, signals=STORE.signals)
    return {
        "source": "paper",
        "label": "Paper / simulated fills — not live Ourbit positions",
        "items": STORE.paper.get("positions") or [],
        "closed": STORE.paper.get("closed") or [],
    }


@router.get("/positions/{pid}")
async def paper_position(request: Request, pid: str, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    row = next((p for p in _paper_positions() if p.get("id") == pid or p.get("signalId") == pid), None)
    if not row:
        raise HTTPException(404, "position not found")
    return row


@router.get("/positions/{pid}/events")
async def paper_position_events(request: Request, pid: str, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    row = next((p for p in _paper_positions() if p.get("id") == pid or p.get("signalId") == pid), None)
    if not row:
        raise HTTPException(404, "position not found")
    sig = next((s for s in STORE.signals if s.get("id") == row.get("signalId") or s.get("positionId") == pid), None)
    return {"items": (row.get("events") or []) + ((sig or {}).get("events") or [])}


@router.get("/positions/{pid}/performance")
async def paper_position_perf(request: Request, pid: str, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    row = next((p for p in _paper_positions() if p.get("id") == pid or p.get("signalId") == pid), None)
    if not row:
        raise HTTPException(404, "position not found")
    return position_performance(row)


@router.get("/strategies/{sid}/signal-performance")
async def strategy_signal_perf(sid: str, _: str = Depends(require_user)):
    sigs = [s for s in STORE.signals if s.get("strategyId") == sid]
    return summarize_signals(sigs)


@router.get("/strategies/{sid}/validation-performance")
async def strategy_validation_perf(sid: str, _: str = Depends(require_user)):
    sigs = [s for s in STORE.signals if s.get("strategyId") == sid]
    return validation_performance(sigs)


@router.get("/lifecycle/policy")
async def lifecycle_policy(_: str = Depends(require_user)):
    from dataclasses import asdict

    return asdict(LifecyclePolicy())


@router.get("/lifecycle/metrics")
async def lifecycle_metrics(request: Request, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    return summarize_signals(list(STORE.signals))


@router.post("/signals/evaluate/{symbol}")
async def eval_symbol(symbol: str, _: str = Depends(require_user)):
    kl = klines_map(STORE.klines.get(symbol.upper()) or {})
    intel = next((r for r in STORE.intel if r.get("symbol") == symbol.upper()), None)
    sigs = evaluate_symbol(
        symbol.upper(),
        kl,
        intel,
        STORE.depths.get(symbol.upper()),
        risk=RiskConfig(),
        portfolio=STORE.paper,
        existing=STORE.signals,
        data_age_s=_age(),
        extra_strategies=STORE.custom_strategies,
    )
    STORE.signals = merge_signals(STORE.signals, sigs)
    return {"items": sigs}


class BacktestIn(BaseModel):
    strategyId: str
    symbol: str = "BTC_USDT"
    timeframe: str = "15m"
    fee: float | None = None
    makerFee: float | None = None
    takerFee: float | None = None
    slippage: float = 0.0008
    capital: float = 10_000
    funding: float = 0.0
    leverage: float = 10.0
    config: dict[str, Any] | None = None
    grid: dict[str, list[Any]] | None = None


@router.post("/backtests")
async def create_backtest(body: BacktestIn, request: Request, _: str = Depends(require_user)):
    kl = _kl(body.symbol.upper(), body.timeframe)
    if not kl or len(kl.close) < 60:
        raise HTTPException(400, "need >=60 candles on the API store for this symbol/timeframe")
    backtests_running.inc()
    t0 = time.perf_counter()
    hist: list[dict[str, Any]] = list((getattr(STORE, "funding_history", None) or {}).get(body.symbol.upper()) or [])
    if not hist:
        try:
            from app.online.scope import online_scope
            from app.security.deps import get_client
            from app.trading.funding_ingest import ensure_funding_history

            with online_scope("api_funding", data_type="funding", symbol=body.symbol.upper(), refresh="on_demand"):
                hist = await ensure_funding_history(STORE, get_client(request), body.symbol.upper())
        except Exception:
            hist = []
    from app.trading.contract_specs import contract_spec_for

    spec = contract_spec_for(STORE, body.symbol.upper())
    try:
        risk = RiskConfig(initial_capital=body.capital)
        extra = klines_map(STORE.klines.get(body.symbol.upper()) or {})
        res = run_backtest(
            symbol=body.symbol.upper(),
            kl=kl,
            strategy_id=body.strategyId,
            cfg=risk,
            fee=body.fee,
            maker_fee=body.makerFee,
            taker_fee=body.takerFee,
            slippage=body.slippage,
            funding_per_8h=body.funding,
            extra_klines=extra,
            timeframe=body.timeframe,
            strategy_config=body.config or None,
            funding_history=hist,
            contract_spec=spec,
            leverage=body.leverage,
        )
    finally:
        backtests_running.dec()
        backtest_duration.observe(time.perf_counter() - t0)
    rec = {"id": uuid.uuid4().hex[:12], "createdAt": time.time(), "config": body.model_dump(), **res}
    STORE.backtests.insert(0, rec)
    return rec


@router.get("/backtests")
async def list_backtests(_: str = Depends(require_user)):
    return {"items": [{k: v for k, v in b.items() if k != "trades"} | {"tradeCount": len(b.get("trades") or [])} for b in STORE.backtests[:50]]}


@router.get("/backtests/{bid}")
async def backtest_detail(bid: str, _: str = Depends(require_user)):
    row = next((b for b in STORE.backtests if b.get("id") == bid), None)
    if not row:
        raise HTTPException(404, "backtest not found")
    return row


class PatternDiscoveryIn(BaseModel):
    symbols: str = "BTC_USDT,ETH_USDT,SOL_USDT,DOGE_USDT"
    timeframe: str = "4h"
    lookbackDays: int = 365
    forwardBars: int = 6
    favorableReturn: float = 0.03
    warmup: int = 60
    maxConditions: int = 3
    minSampleSize: int = 30
    minSymbols: int = 3
    baselineMultiple: float = 1.5
    isBars: int = 180
    oosBars: int = 60
    cache: str = ""
    reportTopN: int = 20


@router.post("/pattern-discovery")
async def create_pattern_discovery(body: PatternDiscoveryIn, _: str = Depends(require_user)):
    """Launch scripts/pattern_discovery.py in a subprocess. Returns immediately (RUNNING)."""
    try:
        rec = await start_job(body.model_dump())
    except DiscoveryBusy:
        raise HTTPException(
            409,
            "A pattern-discovery run is already in progress. Wait for it to finish before starting another.",
        ) from None
    except DiscoveryUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return {"jobId": rec["jobId"], "status": rec["status"], "startedAt": rec["startedAt"]}


@router.get("/pattern-discovery")
async def list_pattern_discovery(_: str = Depends(require_user)):
    return {"items": list_jobs()}


@router.get("/pattern-discovery/{job_id}")
async def pattern_discovery_detail(job_id: str, _: str = Depends(require_user)):
    rec = get_job(job_id)
    if not rec:
        raise HTTPException(404, "pattern-discovery job not found")
    return rec


DISCIPLINE_WORST_N = 20


def _latest_mae_report() -> dict[str, Any] | None:
    """Most recent completed MAE-reconstruction job's report, if any."""
    for item in mae_jobs.list_jobs():
        if item.get("status") == "DONE":
            full = mae_jobs.get_job(str(item["jobId"]))
            if full and isinstance(full.get("report"), dict):
                return full["report"]
    return None


@router.get("/performance/discipline")
async def performance_discipline(client: OurbitClient = Depends(get_client), _: str = Depends(require_user)):
    """Diagnostic/retrospective-only discipline analytics: stop-loss counterfactual, a
    volatility-based reference stop, and near-miss (large-drawdown-then-win) trades. Read-only
    history + public kline data; never touches live orders or lifecycle/strategy logic."""
    try:
        with online_scope("api_account", data_type="account", refresh="on_demand"):
            trades, meta = await fetch_live_closed_trades(client)
            contract_sizes = await fetch_contract_sizes(client)
    except OnlineDeniedError as exc:
        raise HTTPException(503, f"online account denied ({exc.code})") from exc
    except OurbitDeniedError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc

    loss_trades = [t for t in trades if t.get("stopLoss") is None and float(t.get("netPnl") or 0) < 0]
    loss_trades.sort(key=lambda t: float(t.get("netPnl") or 0))
    worst = loss_trades[:DISCIPLINE_WORST_N]

    sem = asyncio.Semaphore(4)

    async def _one(trade: dict[str, Any]) -> dict[str, Any]:
        symbol = str(trade.get("symbol") or "")
        entry_time_s = trade.get("entryTime")
        size = contract_sizes.get(symbol.upper(), 1.0)
        if entry_time_s is None:
            ref_stop = {"available": False, "refStopPct": None, "atrPercentage": None, "basis": "missing_entry_time", "disclaimer": ""}
        else:
            async with sem:
                ref_stop = await reference_stop_distance(client, symbol, float(entry_time_s))
        cf = counterfactual_loss(trade, ref_stop, contract_size=size)
        return {
            "tradeId": trade.get("id"),
            "symbol": symbol,
            "entryTime": entry_time_s,
            "exitTime": trade.get("exitTime"),
            "entryPrice": trade.get("entryPrice"),
            "exitPrice": trade.get("exitPrice"),
            "refStop": ref_stop,
            "counterfactual": cf,
        }

    rows = await asyncio.gather(*(_one(t) for t in worst))

    actual_total = sum(float(r["counterfactual"]["actualLossCash"] or 0) for r in rows)
    capped_total = sum(float(r["counterfactual"]["cappedLossCash"] or r["counterfactual"]["actualLossCash"] or 0) for r in rows)
    viz1 = {
        "worstTrades": rows,
        "totals": {
            "actualLossCash": round(actual_total, 6),
            "cappedLossCash": round(capped_total, 6),
            "avoidableCash": round(capped_total - actual_total, 6),
        },
        "basis": "capped_at_reference_atr_stop_cash",
    }
    viz2 = {
        "worstTrades": rows,
        "disclaimer": (
            "Illustrative reference point only — a volatility-normalized stop distance for "
            "this symbol at this time, derived from its own historical ATR. Not a "
            "recommendation for any specific future trade."
        ),
    }

    equity_now = meta.get("equityNow")
    if equity_now is None:
        viz3: dict[str, Any] = {
            "available": False,
            "reason": (
                "Unavailable — requires the account's API key to have asset/balance read "
                "permission enabled on Ourbit."
            ),
            "trades": [],
        }
    else:
        mae_report = _latest_mae_report()
        if mae_report is None:
            viz3 = {
                "available": False,
                "reason": "No completed MAE-reconstruction job yet. Start one from this tab, then reload.",
                "trades": [],
            }
        else:
            results = mae_report.get("results") or {}
            win_trades = [t for t in trades if float(t.get("netPnl") or 0) > 0]
            near_miss_rows = []
            for t in win_trades:
                raw_id = str(t.get("id") or "")
                mae_entry = results.get(raw_id)
                if not mae_entry:
                    continue
                size = contract_sizes.get(str(t.get("symbol") or "").upper(), 1.0)
                nm = near_miss_equity_pct(t, mae_entry.get("mae"), contract_size=size)
                if not nm["available"]:
                    continue
                near_miss_rows.append(
                    {
                        "tradeId": t.get("id"),
                        "symbol": t.get("symbol"),
                        "entryTime": t.get("entryTime"),
                        "exitTime": t.get("exitTime"),
                        "netPnl": t.get("netPnl"),
                        "maeCash": nm["maeCash"],
                        "maeEquityPct": nm["maeEquityPct"],
                        "equityAtTrade": t.get("equityAtTrade"),
                        "equityBasis": nm["equityBasis"],
                    }
                )
            near_miss_rows.sort(key=lambda r: float(r["maeEquityPct"] or 0), reverse=True)
            viz3 = {"available": True, "reason": None, "trades": near_miss_rows[:DISCIPLINE_WORST_N]}

    return {
        "meta": {"tradesEvaluated": len(trades), "equityNow": equity_now, "note": meta.get("note")},
        "stopLossCounterfactual": viz1,
        "referenceStop": viz2,
        "nearMissTrades": viz3,
    }


@router.post("/performance/mae-reconstruction")
async def start_mae_reconstruction(client: OurbitClient = Depends(get_client), _: str = Depends(require_user)):
    """Launch scripts/reconstruct_mae.py in a subprocess against the current live closed
    trades. Returns immediately (RUNNING)."""
    try:
        with online_scope("api_account", data_type="account", refresh="on_demand"):
            trades, _meta = await fetch_live_closed_trades(client)
    except OnlineDeniedError as exc:
        raise HTTPException(503, f"online account denied ({exc.code})") from exc
    except OurbitDeniedError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc

    try:
        rec = await mae_jobs.start_job(trades)
    except mae_jobs.ReconstructionBusy:
        raise HTTPException(
            409,
            "An MAE-reconstruction run is already in progress. Wait for it to finish before starting another.",
        ) from None
    except mae_jobs.ReconstructionUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    return {"jobId": rec["jobId"], "status": rec["status"], "startedAt": rec["startedAt"], "tradeCount": rec["tradeCount"]}


@router.get("/performance/mae-reconstruction")
async def list_mae_reconstruction(_: str = Depends(require_user)):
    return {"items": mae_jobs.list_jobs()}


@router.get("/performance/mae-reconstruction/{job_id}")
async def mae_reconstruction_detail(job_id: str, _: str = Depends(require_user)):
    rec = mae_jobs.get_job(job_id)
    if not rec:
        raise HTTPException(404, "mae-reconstruction job not found")
    return rec


@router.post("/backtests/walk-forward")
async def wf(body: BacktestIn, _: str = Depends(require_user)):
    kl = _kl(body.symbol.upper(), body.timeframe)
    if not kl or len(kl.close) < 150:
        raise HTTPException(400, "need >=150 candles")
    return walk_forward(
        body.symbol.upper(),
        kl,
        body.strategyId,
        fee=body.fee,
        maker_fee=body.makerFee,
        taker_fee=body.takerFee,
        slippage=body.slippage,
        funding_per_8h=body.funding,
        leverage=body.leverage,
    )


@router.post("/backtests/sensitivity")
async def sens(body: BacktestIn, _: str = Depends(require_user)):
    kl = _kl(body.symbol.upper(), body.timeframe)
    if not kl or len(kl.close) < 80:
        raise HTTPException(400, "need >=80 candles")
    return {"surface": sensitivity(body.symbol.upper(), kl, body.strategyId, fee=body.fee, slippage=body.slippage)}


@router.post("/backtests/ablation")
async def ablate(body: BacktestIn, _: str = Depends(require_user)):
    """Feature-group contribution: ALL, then one group disabled per run."""
    kl = _kl(body.symbol.upper(), body.timeframe)
    if not kl or len(kl.close) < 80:
        raise HTTPException(400, "need >=80 candles")
    extra = klines_map(STORE.klines.get(body.symbol.upper()) or {})
    return ablation(
        body.symbol.upper(),
        kl,
        body.strategyId,
        base_config=body.config or None,
        cfg=RiskConfig(initial_capital=body.capital),
        fee=body.fee,
        slippage=body.slippage,
        extra_klines=extra,
        timeframe=body.timeframe,
    )


@router.post("/backtests/sweep")
async def sweep(body: BacktestIn, _: str = Depends(require_user)):
    """One parameter at a time. Prefer plateaus; a single peak is treated as noise."""
    kl = _kl(body.symbol.upper(), body.timeframe)
    if not kl or len(kl.close) < 80:
        raise HTTPException(400, "need >=80 candles")
    grid = body.grid or (CONTINUATION_GRID if body.strategyId == "mtf_trend_continuation" else None)
    if not grid:
        raise HTTPException(400, "grid required for this strategy")
    extra = klines_map(STORE.klines.get(body.symbol.upper()) or {})
    return {
        "rows": param_sweep(
            body.symbol.upper(),
            kl,
            body.strategyId,
            grid,
            base_config=body.config or None,
            cfg=RiskConfig(initial_capital=body.capital),
            fee=body.fee,
            slippage=body.slippage,
            extra_klines=extra,
            timeframe=body.timeframe,
        ),
        "note": "historical only; plateaus over spikes",
    }


@router.get("/paper")
async def paper(request: Request, _: str = Depends(require_user)):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    marks = _last_marks()
    on_price(STORE.paper, marks, signals=STORE.signals)
    book = dict(STORE.paper)
    book["source"] = "paper"
    book["label"] = "Paper / simulated fills — not live Ourbit PnL"
    return book


_LIVE_CACHE_TTL_SEC = 45.0


async def _ensure_live_closed(request: Request, *, refresh: bool = False) -> None:
    """Pull read-only history_positions into STORE (never places orders)."""
    from app.online.exceptions import OnlineDeniedError
    from app.online.scope import online_scope
    from app.ourbit.rest import OurbitDeniedError, OurbitHttpError
    from app.security.deps import get_client
    from app.trading.performance.ourbit_live import fetch_deposit_total, fetch_live_closed_trades

    meta = getattr(STORE, "live_account_meta", None) or {}
    synced = float(meta.get("syncedAt") or 0)
    has_cache = bool(getattr(STORE, "live_closed_trades", None)) or bool(synced)
    if has_cache and not refresh and (time.time() - synced) < _LIVE_CACHE_TTL_SEC:
        return

    client = get_client(request)
    try:
        with online_scope("api_account", data_type="account", refresh="on_demand"):
            trades, live_meta = await fetch_live_closed_trades(client)
            # Tier-2 capital basis (see engine.py's capital-basis chain): only attempted when
            # tier 1 (equity backsolve) is unavailable, and piggybacks on this same 45s
            # freshness cache rather than fetching on every request.
            if live_meta.get("initialCapitalEstimate") is None:
                live_meta["depositTotal"] = await fetch_deposit_total(client)
    except OnlineDeniedError as exc:
        raise HTTPException(503, f"online account denied ({exc.code})") from exc
    except OurbitDeniedError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OurbitHttpError as exc:
        raise HTTPException(502, "upstream error") from exc

    STORE.live_closed_trades = trades
    STORE.live_account_meta = live_meta


async def _performance_snapshot(
    request: Request,
    *,
    source: str = "paper",
    refresh: bool = False,
) -> dict[str, Any]:
    from app.config import get_settings
    from app.trading.performance import build_performance_snapshot

    settings = get_settings()
    src = (source or "paper").lower().strip()
    if src not in ("paper", "live"):
        raise HTTPException(400, "source must be paper or live")

    live_capital_override = None
    if src == "live":
        await _ensure_live_closed(request, refresh=refresh)
        persist = getattr(request.app.state, "persist", None)
        if persist:
            live_capital_override = await persist.get_live_capital_override()

    return build_performance_snapshot(
        STORE,
        cfg=RiskConfig(),
        min_sample=int(settings.trader_min_sample_size),
        source=src,
        live_capital_override=live_capital_override,
    )


def _bound_performance_snap(snap: dict[str, Any]) -> dict[str, Any]:
    trades = snap.get("trades") or []
    snap["trades"] = trades[-200:]
    curve = (snap.get("overview") or {}).get("equityCurve") or []
    if len(curve) > 500:
        snap["overview"] = {**snap["overview"], "equityCurve": curve[:: max(1, len(curve) // 400)][-400:]}
    return snap


async def _performance_response(request: Request, source: str, refresh: bool) -> dict[str, Any]:
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    if source == "paper":
        marks = _last_marks()
        on_price(STORE.paper, marks, signals=STORE.signals)
    snap = await _performance_snapshot(request, source=source, refresh=refresh)
    return _bound_performance_snap(snap)


@router.get("/performance")
async def trader_performance(
    request: Request,
    source: str = Query("paper", pattern="^(paper|live)$"),
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    """Trader performance snapshot. source=paper (simulated) or live (Ourbit history_positions, read-only).

    One source per response — never a blend. Prefer /performance/live or /performance/paper.
    """
    return await _performance_response(request, source, refresh)


@router.get("/performance/live")
async def trader_performance_live(
    request: Request,
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    """Live Ourbit account snapshot only. Does not read STORE.paper."""
    return await _performance_response(request, "live", refresh)


@router.get("/performance/paper")
async def trader_performance_paper(
    request: Request,
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    """Standing paper-simulation book only. Does not include live Ourbit history."""
    return await _performance_response(request, "paper", refresh)


@router.get("/performance/overview")
async def trader_performance_overview(
    request: Request,
    source: str = Query("paper", pattern="^(paper|live)$"),
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    snap = await _performance_snapshot(request, source=source, refresh=refresh)
    ov = dict(snap.get("overview") or {})
    ov.pop("equityCurve", None)
    return {
        "source": snap.get("source"),
        "label": snap.get("label"),
        "dataQuality": snap.get("dataQuality"),
        "overview": ov,
        "openBook": snap.get("openBook"),
        "scorecard": snap.get("scorecard"),
        "alertCount": len(snap.get("alerts") or []),
        "config": snap.get("config"),
    }


@router.get("/performance/equity")
async def trader_performance_equity(
    request: Request,
    source: str = Query("paper", pattern="^(paper|live)$"),
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    snap = await _performance_snapshot(request, source=source, refresh=refresh)
    ov = snap.get("overview") or {}
    return {
        "source": snap.get("source"),
        "equityCurve": ov.get("equityCurve") or [],
        "drawdown": ov.get("drawdown"),
        "sampleSize": ov.get("sampleSize"),
        "formulas": {"drawdown": (ov.get("formulas") or {}).get("drawdown")},
    }


@router.get("/performance/risk-reward")
async def trader_performance_rr(
    request: Request,
    source: str = Query("paper", pattern="^(paper|live)$"),
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    snap = await _performance_snapshot(request, source=source, refresh=refresh)
    body = dict(snap.get("riskReward") or {})
    body["source"] = snap.get("source")
    body["label"] = snap.get("label")
    return body


@router.get("/performance/behavior")
async def trader_performance_behavior(
    request: Request,
    source: str = Query("paper", pattern="^(paper|live)$"),
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    snap = await _performance_snapshot(request, source=source, refresh=refresh)
    body = dict(snap.get("behavior") or {})
    body["source"] = snap.get("source")
    body["label"] = snap.get("label")
    return body


@router.get("/performance/alerts")
async def trader_performance_alerts(
    request: Request,
    source: str = Query("paper", pattern="^(paper|live)$"),
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    snap = await _performance_snapshot(request, source=source, refresh=refresh)
    return {"source": snap.get("source"), "items": snap.get("alerts") or [], "updatedAt": time.time()}


@router.get("/performance/insights")
async def trader_performance_insights(
    request: Request,
    source: str = Query("paper", pattern="^(paper|live)$"),
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    snap = await _performance_snapshot(request, source=source, refresh=refresh)
    return {"source": snap.get("source"), "items": snap.get("insights") or [], "scorecard": snap.get("scorecard")}


@router.get("/performance/symbols")
async def trader_performance_symbols(
    request: Request,
    source: str = Query("paper", pattern="^(paper|live)$"),
    refresh: bool = Query(False),
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    snap = await _performance_snapshot(request, source=source, refresh=refresh)
    return {
        "source": snap.get("source"),
        "items": snap.get("bySymbol") or [],
        "byDirection": snap.get("byDirection"),
        "byStrategy": snap.get("byStrategy"),
    }


@router.get("/performance/trades")
async def trader_performance_trades(
    request: Request,
    source: str = Query("paper", pattern="^(paper|live)$"),
    refresh: bool = Query(False),
    symbol: str | None = None,
    direction: str | None = None,
    win: bool | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: str = Depends(require_user),
):
    persist = getattr(request.app.state, "persist", None)
    if persist:
        await persist.hydrate_store()
    trades = list((await _performance_snapshot(request, source=source, refresh=refresh)).get("trades") or [])
    if symbol:
        trades = [t for t in trades if str(t.get("symbol") or "").upper() == symbol.upper()]
    if direction:
        trades = [t for t in trades if str(t.get("direction") or "").upper() == direction.upper()]
    if win is not None:
        trades = [t for t in trades if t.get("win") is win]
    total = len(trades)
    # newest first for explorer
    trades = list(reversed(trades))
    page = trades[offset : offset + limit]
    return {"items": page, "total": total, "limit": limit, "offset": offset, "source": source}


@router.get("/research/events")
async def research_events(
    symbol: str = "BTC_USDT",
    timeframe: str = "15m",
    event: str = "volume_spike",
    _: str = Depends(require_user),
):
    kl = _kl(symbol.upper(), timeframe)
    if not kl:
        raise HTTPException(404, "no klines")
    pred = default_predicates().get(event)
    if not pred:
        raise HTTPException(400, "unknown event")
    return event_study(kl, pred, timeframe, symbol.upper())


class ResearchIn(BaseModel):
    symbol: str = "BTC_USDT"
    timeframe: str = "15m"
    conditions: list[dict[str, Any]]


@router.post("/research/query")
async def research_query(body: ResearchIn, _: str = Depends(require_user)):
    kl = _kl(body.symbol.upper(), body.timeframe)
    if not kl:
        raise HTTPException(404, "no klines")
    return event_study(kl, parse_conditions(body.conditions), body.timeframe, body.symbol.upper())


@router.get("/research/analogues/{symbol}")
async def research_analogues(symbol: str, timeframe: str = "15m", _: str = Depends(require_user)):
    kl = _kl(symbol.upper(), timeframe)
    if not kl or len(kl.close) < 80:
        raise HTTPException(404, "need history")
    hist: list[tuple[dict[str, Any], list[float]]] = []
    for i in range(40, len(kl.close) - 5):
        window = Klines(
            interval=kl.interval,
            time=kl.time[: i + 1],
            open=kl.open[: i + 1],
            high=kl.high[: i + 1],
            low=kl.low[: i + 1],
            close=kl.close[: i + 1],
            vol=kl.vol[: i + 1],
            amount=kl.amount[: i + 1],
        )
        vals = compute_features(symbol.upper(), timeframe, window, window.time[-1] if window.time else i)["values"]
        fwd = [kl.close[i + 5] / kl.close[i] - 1.0]
        hist.append((vals, fwd))
    cur = compute_features(symbol.upper(), timeframe, kl, kl.time[-1] if kl.time else 0)["values"]
    return analogues(cur, hist)


@router.get("/notifications")
async def notes(_: str = Depends(require_user)):
    return {"items": STORE.notifications[:100]}


@router.get("/compare")
async def compare(_: str = Depends(require_user)):
    items = []
    for b in STORE.backtests[:8]:
        items.append(
            {
                "id": b.get("id"),
                "strategyId": b.get("strategyId"),
                "symbol": b.get("symbol"),
                "total_return": b.get("total_return"),
                "sharpe": b.get("sharpe"),
                "max_drawdown": b.get("max_drawdown"),
                "win_rate": b.get("win_rate"),
                "profit_factor": b.get("profit_factor"),
                "expectancy": b.get("expectancy"),
                "by_session": b.get("by_session"),
                "by_regime": b.get("by_regime"),
            }
        )
    paper = STORE.paper
    return {
        "backtests": items,
        "paper": {
            "source": "paper",
            "label": "Standing paper simulation — not live Ourbit, not a backtest run",
            "equity": paper.get("equity"),
            "drawdown": paper.get("drawdown"),
            "closed": len(paper.get("closed") or []),
        },
        "note": "Independent series. No combined PnL, win rate, or equity across paper, backtests, and live.",
    }
