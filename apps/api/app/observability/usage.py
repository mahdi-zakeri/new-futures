"""In-app usage: what the intelligence loop is actually doing right now."""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.observability.metrics import snapshot as freshness
from app.storage.memory import STORE
from app.trading.sessions import session_state


LIVE = {
    "CREATED",
    "VALIDATING",
    "VALID",
    "VALID_WITH_WARNING",
    "WAITING_ENTRY",
    "TRIGGERED",
    "ACTIVE",
    "TP1_HIT",
    "TP2_HIT",
}


def usage() -> dict[str, Any]:
    store = STORE
    kline_symbols = len(store.klines)
    kline_series = sum(len(v) for v in store.klines.values())
    by_status = dict(Counter(str(s.get("status") or "?") for s in store.signals))
    by_strategy = dict(Counter(str(s.get("strategyId") or s.get("strategy") or "?") for s in store.signals))
    by_dir = dict(Counter(str(s.get("direction") or "?") for s in store.signals))
    by_setup = dict(Counter(str(s.get("setup") or "—") for s in store.signals if s.get("setup")))
    paper = store.paper or {}
    closed = paper.get("closed") or []
    sess = session_state()
    return {
        "universe": len(store.tickers),
        "scored": len(store.intel),
        "alerts": len(store.alerts),
        "depths": len(store.depths),
        "klineSymbols": kline_symbols,
        "klineSeries": kline_series,
        "watchlists": {k: len(v) for k, v in (store.watchlists or {}).items()},
        "customStrategies": len(store.custom_strategies),
        "backtests": len(store.backtests),
        "notifications": len(store.notifications),
        "signals": {
            "total": len(store.signals),
            "live": sum(1 for s in store.signals if s.get("status") in LIVE),
            "byStatus": by_status,
            "byStrategy": by_strategy,
            "byDirection": by_dir,
            "bySetup": by_setup,
        },
        "paper": {
            "equity": paper.get("equity"),
            "balance": paper.get("balance"),
            "drawdown": paper.get("drawdown"),
            "openCount": paper.get("openCount") or len(paper.get("positions") or []),
            "closedCount": len(closed) if isinstance(closed, list) else 0,
        },
        "session": {
            "active": list(sess.active),
            "next": sess.next_session,
            "overlap": sess.overlap,
            "secondsToNext": sess.seconds_to_next,
        },
        "freshness": freshness(),
        "storeUpdatedAt": store.updated_at,
        "revision": store._rev,
        "ai": {
            "spendUsd": (store.ai_usage or {}).get("spendUsd") or 0,
            "requests": (store.ai_usage or {}).get("requests") or 0,
            "cacheHits": (store.ai_usage or {}).get("cacheHits") or 0,
            "newsSignals": len(store.ai_news_signals),
            "analyses": len(store.ai_analyses),
        },
    }
