"""AI provider ABC. OpenRouter is OpenAI-compatible. Tests use FakeProvider — no live calls."""

from __future__ import annotations

import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Any

import httpx

from pydantic import BaseModel, ValidationError

from app.ai.budget import estimate_cost
from app.ai.schemas import StructuredResult

log = logging.getLogger("ourbit.ai.provider")


class AiProvider(ABC):
    name = "base"

    @abstractmethod
    async def chat(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        schema: type[BaseModel],
        timeout: float,
        max_tokens: int,
    ) -> StructuredResult:
        ...


class FakeProvider(AiProvider):
    """Deterministic fixtures. Never hits a network."""

    name = "fake"

    def __init__(self, fixtures: dict[str, dict[str, Any]] | None = None, fail_n: int = 0) -> None:
        self.fixtures = fixtures or {}
        self.fail_n = fail_n
        self.calls = 0
        self.by_task: dict[str, int] = {}

    async def chat(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        schema: type[BaseModel],
        timeout: float,
        max_tokens: int,
    ) -> StructuredResult:
        self.calls += 1
        task = ""
        for m in messages:
            if m.get("role") == "system":
                task = (m.get("content") or "").split("|", 1)[0].strip()
                break
        self.by_task[task] = self.by_task.get(task, 0) + 1
        if self.fail_n > 0:
            self.fail_n -= 1
            return StructuredResult(ok=False, error="fake-fail", model=model)
        body = messages[-1].get("content") if messages else "{}"
        try:
            payload = json.loads(body) if isinstance(body, str) and body.startswith("{") else {}
        except json.JSONDecodeError:
            payload = {}
        raw = dict(self.fixtures.get(schema.__name__) or self.fixtures.get(task) or {})
        if schema.__name__ == "MarketAnalysis":
            raw.setdefault("symbol", payload.get("symbol") or "BTC_USDT")
        try:
            parsed = schema.model_validate(raw or _default_for(schema, payload))
        except ValidationError as exc:
            return StructuredResult(ok=False, error=f"schema:{exc.error_count()}", model=model)
        data = parsed.model_dump()
        tin, tout = 80, 120
        return StructuredResult(
            ok=True,
            data=data,
            model=model,
            tokens_in=tin,
            tokens_out=tout,
            cost_usd=estimate_cost(model, tin, tout),
            latency_s=0.001,
        )


def _default_for(schema: type[BaseModel], payload: dict[str, Any]) -> dict[str, Any]:
    name = schema.__name__
    if name == "NewsClassification":
        return {
            "event_type": "OTHER",
            "assets": payload.get("assets") or [],
            "source_quality": "HIGH_QUALITY_MEDIA",
            "relevance": 0.5,
            "entities": [],
            "observed": ["fixture"],
            "inference": [],
            "uncertainty": ["fake-provider"],
        }
    if name == "NewsImpact":
        return {
            "direction": "NEUTRAL",
            "impact": "LOW",
            "confidence": 0.4,
            "time_horizon": "SHORT_TERM",
            "urgency": "LOW",
            "summary": "Fixture news impact.",
            "reason": "fake",
            "observed": ["fixture"],
            "inference": [],
            "uncertainty": [],
        }
    if name == "MarketAnalysis":
        return {
            "symbol": payload.get("symbol") or "BTC_USDT",
            "bias": "NEUTRAL",
            "confidence": 0.5,
            "regime": "RANGE",
            "time_horizon": "INTRADAY",
            "trend": {"primary": "FLAT"},
            "structure": "RANGE",
            "momentum": "NEUTRAL",
            "volume": "NORMAL",
            "risk": "MEDIUM",
            "news": "NEUTRAL",
            "strategy_alignment": "MEDIUM",
            "contradictions": [],
            "key_levels": {},
            "summary": "Fixture market analysis.",
            "recommendation": "NO_TRADE",
            "observed": ["fixture"],
            "inference": [],
            "uncertainty": ["fake-provider"],
        }
    if name == "SignalContextOut":
        return {
            "bias": "BULLISH",
            "confidence": 0.6,
            "alignment": "MEDIUM",
            "recommendation": "WATCH_LONG",
            "contradictions": [],
            "summary": "Fixture signal context.",
            "observed": ["fixture"],
            "inference": [],
            "uncertainty": [],
        }
    if name == "SignalExplanation":
        return {
            "summary": "Fixture explanation.",
            "observed": ["rule conditions matched"],
            "inference": [],
            "uncertainty": [],
        }
    if name == "ResearchAnswer":
        return {
            "answer": "Fixture research answer.",
            "sources": [],
            "observed": [],
            "inference": [],
            "uncertainty": ["fake-provider"],
        }
    return {}


