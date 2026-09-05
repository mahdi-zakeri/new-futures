from __future__ import annotations

import logging
from typing import Any

from app.config import Settings

log = logging.getLogger("ourbit.persist")


def _loads(raw: Any) -> Any:
    if raw is None:
        return None
    import orjson

    if isinstance(raw, str):
        return orjson.loads(raw)
    return orjson.loads(raw)


class Persistence:
    """Redis cache is the cross-process source of truth when ingest runs in the worker."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.redis = None
        self.ch = None
        if settings.memory_store:
            return
        try:
            import redis.asyncio as redis

            self.redis = redis.from_url(settings.redis_url, decode_responses=True)
        except Exception as exc:
            log.warning("redis unavailable: %s", type(exc).__name__)
        if not settings.clickhouse_enabled:
            return
        try:
            import clickhouse_connect

            self.ch = clickhouse_connect.get_client(host=settings.clickhouse_url.replace("http://", "").split(":")[0], port=8123)
        except Exception as exc:
            log.warning("clickhouse unavailable: %s", type(exc).__name__)

    async def cache_intel(self, rows: list[dict[str, Any]], alerts: list[dict[str, Any]] | None = None) -> None:
        if not self.redis:
            return
        try:
            import orjson

            await self.redis.set("intel:universe", orjson.dumps(rows), ex=300)
            if alerts is not None:
                await self.redis.set("intel:alerts", orjson.dumps(alerts[:500]), ex=300)
            await self.redis.publish("intel", "updated")
        except Exception as exc:
            log.debug("redis write skip %s", type(exc).__name__)

    LIVE_CAPITAL_OVERRIDE_KEY = "intel:live_capital_override"

    async def get_live_capital_override(self) -> float | None:
        """User-entered "known starting capital" for the LIVE performance source (see
        engine.py's capital-basis chain, tier 3). Deliberately a dedicated key with NO ttl
        (unlike the `intel:trading` blob's ex=300) — this is user-entered config, not a
        re-derivable cache, so it must not silently revert just because the ingest worker
        stopped refreshing it."""
        if not self.redis:
            return None
        try:
            raw = await self.redis.get(self.LIVE_CAPITAL_OVERRIDE_KEY)
        except Exception as exc:
            log.debug("redis read skip %s", type(exc).__name__)
            return None
        if raw is None:
            return None
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None

    async def set_live_capital_override(self, value: float | None) -> None:
        if not self.redis:
            return
        try:
            if value is None:
                await self.redis.delete(self.LIVE_CAPITAL_OVERRIDE_KEY)
            else:
                await self.redis.set(self.LIVE_CAPITAL_OVERRIDE_KEY, str(float(value)))
        except Exception as exc:
            log.debug("redis write skip %s", type(exc).__name__)

    def _cache_limits(self) -> tuple[int, int]:
        s = self.settings
        return max(50, s.redis_cache_max_signals), max(20, s.redis_cache_max_activity_symbols)

    # Sortable-column subset for the full-universe scan tier — every field rank.SORT_KEYS or
    # its filters read, plus enough identity/state fields for display. No mtfChanges/timeline/
    # OI-history/scoreBreakdown/leverage detail: those stay in the detailed tier only.
    _SCAN_FIELDS = (
        "symbol",
        "timeframe",
        "timestamp",
        "price",
        "change24h",
        "change5m",
        "change15m",
        "change1h",
        "change4h",
        "change24hMtf",
        "avgAbs5m",
        "avgAbs1h",
        "volatilityRatio",
        "volatilityAcceleration",
        "directionalEfficiency",
        "volumeRatio",
        "atrPercentage",
        "oiChange",
        "keyMaTestAtr",
        "keyMaTestRole",
        "compressionWarning",
        "compressionRatio",
        "signalScore",
        "signalState",
        "direction",
        "coverage",
        "dataFreshness",
    )

    def _scan_row(self, row: dict[str, Any]) -> dict[str, Any]:
        from app.trading.vol_expansion.rank import flatten

        flat = flatten(row)
        return {k: flat.get(k) for k in self._SCAN_FIELDS}

    # Same lean-sortable-subset idea as _SCAN_FIELDS, for the /market aggregating endpoint's
    # activity and flow lenses (see app/trading/activity/rank.py and flow/rank.py::_universe).
    _ACTIVITY_SCAN_FIELDS = (
        "symbol",
        "timeframe",
        "activityScore",
        "state",
        "direction",
        "category",
        "movementPct",
        "relativeVolume",
        "volatilityRatio",
        "oiChange",
        "activityAcceleration",
        "activityBreakout",
        "pattern",
        "coverage",
        "highActivityHighRisk",
        "liquidityOk",
        "relativePercentile",
    )
    _FLOW_SCAN_FIELDS = (
        "symbol",
        "timeframe",
        "capitalFlowScore",
        "confidence",
        "flowState",
        "flowBias",
        "relativeVolume",
        "oiChange",
        "leveragePressure",
        "leverageScore",
        "dataQuality",
        "chaseRisk",
        "priceOiHypothesis",
        "coverage",
    )

    def _activity_scan_row(self, row: dict[str, Any]) -> dict[str, Any]:
        return {k: row.get(k) for k in self._ACTIVITY_SCAN_FIELDS}

    def _flow_scan_row(self, row: dict[str, Any]) -> dict[str, Any]:
        return {k: row.get(k) for k in self._FLOW_SCAN_FIELDS}

    def _vol_expansion_payload(self, store: Any) -> dict[str, Any]:
        """Split vol-expansion for Redis into two tiers so the API process (which only ever
        sees what crosses this cache — see funnel/engine.py Stage 1) isn't limited to a
        signalScore-biased subset when the user sorts/filters by a different column:

        - volExpansion: existing detailed blob (mtfChanges, scoreBreakdown, leverage, ...),
          trimmed to the highest-signalScore symbols as before — unchanged shape/semantics,
          for symbol detail pages / heatmap / alerts which don't need full-universe coverage.
        - volExpansionScan: NEW lightweight per-symbol record (see _SCAN_FIELDS) covering the
          FULL universe, so rank_board() can sort/filter by any column over every symbol, not
          just the detailed top-N. See app/trading/vol_expansion/rank.py::_universe().
        """
        max_ve = max(20, self.settings.redis_cache_max_vol_expansion_symbols)
        ve = getattr(store, "vol_expansion", None) or {}

        def _score(item: tuple[str, dict[str, Any]]) -> float:
            per = item[1]
            row = per.get("15m") or next(iter(per.values()), {})
            return float(row.get("signalScore") or 0)

        trimmed = dict(sorted(ve.items(), key=_score, reverse=True)[:max_ve])
        scan = {sym: {tf: self._scan_row(row) for tf, row in per.items()} for sym, per in ve.items()}
        tl = getattr(store, "vol_exp_timeline", None) or {}
        trimmed_tl = {sym: tl[sym] for sym in trimmed if sym in tl}
        oi_hist = getattr(store, "vol_exp_oi_hist", None) or {}
        trimmed_hist = {sym: oi_hist[sym][-40:] for sym in trimmed if sym in oi_hist}
        return {
            "volExpansion": trimmed,
            "volExpansionScan": scan,
            "volExpEvents": list(getattr(store, "vol_exp_events", None) or [])[:80],
            "volExpTimeline": trimmed_tl,
            "volExpOiPrev": {k: v for k, v in (getattr(store, "vol_exp_oi_prev", None) or {}).items() if k in trimmed},
            "volExpOiHist": trimmed_hist,
        }

    def _activity_payload(self, store: Any) -> dict[str, Any]:
        """Same two-tier split as _vol_expansion_payload(), for activity — see that method's
        docstring. detailed tier trimmed by activityScore (was an arbitrary dict-order slice
        before this fix); activityScan carries the full universe for rank_board()/the /market
        endpoint to sort/filter over."""
        _, max_activity = self._cache_limits()
        act = getattr(store, "activity", None) or {}

        def _score(item: tuple[str, dict[str, Any]]) -> float:
            per = item[1]
            row = per.get("15m") or next(iter(per.values()), {})
            return float(row.get("activityScore") or 0)

        trimmed = dict(sorted(act.items(), key=_score, reverse=True)[:max_activity])
        scan = {sym: {tf: self._activity_scan_row(row) for tf, row in per.items()} for sym, per in act.items()}
        return {"activity": trimmed, "activityScan": scan}

    def _flow_payload(self, store: Any) -> dict[str, Any]:
        """Same two-tier split as _vol_expansion_payload(), for flow — see that method's
        docstring. detailed tier trimmed by capitalFlowScore; flowScan carries the full
        universe."""
        _, max_activity = self._cache_limits()
        fl = getattr(store, "flow", None) or {}

        def _score(item: tuple[str, dict[str, Any]]) -> float:
            per = item[1]
            row = per.get("15m") or next(iter(per.values()), {})
            return float(row.get("capitalFlowScore") or 0)

        trimmed = dict(sorted(fl.items(), key=_score, reverse=True)[:max_activity])
        scan = {sym: {tf: self._flow_scan_row(row) for tf, row in per.items()} for sym, per in fl.items()}
        return {"flow": trimmed, "flowScan": scan}

    def _apply_activity_flow_scan(self, store: Any, trading: dict[str, Any]) -> None:
        # Additive tiers — same graceful-missing-key handling as _apply_vol_expansion: absent
        # on a stale/older cached blob is just "no scan data yet," not an error.
        a_scan = trading.get("activityScan")
        if isinstance(a_scan, dict) and a_scan:
            if not hasattr(store, "activity_scan"):
                store.activity_scan = {}
            for sym, per in a_scan.items():
                if isinstance(per, dict):
                    store.activity_scan.setdefault(str(sym), {}).update(per)
        f_scan = trading.get("flowScan")
        if isinstance(f_scan, dict) and f_scan:
            if not hasattr(store, "flow_scan"):
                store.flow_scan = {}
            for sym, per in f_scan.items():
                if isinstance(per, dict):
                    store.flow_scan.setdefault(str(sym), {}).update(per)

    def _apply_vol_expansion(self, store: Any, trading: dict[str, Any]) -> None:
        ve = trading.get("volExpansion")
        if isinstance(ve, dict) and ve:
            if not hasattr(store, "vol_expansion"):
                store.vol_expansion = {}
            store.vol_expansion.update(ve)
        # Additive tier — absent on a stale/older cached blob (pre-this-change, e.g. mid
        # rolling-deploy) or a malformed entry. Either case is just treated as "no scan data
        # for this hydrate," not an error: rank._universe() already falls back to
        # detailed-only coverage when this attribute is empty.
        scan = trading.get("volExpansionScan")
        if isinstance(scan, dict) and scan:
            if not hasattr(store, "vol_expansion_scan"):
                store.vol_expansion_scan = {}
            for sym, per in scan.items():
                if isinstance(per, dict):
                    store.vol_expansion_scan.setdefault(str(sym), {}).update(per)
        if isinstance(trading.get("volExpEvents"), list):
            store.vol_exp_events = trading["volExpEvents"]
        if isinstance(trading.get("volExpTimeline"), dict):
            if not hasattr(store, "vol_exp_timeline"):
                store.vol_exp_timeline = {}
            store.vol_exp_timeline.update(trading["volExpTimeline"])
        if isinstance(trading.get("volExpOiPrev"), dict):
            if not hasattr(store, "vol_exp_oi_prev"):
                store.vol_exp_oi_prev = {}
            store.vol_exp_oi_prev.update(trading["volExpOiPrev"])
        if isinstance(trading.get("volExpOiHist"), dict):
            if not hasattr(store, "vol_exp_oi_hist"):
                store.vol_exp_oi_hist = {}
            for sym, hist in trading["volExpOiHist"].items():
                if isinstance(hist, list):
                    store.vol_exp_oi_hist[sym] = hist

    async def cache_trading(self, store: Any) -> None:
        if not self.redis:
            return
        try:
            import orjson

            max_signals, max_activity = self._cache_limits()
            payload = {
                "signals": list(store.signals)[:max_signals],
                "paper": store.paper,
                "notifications": list(store.notifications)[:50],
                "klineCount": len(store.klines),
                "aiAnalyses": list(store.ai_analyses)[-50:],
                "aiNewsSignals": list(store.ai_news_signals)[-50:],
                "aiNewsArticles": list(store.ai_news_articles)[-100:],
                "aiNewsEvents": list(store.ai_news_events)[-50:],
                "newsSources": dict(store.news_sources or {}),
                "newsStories": list(getattr(store, "news_stories", None) or [])[-50:],
                "newsReactions": list(getattr(store, "news_reactions", None) or [])[-30:],
                "newsMetrics": dict(getattr(store, "news_metrics", None) or {}),
                "aiUsage": store.ai_usage,
                **self._activity_payload(store),
                **self._flow_payload(store),
                "flowEvents": list(getattr(store, "flow_events", None) or [])[:max_activity],
                "symbolAdmission": dict(getattr(store, "symbol_admission", None) or {}),
                "trafficRollup": dict(getattr(store, "traffic_rollup", None) or {}),
                "contracts": dict(getattr(store, "contracts", None) or {}),
                "fundingHistory": {
                    k: list(v)[-800:]
                    for k, v in list((getattr(store, "funding_history", None) or {}).items())[:40]
                },
                **self._vol_expansion_payload(store),
            }
            await self.redis.set("intel:trading", orjson.dumps(payload, default=str), ex=300)
        except Exception as exc:
            log.debug("redis trading skip %s", type(exc).__name__)

    async def hydrate_store(self) -> int:
        if not self.redis:
            return 0
        from app.storage.memory import STORE

        n = 0
        raw = await self.redis.get("intel:universe")
        rows = _loads(raw)
        if isinstance(rows, list) and rows:
            alerts_raw = await self.redis.get("intel:alerts")
            alerts = _loads(alerts_raw)
            if not isinstance(alerts, list):
                alerts = []
            for row in rows:
                if isinstance(row, dict) and row.get("symbol"):
                    STORE.tickers.setdefault(str(row["symbol"]), {"symbol": str(row["symbol"])})
            STORE.put_intel(rows, alerts)
            n = len(rows)
        raw_t = await self.redis.get("intel:trading")
        trading = _loads(raw_t)
        if isinstance(trading, dict):
            if isinstance(trading.get("signals"), list):
                STORE.signals = trading["signals"]
            if isinstance(trading.get("paper"), dict):
                STORE.paper = trading["paper"]
            if isinstance(trading.get("notifications"), list):
                STORE.notifications = trading["notifications"]
            if isinstance(trading.get("aiAnalyses"), list):
                STORE.ai_analyses = trading["aiAnalyses"]
            if isinstance(trading.get("aiNewsSignals"), list):
                STORE.ai_news_signals = trading["aiNewsSignals"]
                STORE.news_signals = STORE.ai_news_signals
            if isinstance(trading.get("aiNewsArticles"), list):
                STORE.ai_news_articles = trading["aiNewsArticles"]
                STORE.news_articles = STORE.ai_news_articles
            if isinstance(trading.get("aiNewsEvents"), list):
                STORE.ai_news_events = trading["aiNewsEvents"]
                STORE.news_events = STORE.ai_news_events
            if isinstance(trading.get("newsSources"), dict):
                STORE.news_sources = trading["newsSources"]
            if isinstance(trading.get("newsStories"), list):
                STORE.news_stories = trading["newsStories"]
            if isinstance(trading.get("newsReactions"), list):
                STORE.news_reactions = trading["newsReactions"]
            if isinstance(trading.get("newsMetrics"), dict):
                STORE.news_metrics = trading["newsMetrics"]
            if isinstance(trading.get("aiUsage"), dict):
                STORE.ai_usage = trading["aiUsage"]
            if isinstance(trading.get("activity"), dict):
                STORE.activity = trading["activity"]
            if isinstance(trading.get("flow"), dict):
                STORE.flow = trading["flow"]
            if isinstance(trading.get("flowEvents"), list):
                STORE.flow_events = trading["flowEvents"]
            if isinstance(trading.get("symbolAdmission"), dict):
                STORE.symbol_admission = trading["symbolAdmission"]
            if isinstance(trading.get("contracts"), dict):
                STORE.contracts.update(trading["contracts"])
            if isinstance(trading.get("fundingHistory"), dict):
                if not getattr(STORE, "funding_history", None):
                    STORE.funding_history = {}
                for sym, rows in trading["fundingHistory"].items():
                    if isinstance(rows, list):
                        STORE.funding_history[str(sym).upper()] = rows
            if isinstance(trading.get("trafficRollup"), dict):
                # Multi-writer field (worker: ingest_* features, api process: api_* features) — merge per
                # key, never blanket-replace, or each side's hydrate would erase the other's local counts.
                STORE.traffic_rollup.update(trading["trafficRollup"])
            self._apply_vol_expansion(STORE, trading)
            self._apply_activity_flow_scan(STORE, trading)
        return n

    def insert_tickers(self, rows: list[dict[str, Any]], ts_ms: int) -> None:
        if not self.ch or not rows:
            return
        try:
            payload = [
                [
                    ts_ms / 1000,
                    r.get("symbol"),
                    float(r.get("lastPrice") or 0),
                    float(r.get("volume24") or 0),
                    float(r.get("amount24") or 0),
                    float(r.get("high24Price") or 0),
                    float(r.get("lower24Price") or 0),
                    float(r.get("riseFallRate") or 0),
                    float(r.get("fundingRate") or 0),
                    float(r.get("holdVol") or 0),
                ]
                for r in rows
            ]
            self.ch.insert(
                "ourbit.ticker_snapshots",
                payload,
                column_names=[
                    "ts",
                    "symbol",
                    "last_price",
                    "volume24",
                    "amount24",
                    "high24",
                    "low24",
                    "change24",
                    "funding",
                    "hold_vol",
                ],
            )
        except Exception as exc:
            log.debug("ch ticker skip %s", type(exc).__name__)
