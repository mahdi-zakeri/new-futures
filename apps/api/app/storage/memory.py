from __future__ import annotations

import json
import time
from typing import Any


class MemoryStore:
    """In-process store used for tests and MEMORY_STORE=true."""

    def __init__(self) -> None:
        self.tickers: dict[str, dict[str, Any]] = {}
        self.klines: dict[str, dict[str, dict[str, Any]]] = {}
        self.depths: dict[str, dict[str, Any]] = {}
        self.deals: dict[str, list[dict[str, Any]]] = {}
        self.intel: list[dict[str, Any]] = []
        self.alerts: list[dict[str, Any]] = []
        self.contracts: dict[str, dict[str, Any]] = {}
        self.funding_history: dict[str, list[dict[str, Any]]] = {}
        self.watchlists: dict[str, list[str]] = {
            "My Favorites": [],
            "High Volatility": [],
            "Scalping": [],
            "Breakouts": [],
            "Research": [],
        }
        self.scoring_weights: dict[str, float] = {}
        self.signals: list[dict[str, Any]] = []
        self.custom_strategies: list[dict[str, Any]] = []
        self.backtests: list[dict[str, Any]] = []
        # Historical replay sessions, newest last. In-process only, like backtests.
        self.replay_sessions: dict[str, Any] = {}
        self.notifications: list[dict[str, Any]] = []
        self.ai_analyses: list[dict[str, Any]] = []
        self.ai_news_articles: list[dict[str, Any]] = []
        self.ai_news_signals: list[dict[str, Any]] = []
        self.ai_news_events: list[dict[str, Any]] = []
        self.news_articles = self.ai_news_articles
        self.news_signals = self.ai_news_signals
        self.news_events = self.ai_news_events
        self.news_sources: dict[str, dict[str, Any]] = {}
        self.news_stories: list[dict[str, Any]] = []
        self.news_reactions: list[dict[str, Any]] = []
        self.news_metrics: dict[str, Any] = {}
        self.ai_traces: list[dict[str, Any]] = []
        self.ai_requests: list[dict[str, Any]] = []
        self.ai_feedback: list[dict[str, Any]] = []
        self.ai_usage: dict[str, Any] = {
            "day": "",
            "spendUsd": 0.0,
            "requests": 0,
            "cacheHits": 0,
            "failures": 0,
            "byTask": {},
            "byModel": {},
        }
        self.activity: dict[str, dict[str, dict[str, Any]]] = {}
        self.activity_history: dict[str, dict[str, list[float]]] = {}
        self.activity_oi_prev: dict[str, float] = {}
        self.activity_trade_ewma: dict[str, float] = {}
        self.activity_session_rvol: dict[str, dict[str, list[float]]] = {}
        self.activity_events: list[dict[str, Any]] = []
        self.activity_weights: dict[str, float] = {}
        self.flow: dict[str, dict[str, dict[str, Any]]] = {}
        self.flow_history: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self.flow_events: list[dict[str, Any]] = []
        self.flow_weights: dict[str, float] = {}
        self.flow_oi_prev: dict[str, float] = {}
        self.flow_funding_prev: dict[str, float] = {}
        self.online_overlay: dict[str, Any] = {}
        self.vol_expansion: dict[str, dict[str, dict[str, Any]]] = {}
        # Lightweight full-universe scan tier (sortable columns only) — see
        # app.storage.persist._vol_expansion_payload / app.trading.vol_expansion.rank._universe.
        self.vol_expansion_scan: dict[str, dict[str, dict[str, Any]]] = {}
        self.vol_exp_oi_prev: dict[str, float] = {}
        self.vol_exp_oi_hist: dict[str, list[dict[str, Any]]] = {}
        self.vol_exp_timeline: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self.vol_exp_events: list[dict[str, Any]] = []
        self.symbol_admission: dict[str, dict[str, Any]] = {}
        self.traffic_rollup: dict[str, dict[str, Any]] = {}
        self.live_closed_trades: list[dict[str, Any]] = []
        self.live_account_meta: dict[str, Any] = {}
        from app.trading.paper import empty_book

        self.paper: dict[str, Any] = empty_book()
        self.updated_at: float = 0.0
        self._rev: int = 0

    def put_tickers(self, rows: list[dict[str, Any]]) -> None:
        for row in rows:
            sym = row.get("symbol")
            if sym:
                self.tickers[str(sym)] = row
        self.updated_at = time.time()
        self._rev += 1

    def ticker_list(self) -> list[dict[str, Any]]:
        return list(self.tickers.values())

    def put_kline(self, symbol: str, interval: str, data: dict[str, Any]) -> None:
        self.klines.setdefault(symbol, {})[interval] = data

    def put_depth(self, symbol: str, data: dict[str, Any]) -> None:
        self.depths[symbol] = data

    def put_deals(self, symbol: str, data: list[dict[str, Any]]) -> None:
        self.deals[symbol] = data

    def put_intel(self, rows: list[dict[str, Any]], alerts: list[dict[str, Any]]) -> None:
        self.intel = rows
        # keep last 500 alerts, newest first
        merged = alerts + self.alerts
        seen: set[str] = set()
        uniq: list[dict[str, Any]] = []
        for a in merged:
            key = f"{a.get('symbol')}:{a.get('type')}:{a.get('ts')}"
            if key in seen:
                continue
            seen.add(key)
            uniq.append(a)
        self.alerts = uniq[:500]
        self.updated_at = time.time()
        self._rev += 1

    def rankings(
        self,
        limit: int = 100,
        q: str | None = None,
        regime: str | None = None,
        tag: str | None = None,
        sort: str = "opportunity",
        min_score: float | None = None,
    ) -> list[dict[str, Any]]:
        rows = list(self.intel)
        if q:
            qq = q.upper()
            rows = [r for r in rows if qq in str(r.get("symbol", "")).upper()]
        if regime:
            rows = [r for r in rows if r.get("marketRegime") == regime]
        if tag:
            rows = [r for r in rows if tag in (r.get("tags") or [])]
        key_map = {
            "opportunity": lambda r: (r.get("scores") or {}).get("opportunity") or 0,
            "overall": lambda r: (r.get("scores") or {}).get("overall") or 0,
            "volatility": lambda r: (r.get("scores") or {}).get("volatility") or 0,
            "momentum": lambda r: (r.get("scores") or {}).get("momentum") or 0,
            "volume": lambda r: (r.get("scores") or {}).get("volume") or 0,
            "trend": lambda r: (r.get("scores") or {}).get("trend") or 0,
            "orderFlow": lambda r: (r.get("scores") or {}).get("orderFlow") or 0,
            "funding": lambda r: (r.get("scores") or {}).get("funding") or 0,
            "liquidity": lambda r: (r.get("scores") or {}).get("liquidity") or 0,
            "breakouts": lambda r: (100.0 if "BREAKOUT" in (r.get("tags") or []) else 0.0)
            + ((r.get("scores") or {}).get("opportunity") or 0),
            "anomaly": lambda r: (r.get("scores") or {}).get("anomaly") or 0,
            "change": lambda r: abs(r.get("change24h") or 0),
            "volume24h": lambda r: r.get("volume24h") or 0,
        }
        fn = key_map.get(sort, key_map["opportunity"])
        if min_score is not None:
            rows = [r for r in rows if fn(r) >= min_score]
        rows.sort(key=fn, reverse=True)
        return rows[:limit]

    def symbol(self, symbol: str) -> dict[str, Any] | None:
        for row in self.intel:
            if row.get("symbol") == symbol:
                extra = dict(row)
                extra["ticker"] = self.tickers.get(symbol)
                extra["depth"] = self.depths.get(symbol)
                extra["deals"] = self.deals.get(symbol, [])[:40]
                extra["klines"] = self.klines.get(symbol, {})
                return extra
        t = self.tickers.get(symbol)
        if t:
            return {"symbol": symbol, "ticker": t, "coverage": "ticker-only"}
        return None

    def snapshot(self) -> dict[str, Any]:
        unusual = [r for r in self.intel if (r.get("flags") or {}).get("unusualVol")]
        breakouts = [r for r in self.intel if "BREAKOUT" in (r.get("tags") or [])]
        vol_anom = [r for r in self.intel if "VOLUME_ANOMALY" in (r.get("tags") or [])]
        trending = [r for r in self.intel if "TRENDING_UP" in (r.get("tags") or []) or "TRENDING_DOWN" in (r.get("tags") or [])]
        return {
            "updatedAt": self.updated_at,
            "revision": self._rev,
            "universe": len(self.tickers),
            "scored": len(self.intel),
            "unusualCount": len(unusual),
            "breakoutCount": len(breakouts),
            "volumeAnomalyCount": len(vol_anom),
            "trendingCount": len(trending),
            "alertCount": len(self.alerts),
            "top": self.intel[:10],
            "alerts": self.alerts[:20],
            "signalsActive": len(
                [
                    s
                    for s in self.signals
                    if s.get("status")
                    in (
                        "CREATED",
                        "VALIDATING",
                        "VALID",
                        "VALID_WITH_WARNING",
                        "WAITING_ENTRY",
                        "TRIGGERED",
                        "ACTIVE",
                        "TP1_HIT",
                        "TP2_HIT",
                    )
                ]
            ),
            "paperEquity": (self.paper or {}).get("equity"),
        }


STORE = MemoryStore()


def dumps(obj: Any) -> str:
    return json.dumps(obj, default=str)