class OpenRouterProvider(AiProvider):
    name = "openrouter"

    def __init__(self, *, api_key: str, base_url: str, proxy: str = "") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.proxy = (proxy or "").strip()

    async def chat(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        schema: type[BaseModel],
        timeout: float,
        max_tokens: int,
    ) -> StructuredResult:
        t0 = time.perf_counter()
        http_async_client = None
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            from langchain_openai import ChatOpenAI
        except ImportError as exc:
            return StructuredResult(ok=False, error=f"langchain-missing:{exc}", model=model)

        try:
            from app.online.exceptions import OnlineDeniedError
            from app.online.gate import authorize, note_response
            from app.online.scope import online_scope

            http_kwargs: dict[str, Any] = {"timeout": timeout, "follow_redirects": True}
            if self.proxy:
                http_kwargs["proxy"] = self.proxy
            http_async_client = httpx.AsyncClient(**http_kwargs)
            with online_scope("ai_openrouter", source="openrouter", data_type="ai", refresh="on_demand"):
                decision = authorize()
                llm_kwargs: dict[str, Any] = {
                    "model": model,
                    "api_key": self.api_key,
                    "base_url": self.base_url,
                    "timeout": timeout,
                    "max_tokens": max_tokens,
                    "temperature": 0,
                    "default_headers": {
                        "HTTP-Referer": "https://ourbit-intel.local",
                        "X-Title": "Ourbit Intelligence",
                    },
                }
                try:
                    llm = ChatOpenAI(**llm_kwargs, http_async_client=http_async_client)
                except TypeError as exc:
                    # Confirmed dormant as of langchain-openai 1.6.0/openai 3.8.0 (verified live:
                    # http_async_client IS accepted, and the exact instance passed here is the
                    # one openai.AsyncOpenAI actually uses internally — checked via object
                    # identity, not inferred from error behavior). Kept as a defensive guard for
                    # a future dependency downgrade/regression: if this branch ever fires while a
                    # proxy is configured, fail loudly rather than silently attempting a direct
                    # connection the user never asked for and may not want (e.g. it would bypass
                    # a required VPN/tunnel). Never silently proceeds without the proxy.
                    if self.proxy:
                        log.warning(
                            "openrouter: installed ChatOpenAI(%s) rejected http_async_client (%s) — "
                            "refusing to silently drop the configured proxy for model=%s",
                            type(exc).__name__,
                            exc,
                            model,
                        )
                        return StructuredResult(
                            ok=False,
                            error=f"proxy_unsupported:{type(exc).__name__}",
                            model=model,
                            latency_s=time.perf_counter() - t0,
                        )
                    llm = ChatOpenAI(**llm_kwargs)
                structured = llm.with_structured_output(schema)
                lc_msgs = []
                for m in messages:
                    role, content = m.get("role"), m.get("content") or ""
                    if role == "system":
                        lc_msgs.append(SystemMessage(content=content))
                    else:
                        lc_msgs.append(HumanMessage(content=content))
                raw = await structured.ainvoke(lc_msgs)
                note_response(decision, 0)
        except OnlineDeniedError as exc:
            return StructuredResult(ok=False, error=f"online_denied:{exc.code}", model=model, latency_s=time.perf_counter() - t0)
        except Exception as exc:
            log.warning("openrouter fail model=%s err=%s", model, type(exc).__name__)
            return StructuredResult(
                ok=False,
                error=type(exc).__name__,
                model=model,
                latency_s=time.perf_counter() - t0,
            )
        finally:
            if http_async_client is not None:
                await http_async_client.aclose()
        if isinstance(raw, BaseModel):
            data = raw.model_dump()
        elif isinstance(raw, dict):
            try:
                data = schema.model_validate(raw).model_dump()
            except ValidationError as exc:
                return StructuredResult(ok=False, error=f"schema:{exc.error_count()}", model=model)
        else:
            return StructuredResult(ok=False, error="unstructured", model=model)
        tin, tout = 200, 300
        usage = getattr(raw, "usage_metadata", None) or {}
        if isinstance(usage, dict):
            tin = int(usage.get("input_tokens") or tin)
            tout = int(usage.get("output_tokens") or tout)
        return StructuredResult(
            ok=True,
            data=data,
            model=model,
            tokens_in=tin,
            tokens_out=tout,
            cost_usd=estimate_cost(model, tin, tout),
            latency_s=time.perf_counter() - t0,
        )
