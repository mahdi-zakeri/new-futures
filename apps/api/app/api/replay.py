"""Historical replay HTTP API. Visual bar replay and full-period runs share one engine."""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.security.deps import require_user
from app.storage.memory import STORE
from app.trading.replay import (
    COMPLETED,
    PAUSED,
    RUNNING,
    STOPPED,
    ReplayError,
    ReplaySession,
    create_session,
)

router = APIRouter(prefix="/api/v1/trading/replay", tags=["replay"])

MAX_SESSIONS = 8
MAX_STEP = 5000


class ReplayIn(BaseModel):
    symbol: str = "BTC_USDT"
    strategyId: str = "mtf_trend_continuation"
    timeframe: str = "15m"
    startTs: int | None = Field(default=None, description="ms; first candle closing at or after this")
    endTs: int | None = Field(default=None, description="ms; last candle closing at or before this")
    capital: float = Field(default=10_000.0, gt=0)
    fee: float = Field(default=0.0004, ge=0, le=0.01)
    slippage: float = Field(default=0.0002, ge=0, le=0.01)
    riskPerTrade: float = Field(default=0.005, gt=0, le=0.1)
    leverage: float = Field(default=1.0, ge=1, le=100)
    ambiguityPolicy: str = "CONSERVATIVE"
    speed: float = Field(default=1.0, gt=0, le=100)
    warmup: int = Field(default=60, ge=25, le=500)
    contextBars: int = Field(default=300, ge=20, le=1500)
    config: dict[str, Any] | None = None


class StepIn(BaseModel):
    n: int = Field(default=1, ge=1, le=MAX_STEP)


def _get(session_id: str) -> ReplaySession:
    sess = STORE.replay_sessions.get(session_id)
    if not sess:
        raise HTTPException(404, "replay session not found (sessions are in-process and not persisted)")
    return sess


def _evict() -> None:
    while len(STORE.replay_sessions) > MAX_SESSIONS:
        oldest = min(STORE.replay_sessions.values(), key=lambda s: s.created_at)
        STORE.replay_sessions.pop(oldest.id, None)


@router.post("")
async def create(body: ReplayIn, _: str = Depends(require_user)):
    try:
        sess = create_session(
            STORE,
            symbol=body.symbol.upper(),
            strategy_id=body.strategyId,
            timeframe=body.timeframe,
            start_ts=body.startTs,
            end_ts=body.endTs,
            capital=body.capital,
            fee=body.fee,
            slippage=body.slippage,
            risk_per_trade=body.riskPerTrade,
            leverage=body.leverage,
            ambiguity_policy=body.ambiguityPolicy,
            speed=body.speed,
            warmup=body.warmup,
            context_bars=body.contextBars,
            overrides=body.config or None,
            now_ms=int(time.time() * 1000),
        )
    except ReplayError as exc:
        raise HTTPException(400, str(exc)) from exc
    STORE.replay_sessions[sess.id] = sess
    _evict()
    return sess.public()


@router.get("")
async def index(_: str = Depends(require_user)):
    rows = sorted(STORE.replay_sessions.values(), key=lambda s: s.created_at, reverse=True)
    return {
        "items": [
            {
                "sessionId": s.id,
                "symbol": s.cfg.symbol,
                "strategyId": s.cfg.strategy_id,
                "timeframe": s.cfg.timeframe,
                "status": s.status,
                "processed": s.processed,
                "total": s.total,
                "virtualTime": s.frame()["virtualTime"],
                "trades": len(s.trades),
            }
            for s in rows
        ]
    }


@router.get("/{session_id}")
async def show(session_id: str, _: str = Depends(require_user)):
    return _get(session_id).public()


@router.get("/{session_id}/state")
async def state(session_id: str, since: int | None = Query(default=None), _: str = Depends(require_user)):
    return _get(session_id).frame(since=since)


@router.post("/{session_id}/start")
async def start(session_id: str, _: str = Depends(require_user)):
    sess = _get(session_id)
    sess.set_status(RUNNING)
    return sess.frame()


@router.post("/{session_id}/pause")
async def pause(session_id: str, _: str = Depends(require_user)):
    sess = _get(session_id)
    sess.set_status(PAUSED)
    return sess.frame()


@router.post("/{session_id}/resume")
async def resume(session_id: str, _: str = Depends(require_user)):
    sess = _get(session_id)
    sess.set_status(RUNNING)
    return sess.frame()


@router.post("/{session_id}/stop")
async def stop(session_id: str, _: str = Depends(require_user)):
    sess = _get(session_id)
    sess.set_status(STOPPED)
    return sess.frame()


@router.post("/{session_id}/step")
def step(session_id: str, body: StepIn | None = None, _: str = Depends(require_user)):
    """Sync on purpose: bar processing is CPU work and must not block the event loop."""
    sess = _get(session_id)
    return sess.step((body or StepIn()).n)


@router.post("/{session_id}/run")
def run(session_id: str, _: str = Depends(require_user)):
    """Full-period backtest: the same per-bar path as visual replay, no clock waiting.

    Cost grows with bars x window, like the statistical backtest. Long periods take minutes.
    """
    sess = _get(session_id)
    sess.run()
    return sess.report()


@router.post("/{session_id}/reset")
async def reset(session_id: str, _: str = Depends(require_user)):
    sess = _get(session_id)
    sess.reset()
    return sess.public()


@router.get("/{session_id}/events")
async def events(session_id: str, since: int | None = Query(default=None), _: str = Depends(require_user)):
    sess = _get(session_id)
    rows = [e for e in sess.events if since is None or e["seq"] > since]
    return {"items": rows, "seq": sess.event_seq}


@router.get("/{session_id}/trades")
async def trades(session_id: str, _: str = Depends(require_user)):
    sess = _get(session_id)
    return {"items": sess.trades, "segments": sess.segments()}


@router.get("/{session_id}/metrics")
async def metrics(session_id: str, _: str = Depends(require_user)):
    return _get(session_id).metrics()


@router.get("/{session_id}/decision-traces")
async def decision_traces(session_id: str, only_signals: bool = False, _: str = Depends(require_user)):
    sess = _get(session_id)
    return {"items": sess.signal_traces if only_signals else sess.traces}


@router.get("/{session_id}/report")
async def report(session_id: str, _: str = Depends(require_user)):
    sess = _get(session_id)
    if sess.status not in (COMPLETED, STOPPED):
        return {**sess.report(), "partial": True}
    return sess.report()
