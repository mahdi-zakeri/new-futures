from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from app.analytics.alerts import emit_alerts
from app.analytics.engine import (
    Klines,
    deal_features,
    depth_features,
    intel_to_dict,
    score_universe,
)
from app.config import Settings
from app.observability.metrics import (
    alerts_total,
    feature_calculation_latency,
    mark_event,
    mark_sync,
    market_event_latency,
    market_events_total,
)
from app.ourbit.rest import OurbitClient, OurbitHttpError
from app.storage.memory import STORE
from app.storage.persist import Persistence

log = logging.getLogger("ourbit.worker")


def _as_list(data: Any) -> list[dict[str, Any]]:
    if data is None:
        return []
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict) and data.get("symbol"):
        return [data]
    return []


class IngestWorker:
    def __init__(self, settings: Settings, client: OurbitClient):
        self.settings = settings
        self.client = client
        self.persist = Persistence(settings)
        self._stop = asyncio.Event()
        self._last_kline = 0.0
        self._last_micro = 0.0
        self._last_news = 0.0
        self._last_leverage = 0.0
        self._last_leverage_attempt = 0.0
        self._last_funding = 0.0
        self._last_funding_attempt = 0.0

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        log.info("ingest worker start rest=%s", self.settings.ourbit_contract_rest_url)
        while not self._stop.is_set():
            try:
                await self.cycle()
            except OurbitHttpError as exc:
                delay = 15.0 if exc.status == 429 else 5.0
                log.warning("ingest error status=%s pause=%.0fs", exc.status, delay)
                await asyncio.sleep(delay)
            except Exception:
                log.exception("ingest cycle failed")
                await asyncio.sleep(5.0)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.settings.ticker_poll_seconds)
            except asyncio.TimeoutError:
                pass

    async def cycle(self) -> None:
        from app.online.exceptions import OnlineDeniedError
        from app.online.policy import filter_symbols, restricted_universe
        from app.online.scope import online_scope

        t0 = time.time()
        tickers: list[dict[str, Any]] = []
        try:
            with online_scope("ingest_tickers", data_type="ticker", refresh="interval"):
                wanted = restricted_universe()
                if wanted:
                    async def one_t(sym: str) -> None:
                        try:
                            with online_scope("ingest_tickers", data_type="ticker", symbol=sym, refresh="interval"):
                                row = await self.client.ticker(sym)
                            tickers.extend(_as_list(row))
                        except OnlineDeniedError:
                            log.info("ticker denied %s", sym)
                        except Exception as exc:
                            log.debug("ticker skip %s %s", sym, exc)

                    await asyncio.gather(*[one_t(s) for s in wanted])
                else:
                    raw = await self.client.ticker()
                    rows = _as_list(raw)
                    allow = set(filter_symbols([str(r.get("symbol") or "") for r in rows if r.get("symbol")]))
                    tickers.extend([r for r in rows if str(r.get("symbol") or "").upper() in allow])
        except OnlineDeniedError as exc:
            log.info("ticker ingest skipped (%s)", exc.code)
        if tickers:
            STORE.put_tickers(tickers)
            mark_event()
            market_events_total.labels("ticker").inc(len(tickers))
            self.persist.insert_tickers(tickers, int(t0 * 1000))

        now = time.time()
        with feature_calculation_latency.time():
            intel_rows = score_universe(
                STORE.ticker_list(),
                klines={
                    sym: {iv: Klines.from_api(iv, payload) for iv, payload in ivs.items()}
                    for sym, ivs in STORE.klines.items()
                },
                depths={s: depth_features(b) for s, b in STORE.depths.items()},
                flows={s: deal_features(d) for s, d in STORE.deals.items()},
                weights=STORE.scoring_weights or None,
            )
        payload = [intel_to_dict(x) for x in intel_rows]
        if self.settings.symbol_admission_gate_enabled:
            self._update_symbol_admission(payload, now)
        alerts = emit_alerts(payload, int(now * 1000))
        for a in alerts:
            alerts_total.labels(a.get("type") or "unknown").inc()
        STORE.put_intel(payload, alerts)
        mark_sync()
        await self.persist.cache_intel(payload, STORE.alerts)
        await self._trading_overlay(payload)
        market_event_latency.observe(time.time() - t0)

        try:
            from app.trading.vol_expansion.engine import refresh_vol_expansion

            syms = [
                str(r["symbol"])
                for r in payload[: min(25, self.settings.kline_top_n)]
                if r.get("symbol") and r["symbol"] in STORE.klines
            ]
            if syms:
                refresh_vol_expansion(STORE, symbols=syms, timeframes=("15m", "5m"))
                await self.persist.cache_trading(STORE)
        except Exception:
            log.debug("vol expansion ticker refresh skipped", exc_info=True)

        if now - self._last_kline >= self.settings.kline_enrich_seconds:
            await self.enrich_klines(payload)
            self._last_kline = now
            await self._trading_overlay(payload)
        if now - self._last_micro >= self.settings.ingest_micro_seconds:
            await self.enrich_micro(payload)
            self._last_micro = now
        if (
            self.settings.news_enabled
            and self.settings.news_rss_list
            and now - self._last_news >= max(30.0, float(self.settings.news_poll_seconds or 300))
        ):
            await self.enrich_news()
            self._last_news = now
        await self.enrich_contracts(now)
        await self.enrich_funding(now, payload)

    async def _trading_overlay(self, payload: list[dict[str, Any]]) -> None:
        try:
            from app.observability.metrics import (
                LAST_EVENT_TS,
                paper_pnl,
                paper_positions,
                session_open,
                session_overlap_active,
                session_signals,
                signals_triggered,
            )
            from app.trading.lifecycle_run import advance_store
            from app.trading.pipeline import evaluate_universe
            from app.trading.risk import RiskConfig
            from app.trading.sessions import OVERLAP_PAIRS, SESSION_WINDOWS, active_sessions

            evaluate_universe(STORE, RiskConfig(), top_n=min(40, self.settings.kline_top_n))
            marks = {str(r.get("symbol")): float(r.get("last") or 0) for r in payload if r.get("symbol")}
            age = (time.time() - LAST_EVENT_TS) if LAST_EVENT_TS else None
            emitted = advance_store(STORE, marks, age, sequence=STORE._rev)
            n_trig = sum(1 for x in emitted if x == "EntryTriggered")
            if n_trig:
                signals_triggered.inc(n_trig)
            paper_positions.set(STORE.paper.get("openCount") or 0)
            paper_pnl.set(float(STORE.paper.get("equity") or 0) - 10_000)
            cur = active_sessions()
            for name in SESSION_WINDOWS:
                session_open.labels(name).set(1 if name in cur else 0)
            for name in OVERLAP_PAIRS:
                session_overlap_active.labels(name).set(1 if name in cur else 0)
            for name in list(SESSION_WINDOWS) + list(OVERLAP_PAIRS):
                session_signals.labels(name).set(sum(1 for s in STORE.signals if name in (s.get("sessions") or [])))
            await self.persist.cache_trading(STORE)
            try:
                from app.ai.runtime import on_market_tick

                on_market_tick(payload, STORE.alerts)
            except Exception:
                log.debug("ai tick skipped")
        except Exception:
            log.exception("trading overlay failed")

    def _update_symbol_admission(self, ranked: list[dict[str, Any]], now: float) -> None:
        from app.online.policy import restricted_universe
        from app.workers.admission import AdmissionState, evaluate_admission

        restricted = set(restricted_universe() or [])
        rank_set = {r["symbol"] for r in ranked[: self.settings.kline_top_n] if r.get("symbol")}
        state = STORE.symbol_admission
        seen: set[str] = set()
        for r in ranked:
            sym = r.get("symbol")
            if not sym:
                continue
            seen.add(sym)
            raw = state.get(sym)
            prior = AdmissionState(raw["tier"], raw["reason"], raw.get("belowExitSince")) if raw else None
            result = evaluate_admission(
                in_rank_set=sym in rank_set,
                unusual_vol=bool((r.get("flags") or {}).get("unusualVol")),
                restricted=sym in restricted,
                amount_24h=float(r.get("amount24h") or 0.0),
                now=now,
                prior=prior,
                entry_threshold=self.settings.symbol_admission_volume_entry_usd,
                exit_threshold=self.settings.symbol_admission_volume_exit_usd,
                dwell_seconds=self.settings.symbol_admission_dwell_seconds,
            )
            state[sym] = {
                "tier": result.tier,
                "reason": result.reason,
                "belowExitSince": result.below_exit_since,
            }
        for sym in list(state.keys()):
            if sym not in seen:
                del state[sym]

    def _admission_gate_symbols(self) -> set[str]:
        return {sym for sym, st in STORE.symbol_admission.items() if st.get("tier") == 1}

    async def enrich_klines(self, ranked: list[dict[str, Any]]) -> None:
        from app.online.exceptions import OnlineDeniedError
        from app.online.policy import filter_symbols, restricted_universe
        from app.online.scope import online_scope

        wanted = {r["symbol"] for r in ranked[: self.settings.kline_top_n]}
        wanted.update(r["symbol"] for r in ranked if (r.get("flags") or {}).get("unusualVol"))
        if self.settings.symbol_admission_gate_enabled:
            wanted.update(self._admission_gate_symbols())
        extra = restricted_universe()
        if extra:
            wanted = set(extra)
        else:
            wanted = set(filter_symbols(list(wanted)))
        intervals = self.settings.ingest_kline_interval_list or ["Min5", "Min15", "Min60", "Day1"]
        sem = asyncio.Semaphore(max(1, self.settings.ingest_kline_concurrency))
        ve_cache_at = 0.0

        async def one(sym: str, iv: str) -> None:
            nonlocal ve_cache_at
            async with sem:
                try:
                    with online_scope("ingest_klines", data_type="candles", symbol=sym, timeframe=iv, refresh="interval"):
                        data = await self.client.kline(sym, iv)
                    if isinstance(data, dict):
                        STORE.put_kline(sym, iv, data)
                        if iv == "Min15":
                            try:
                                from app.trading.vol_expansion.engine import refresh_vol_expansion

                                refresh_vol_expansion(STORE, symbols=[sym], timeframes=("15m", "5m", "1h"))
                                now_ve = time.time()
                                if now_ve - ve_cache_at >= 1.5:
                                    await self.persist.cache_trading(STORE)
                                    ve_cache_at = now_ve
                            except Exception:
                                log.debug("vol expansion incremental skip %s", sym, exc_info=True)
                except OnlineDeniedError:
                    log.debug("kline denied %s %s", sym, iv)
                except Exception as exc:
                    log.debug("kline skip %s %s %s", sym, iv, exc)

        await asyncio.gather(*[one(s, iv) for s in sorted(wanted) for iv in intervals])
        await self.persist.cache_trading(STORE)
        watch = {s for xs in STORE.watchlists.values() for s in xs}
        watch = set(filter_symbols(list(watch))) if watch else set()
        if watch:
            await asyncio.gather(*[one(s, "Min1") for s in sorted(watch)])
        try:
            from app.trading.activity.engine import refresh_activity, sync_weight_zsets
            from app.trading.activity.events import events_from_rows, store_events

            updated = refresh_activity(STORE)
            ev = events_from_rows(updated, int(time.time() * 1000))
            store_events(STORE, ev)
            if ev:
                STORE.alerts = (ev + STORE.alerts)[:500]
            await sync_weight_zsets(self.persist.redis, updated)
        except Exception:
            log.debug("activity refresh skipped", exc_info=True)
        try:
            from app.observability.metrics import (
                flow_calculation_latency,
                flow_events_total,
                flow_symbols_processed,
            )
            from app.trading.flow.engine import refresh_flow
            from app.trading.flow.events import events_from_rows as flow_events_from_rows
            from app.trading.flow.events import store_events as store_flow_events

            t0 = time.perf_counter()
            flow_rows = refresh_flow(STORE)
            flow_calculation_latency.observe(time.perf_counter() - t0)
            flow_symbols_processed.set(len({r.get("symbol") for r in flow_rows}))
            fev = flow_events_from_rows(flow_rows, int(time.time() * 1000))
            store_flow_events(STORE, fev)
            for a in fev:
                flow_events_total.labels(kind=str(a.get("kind") or "FLOW")).inc()
            if fev:
                STORE.alerts = (fev + STORE.alerts)[:500]
        except Exception:
            log.debug("flow refresh skipped", exc_info=True)
        try:
            from app.trading.vol_expansion.engine import refresh_vol_expansion

            ve = refresh_vol_expansion(STORE)
            if ve:
                log.debug("vol expansion refreshed n=%s", len(ve))
        except Exception:
            log.debug("vol expansion refresh skipped", exc_info=True)

    async def enrich_micro(self, ranked: list[dict[str, Any]]) -> None:
        from app.online.exceptions import OnlineDeniedError
        from app.online.policy import filter_symbols, restricted_universe
        from app.online.scope import online_scope

        extra = restricted_universe()
        if extra:
            top = extra[: self.settings.depth_top_n]
        else:
            base = {r["symbol"] for r in ranked[: self.settings.depth_top_n]}
            if self.settings.symbol_admission_gate_enabled:
                base.update(r["symbol"] for r in ranked if (r.get("flags") or {}).get("unusualVol"))
                base.update(self._admission_gate_symbols())
            top = list(base)
        top = filter_symbols(top)
        sem = asyncio.Semaphore(max(1, self.settings.ingest_micro_concurrency))

        async def one(sym: str) -> None:
            async with sem:
                try:
                    with online_scope("ingest_orderbook", data_type="orderbook", symbol=sym, refresh="interval"):
                        book = await self.client.depth(sym, limit=20)
                    if isinstance(book, dict):
                        STORE.put_depth(sym, book)
                except OnlineDeniedError:
                    log.debug("depth denied %s", sym)
                except Exception as exc:
                    log.debug("micro skip %s %s", sym, exc)
                try:
                    with online_scope("ingest_trades", data_type="trades", symbol=sym, refresh="interval"):
                        deals = await self.client.deals(sym, limit=50)
                    if isinstance(deals, list):
                        STORE.put_deals(sym, deals)
                except OnlineDeniedError:
                    log.debug("deals denied %s", sym)
                except Exception as exc:
                    log.debug("micro skip %s %s", sym, exc)

        await asyncio.gather(*[one(s) for s in top])

    async def enrich_news(self) -> None:
        from app.online.exceptions import OnlineDeniedError
        from app.online.scope import online_scope

        try:
            from app.news.engine import poll_sources
            from app.observability.metrics import (
                news_articles_ingested,
                news_fetch_failure,
                news_fetch_success,
                news_signals_generated,
                news_sources_healthy,
                news_sources_total,
            )

            with online_scope("ingest_news", source="rss", data_type="news", refresh="interval"):
                m = await poll_sources(STORE, rss_urls=self.settings.news_rss_list)
            news_fetch_success.inc(int(m.get("cycle_success") or 0))
            news_fetch_failure.inc(int(m.get("cycle_failure") or 0))
            news_articles_ingested.set(int(m.get("articles_ingested") or 0))
            news_signals_generated.set(int(m.get("signals_generated") or 0))
            news_sources_total.set(int(m.get("rss_sources_total") or 0))
            news_sources_healthy.set(int(m.get("rss_sources_healthy") or 0))
            await self.persist.cache_trading(STORE)
        except OnlineDeniedError as exc:
            log.info("news ingest skipped (%s)", exc.code)
        except Exception:
            log.debug("news poll skipped", exc_info=True)

    async def enrich_contracts(self, now: float) -> None:
        """Refresh min/max leverage into STORE.contracts. Out-of-band from scoring."""
        from app.online.exceptions import OnlineDeniedError
        from app.online.scope import online_scope
        from app.trading.vol_expansion.leverage import apply_contract_leverage

        interval = max(1.0, float(self.settings.vol_expansion_leverage_refresh_hours)) * 3600.0
        has_cache = bool(STORE.contracts)
        due = (now - self._last_leverage) >= interval
        if has_cache and not due:
            return
        if self._last_leverage_attempt > 0 and (now - self._last_leverage_attempt) < 60.0:
            return
        self._last_leverage_attempt = now
        try:
            with online_scope("ingest_contracts", data_type="contracts", refresh="interval"):
                raw = await self.client.contract_detail()
            apply_contract_leverage(STORE, raw, settings=self.settings, now=now)
            from app.trading.contract_specs import merge_contract_specs

            merge_contract_specs(STORE, raw)
            self._last_leverage = now
            await self.persist.cache_trading(STORE)
        except OnlineDeniedError as exc:
            log.info("contract leverage ingest skipped (%s)", exc.code)
        except Exception:
            log.warning("contract leverage ingest failed; keeping prior STORE.contracts", exc_info=True)

    async def enrich_funding(self, now: float, ranked: list[dict[str, Any]]) -> None:
        """Refresh perpetual funding history for top symbols. Out-of-band from the backtest loop."""
        from app.online.exceptions import OnlineDeniedError
        from app.online.scope import online_scope
        from app.trading.backtest_sim import apply_funding_history
        from app.trading.funding_ingest import pull_funding_history

        interval = max(60.0, float(self.settings.funding_history_refresh_seconds))
        has_cache = bool(getattr(STORE, "funding_history", None))
        due = (now - self._last_funding) >= interval
        if has_cache and not due:
            return
        if self._last_funding_attempt > 0 and (now - self._last_funding_attempt) < 60.0:
            return
        self._last_funding_attempt = now
        symbols: list[str] = []
        seen: set[str] = set()
        for row in ranked:
            sym = str(row.get("symbol") or "").upper()
            if not sym or sym in seen:
                continue
            seen.add(sym)
            symbols.append(sym)
            if len(symbols) >= min(int(self.settings.kline_top_n), 50):
                break
        if not symbols:
            return
        pages = max(1, int(self.settings.funding_history_max_pages))
        try:
            for sym in symbols:
                try:
                    with online_scope("ingest_funding", data_type="funding", symbol=sym, refresh="interval"):
                        raw = await pull_funding_history(self.client, sym, pages=pages)
                    apply_funding_history(STORE, sym, raw)
                except OnlineDeniedError:
                    log.info("funding history denied %s", sym)
                except Exception:
                    log.debug("funding history skip %s", sym, exc_info=True)
            self._last_funding = now
            await self.persist.cache_trading(STORE)
        except Exception:
            log.warning("funding history ingest failed; keeping prior STORE.funding_history", exc_info=True)
