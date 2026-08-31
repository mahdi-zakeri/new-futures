"""AI side-car runtime. Trading may enqueue or read stamps; it never imports LangChain from here."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from pydantic import BaseModel

from app.ai.budget import Budget
from app.ai.cache import TtlCache, cache_key, context_hash
from app.ai.circuit import CircuitBreaker
from app.ai.context import build as build_context
from app.ai.news import RssProvider, StubNewsProvider
from app.ai.news.pipeline import news_as_of
from app.ai.policy import decide
from app.ai.priority import top_symbols
from app.ai.prompts import system_prompt
from app.ai.provider import AiProvider, FakeProvider, OpenRouterProvider, StructuredResult
from app.ai.queue import AiJob, AiQueue
from app.ai.schemas import StructuredResult as SR
from app.ai.tasks import TASKS, model_for
from app.config import Settings, get_settings
from app.observability import metrics as M
from app.storage.memory import STORE

log = logging.getLogger("ourbit.ai")

_RUNTIME: "AiRuntime | None" = None


def get_runtime() -> "AiRuntime":
    global _RUNTIME
    if _RUNTIME is None:
        _RUNTIME = AiRuntime.from_settings(get_settings())
    return _RUNTIME


def reset_runtime(rt: "AiRuntime | None" = None) -> "AiRuntime":
    global _RUNTIME
    _RUNTIME = rt if rt is not None else AiRuntime.from_settings(get_settings())
    return _RUNTIME


def on_new_signals(sigs: list[dict[str, Any]]) -> None:
    rt = get_runtime()
    if not rt.enabled:
        return
    for s in sigs:
        if s.get("status") in ("CREATED", "CANDIDATE") and s.get("id"):
            rt.enqueue(
                "SIGNAL_CONTEXT",
                symbol=str(s.get("symbol") or ""),
                payload={"signalId": s["id"], "symbol": s.get("symbol")},
            )


def on_market_tick(intel: list[dict[str, Any]], alerts: list[dict[str, Any]] | None = None) -> None:
    rt = get_runtime()
    if not rt.enabled:
        return
    rt.maybe_enqueue_coins(intel, alerts or STORE.alerts)


class AiRuntime:
    def __init__(
        self,
        settings: Settings,
        provider: AiProvider,
        *,
        news: Any | None = None,
    ) -> None:
        self.settings = settings
        self.provider = provider
        self.news_provider = news
        self.circuit = CircuitBreaker()
        self.budget = Budget(settings.max_ai_cost_per_day, settings.max_ai_requests_per_minute)
        self.cache = TtlCache()
        self.queue = AiQueue()
        self.cooldowns: dict[tuple[str, str], float] = {}
        self.stop = False
        self.last_news_poll = 0.0
        self.status = "READY" if self.enabled else "UNAVAILABLE"

    @classmethod
    def from_settings(cls, settings: Settings, provider: AiProvider | None = None) -> "AiRuntime":
        if provider is None:
            if settings.openrouter_api_key:
                provider = OpenRouterProvider(
                    api_key=settings.openrouter_api_key,
                    base_url=settings.openrouter_base_url,
                    proxy=settings.openrouter_proxy,
                )
            else:
                provider = FakeProvider()
        news: Any
        if settings.news_rss_list:
            news = RssProvider(settings.news_rss_list)
        else:
            news = StubNewsProvider([])
        return cls(settings, provider, news=news)

    @property
    def enabled(self) -> bool:
        if not self.settings.ai_enabled:
            return False
        if self.settings.openrouter_api_key:
            return True
        # Injected FakeProvider (tests / local fixtures). Empty OpenRouter key in
        # production stays UNAVAILABLE even if ai_enabled is flipped on.
        return isinstance(self.provider, FakeProvider) and self.settings.app_env == "test"

    def snapshot(self) -> dict[str, Any]:
        M.ai_circuit_open.set(1 if self.circuit.open else 0)
        M.ai_queue_depth.set(self.queue.depth)
        usage = STORE.ai_usage
        return {
            "enabled": self.enabled,
            "status": "UNAVAILABLE" if (self.circuit.open or not self.enabled) else "READY",
            "circuitOpen": self.circuit.open,
            "provider": self.provider.name,
            "proxyConfigured": bool(getattr(self.settings, "openrouter_proxy", "")),
            "spendToday": round(self.budget.spend, 6),
            "budgetUsd": self.settings.max_ai_cost_per_day,
            "rpm": self.settings.max_ai_requests_per_minute,
            "queueDepth": self.queue.depth,
            "dropped": self.queue.dropped,
            "cacheHits": usage.get("cacheHits") or 0,
            "requests": usage.get("requests") or 0,
            "failures": usage.get("failures") or 0,
            "conflictBlocksEntries": self.settings.ai_conflict_blocks_new_entries,
            "models": {
                "fast": self.settings.ai_model_fast,
                "standard": self.settings.ai_model_standard,
                "strong": self.settings.ai_model_strong,
            },
        }

    def enqueue(self, task: str, *, symbol: str = "", payload: dict[str, Any] | None = None, priority: int | None = None) -> str | None:
        spec = TASKS.get(task)
        if not spec:
            return None
        if not self.budget.allow(critical=spec.critical):
            self.queue.dropped += 1
            return None
        key = (task, symbol or "")
        last = self.cooldowns.get(key, 0)
        if spec.cooldown_s and time.time() - last < spec.cooldown_s:
            return None
        job = self.queue.put_nowait(task, symbol=symbol, payload=payload, priority=priority)
        if job:
            self.cooldowns[key] = time.time()
            return job.id
        return None

    def maybe_enqueue_coins(self, intel: list[dict[str, Any]], alerts: list[dict[str, Any]]) -> None:
        ranked = top_symbols(
            intel,
            signals=STORE.signals,
            news=STORE.ai_news_signals,
            alerts=alerts,
            k=self.settings.ai_top_k,
        )
        for sym, _score in ranked:
            self.enqueue("COIN_MARKET_ANALYSIS", symbol=sym, payload={"symbol": sym})

    async def complete(
        self,
        task: str,
        payload: dict[str, Any],
        *,
        symbol: str = "",
        force: bool = False,
    ) -> SR:
        spec = TASKS[task]
        model = model_for(self.settings, spec)
        ctx = payload.get("contextHash") or context_hash(payload)
        ck = cache_key(task=task, symbol=symbol, model=model, prompt_version=spec.prompt_version, ctx=ctx)
        hit = None if force else self.cache.get(ck)
        if hit:
            M.ai_cache_hits.labels(task).inc()
            STORE.ai_usage["cacheHits"] = int(STORE.ai_usage.get("cacheHits") or 0) + 1
            return SR.model_validate({**hit, "cache_hit": True})
        if not self.circuit.allow():
            M.ai_circuit_open.set(1)
            return SR(ok=False, error="circuit-open", model=model, prompt_id=spec.prompt_id, prompt_version=spec.prompt_version)
        if not self.budget.allow(critical=spec.critical):
            return SR(ok=False, error="budget", model=model)
        messages = [
            {"role": "system", "content": system_prompt(spec.prompt_id, spec.prompt_version)},
            {"role": "user", "content": json.dumps(payload, default=str)[:12_000]},
        ]
        result = await self._call(spec.schema, messages, model, spec)
        if not result.ok and spec.retries:
            fallback = self.settings.ai_model_fast
            result = await self._call(spec.schema, messages, fallback, spec)
        result.prompt_id = spec.prompt_id
        result.prompt_version = spec.prompt_version
        self._record(task, model, result)
        if result.ok:
            self.cache.set(ck, result.model_dump(), spec.cache_ttl_s)
            self.circuit.success()
        else:
            self.circuit.failure()
        return result

    async def _call(self, schema: type[BaseModel], messages: list[dict[str, str]], model: str, spec: Any) -> SR:
        t0 = time.perf_counter()
        try:
            raw = await self.provider.chat(
                messages=messages,
                model=model,
                schema=schema,
                timeout=spec.timeout_s,
                max_tokens=spec.max_tokens,
            )
        except Exception as exc:
            return SR(ok=False, error=type(exc).__name__, model=model, latency_s=time.perf_counter() - t0)
        if isinstance(raw, StructuredResult):
            return raw
        return SR.model_validate(raw)

    def _record(self, task: str, model: str, result: SR) -> None:
        M.ai_requests_total.labels(task, model, "ok" if result.ok else "err").inc()
        M.ai_request_latency.labels(task).observe(result.latency_s or 0)
        M.ai_tokens_total.labels(task, "in").inc(result.tokens_in)
        M.ai_tokens_total.labels(task, "out").inc(result.tokens_out)
        if result.cost_usd:
            M.ai_cost_usd.labels(task, model).inc(result.cost_usd)
            self.budget.record(result.cost_usd)
        if not result.ok:
            M.ai_failures_total.labels(task, result.error or "err").inc()
            STORE.ai_usage["failures"] = int(STORE.ai_usage.get("failures") or 0) + 1
        STORE.ai_usage["requests"] = int(STORE.ai_usage.get("requests") or 0) + 1
        STORE.ai_usage["spendUsd"] = round(self.budget.spend, 6)
        STORE.ai_usage["day"] = self.budget.day
        by_t = STORE.ai_usage.setdefault("byTask", {})
        by_t[task] = int(by_t.get(task) or 0) + 1
        by_m = STORE.ai_usage.setdefault("byModel", {})
        by_m[model] = int(by_m.get(model) or 0) + 1
        STORE.ai_requests.append(
            {
                "ts": time.time(),
                "task": task,
                "model": model,
                "ok": result.ok,
                "error": result.error,
                "tokensIn": result.tokens_in,
                "tokensOut": result.tokens_out,
                "costUsd": result.cost_usd,
                "cacheHit": result.cache_hit,
                "promptVersion": result.prompt_version,
                "latencyS": result.latency_s,
            }
        )
        del STORE.ai_requests[:-400]

    def store_analysis(self, *, symbol: str, task: str, data: dict[str, Any], as_of_ts: float | None = None) -> dict[str, Any]:
        row = {
            "id": f"an_{symbol}_{task}_{int(time.time() * 1000)}",
            "symbol": symbol,
            "task": task,
            "asOfTs": as_of_ts if as_of_ts is not None else time.time(),
            "schemaVersion": "1",
            "data": data,
            "expiresAt": time.time() + 3600,
        }
        STORE.ai_analyses.append(row)
        del STORE.ai_analyses[:-400]
        return row

    def context_for(self, symbol: str, signal: dict[str, Any] | None = None, as_of_ts: float | None = None) -> dict[str, Any]:
        intel = next((r for r in STORE.intel if r.get("symbol") == symbol), None) or STORE.symbol(symbol) or {}
        news = news_as_of(
            [n for n in STORE.ai_news_signals if symbol in (n.get("assets") or []) or n.get("symbol") == symbol],
            as_of_ts,
        )
        btc = next((r for r in STORE.intel if r.get("symbol") == "BTC_USDT"), None)
        return build_context(
            symbol=symbol,
            intel=intel,
            klines=STORE.klines.get(symbol) or {},
            depth=STORE.depths.get(symbol),
            features=None,
            signal=signal,
            news=news,
            btc=btc,
            as_of_ts=as_of_ts,
        )

    async def analyze_coin(self, symbol: str, force: bool = False) -> dict[str, Any]:
        ctx = self.context_for(symbol)
        res = await self.complete("COIN_MARKET_ANALYSIS", {**ctx, "symbol": symbol}, symbol=symbol, force=force)
        if not res.ok:
            return {"ok": False, "error": res.error, "status": "UNAVAILABLE"}
        row = self.store_analysis(symbol=symbol, task="COIN_MARKET_ANALYSIS", data=res.data)
        return {"ok": True, "analysis": row}

    async def analyze_chart(self, symbol: str, timeframe: str = "15m") -> dict[str, Any]:
        ctx = self.context_for(symbol)
        ctx["timeframe"] = timeframe
        res = await self.complete("CHART_STRUCTURED", {**ctx, "symbol": symbol, "timeframe": timeframe}, symbol=symbol)
        if not res.ok:
            return {"ok": False, "error": res.error}
        row = self.store_analysis(symbol=symbol, task="CHART_STRUCTURED", data=res.data)
        return {"ok": True, "analysis": row}

    async def explain_signal(self, signal: dict[str, Any]) -> dict[str, Any]:
        ctx = self.context_for(str(signal.get("symbol") or ""), signal)
        res = await self.complete("SIGNAL_EXPLAIN", ctx, symbol=str(signal.get("symbol") or ""))
        if not res.ok:
            return {"ok": False, "error": res.error}
        return {"ok": True, "explanation": res.data}

    async def research(self, question: str, symbol: str | None = None) -> dict[str, Any]:
        from app.ai.tools import analyses_for, intel_snapshot, news_for

        payload = {
            "question": question,
            "symbol": symbol,
            "intel": intel_snapshot(symbol) if symbol else {},
            "news": news_for(symbol),
            "analyses": analyses_for(symbol) if symbol else [],
        }
        res = await self.complete("RESEARCH_QA", payload, symbol=symbol or "")
        if not res.ok:
            return {"ok": False, "error": res.error}
        return {"ok": True, "research": res.data}

    async def stamp_signal(self, signal: dict[str, Any]) -> dict[str, Any]:
        symbol = str(signal.get("symbol") or "")
        ctx = self.context_for(symbol, signal)
        res = await self.complete("SIGNAL_CONTEXT", ctx, symbol=symbol)
        news_row = next(
            (n for n in news_as_of(STORE.ai_news_signals, None) if symbol in (n.get("assets") or []) or n.get("symbol") == symbol),
            None,
        )
        error = None if res.ok else (res.error or "unavailable")
        data = res.data if res.ok else {}
        stamp = decide(
            rule_pass=str(signal.get("status") or "") in ("CREATED", "CANDIDATE", "VALIDATING", "VALID", "WAITING_ENTRY"),
            direction=str(signal.get("direction") or ""),
            ai_bias=data.get("bias"),
            ai_confidence=float(data.get("confidence") or 0),
            news_direction=(news_row or {}).get("direction"),
            news_impact=(news_row or {}).get("impactNow") or (news_row or {}).get("impact"),
            news_confidence=float((news_row or {}).get("confidence") or 0),
            error=error,
        )
        ai_ctx = {
            **stamp,
            "bias": data.get("bias") or "NEUTRAL",
            "summary": data.get("summary") or "",
            "contradictions": data.get("contradictions") or [],
            "recommendation": data.get("recommendation") or "NO_TRADE",
            "alignment": data.get("alignment"),
            "observed": data.get("observed") or [],
            "inference": data.get("inference") or [],
            "uncertainty": data.get("uncertainty") or [],
            "ruleScore": signal.get("confidenceScore"),
            "model": res.model,
            "promptVersion": res.prompt_version,
            "analyzedAt": time.time(),
            "blocksEntry": stamp["status"] == "CONFLICT" and self.settings.ai_conflict_blocks_new_entries,
        }
        signal["aiContext"] = ai_ctx
        trace = {
            "id": f"tr_{signal.get('id')}_{int(time.time() * 1000)}",
            "signalId": signal.get("id"),
            "symbol": symbol,
            "rule": {
                "status": signal.get("status"),
                "direction": signal.get("direction"),
                "ruleScore": signal.get("confidenceScore"),
                "reasons": signal.get("reasons"),
            },
            "ai": data,
            "news": news_row,
            "policy": stamp,
            "asOfTs": time.time(),
        }
        STORE.ai_traces.append(trace)
        del STORE.ai_traces[:-400]
        return ai_ctx

    async def ingest_news(self, articles: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        from app.news.engine import process_articles

        rows = articles if articles is not None else await self.news_provider.fetch()
        return process_articles(STORE, rows)

    async def handle_job(self, job: AiJob) -> None:
        try:
            if job.task == "SIGNAL_CONTEXT":
                sid = (job.payload or {}).get("signalId")
                sig = next((s for s in STORE.signals if s.get("id") == sid), None)
                if sig:
                    await self.stamp_signal(sig)
            elif job.task in ("COIN_MARKET_ANALYSIS",):
                await self.analyze_coin(job.symbol or str((job.payload or {}).get("symbol") or ""))
            elif job.task == "CHART_STRUCTURED":
                await self.analyze_chart(job.symbol, str((job.payload or {}).get("timeframe") or "15m"))
            elif job.task in ("NEWS_CLASSIFICATION", "NEWS_IMPACT", "NEWS_EVENT_CLUSTER"):
                await self.ingest_news()
            elif job.task == "SIGNAL_EXPLAIN":
                sid = (job.payload or {}).get("signalId")
                sig = next((s for s in STORE.signals if s.get("id") == sid), None)
                if sig:
                    await self.explain_signal(sig)
            elif job.task == "RESEARCH_QA":
                await self.research(str((job.payload or {}).get("question") or ""), job.symbol or None)
        except Exception:
            log.exception("ai job failed task=%s", job.task)

    async def run_worker(self) -> None:
        self.stop = False
        while not self.stop:
            try:
                job = await asyncio_wait_job(self.queue, 2.0)
                if job:
                    await self.handle_job(job)
                    self.queue.task_done()
            except Exception:
                log.exception("ai worker loop")
                await _sleep(1.0)


async def asyncio_wait_job(queue: AiQueue, timeout: float) -> AiJob | None:
    import asyncio

    try:
        return await asyncio.wait_for(queue.get(), timeout=timeout)
    except TimeoutError:
        return None


async def _sleep(s: float) -> None:
    import asyncio

    await asyncio.sleep(s)
