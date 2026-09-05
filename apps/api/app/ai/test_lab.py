"""Ad-hoc OpenRouter connectivity + task testing — a diagnostic surface deliberately separate
from the production /api/v1/ai/analyze/* pipeline (app/ai/runtime.py::AiRuntime). Never gated by
settings.ai_enabled, never goes through get_runtime()/AiRuntime.enabled/Budget/CircuitBreaker,
and never reads a cached provider — every call in app/api/ai.py builds a fresh OpenRouterProvider
from exactly the api key/base url/proxy the caller submitted for that one request.

Never persist, log, or echo a submitted api key in full — see mask_key() usage at the call site
(app/api/ai.py) and record_test_usage() below, neither of which ever touches the raw key.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.ai.context import build as build_context
from app.ai.schemas import StructuredResult
from app.observability import metrics as M
from app.storage.memory import STORE

log = logging.getLogger("ourbit.ai.test_lab")


class RawTextOut(BaseModel):
    """Trivial one-field schema for "raw prompt" mode — chat() requires a Pydantic schema for
    with_structured_output; this exists only for this diagnostic path and is never added to
    app/ai/schemas.py's real task schemas."""

    text: str = Field(description="Your complete answer as plain text.")


RAW_MODE_SYSTEM_PROMPT = "You are answering a connectivity/diagnostic test. Respond with your complete answer in the `text` field."

_FIXTURE_MARKER = "synthetic fixture — no live news feed behind this test payload"

_SIGNAL_FIXTURE = {
    "id": "test-fixture-signal",
    "symbol": "BTC_USDT",
    "direction": "LONG",
    "setup": "trend_continuation",
    "status": "CANDIDATE",
    "entry": 65000.0,
    "stopLoss": 64000.0,
    "takeProfit": 67000.0,
}

_NEWS_FIXTURE = {
    "id": "test-fixture-article",
    "title": "Example exchange announces upgraded settlement infrastructure",
    "body": "A hypothetical article body used only to exercise the AI test lab — not a real news item.",
    "source": "test-fixture",
    "assets": ["BTC_USDT"],
    "publishedAt": None,
    "__fixture__": _FIXTURE_MARKER,
}


def _default_payloads() -> dict[str, dict[str, Any]]:
    """Built once at import time. build_context() is pure/network-free and tolerates None/empty
    inputs for everything except symbol, so this needs no live STORE data or Ourbit calls."""
    market_ctx = build_context(
        symbol="BTC_USDT", intel=None, klines=None, depth=None, features=None, signal=None, news=None, btc=None
    )
    signal_ctx = build_context(
        symbol="BTC_USDT", intel=None, klines=None, depth=None, features=None, signal=_SIGNAL_FIXTURE, news=None, btc=None
    )
    return {
        "NEWS_CLASSIFICATION": dict(_NEWS_FIXTURE),
        "NEWS_IMPACT": dict(_NEWS_FIXTURE),
        "NEWS_EVENT_CLUSTER": {"articles": [dict(_NEWS_FIXTURE)], "__fixture__": _FIXTURE_MARKER},
        "COIN_MARKET_ANALYSIS": {**market_ctx, "symbol": "BTC_USDT"},
        "CHART_STRUCTURED": {**market_ctx, "symbol": "BTC_USDT", "timeframe": "15m"},
        "SIGNAL_CONTEXT": signal_ctx,
        "SIGNAL_EXPLAIN": signal_ctx,
        "RESEARCH_QA": {
            "question": "What is the current market regime for BTC_USDT?",
            "symbol": "BTC_USDT",
            "intel": {},
            "news": [],
            "analyses": [],
            "__fixture__": _FIXTURE_MARKER,
        },
    }


DEFAULT_PAYLOADS: dict[str, dict[str, Any]] = _default_payloads()


def _connect_error_detail(exc: Exception, *, proxy_configured: bool) -> dict[str, str]:
    """httpx's own exception hierarchy is granular enough at the connect stage to tell timeout
    apart from refused/unreachable — but it can't tell us whether a refused/unreachable failure
    happened talking to the proxy vs talking to openrouter.ai past the proxy, since both look
    identical from here (a ConnectError either way). When a proxy IS configured, any connect-
    stage failure is reported as proxy_failed (the far more likely culprit in practice — see
    OpenRouterProvider.chat()'s own investigation-derived comment) rather than a generic
    connection_failed, so the caller's very first instinct is "check the proxy", not "check DNS"."""
    kind = type(exc).__name__
    if isinstance(exc, httpx.ProxyError):
        return {"category": "proxy_failed", "explanation": f"The configured proxy refused or reset the connection ({kind})."}
    if isinstance(exc, (httpx.ConnectTimeout, httpx.PoolTimeout)):
        category = "proxy_failed" if proxy_configured else "timeout"
        where = "the configured proxy" if proxy_configured else "openrouter.ai"
        return {"category": category, "explanation": f"Timed out connecting to {where} ({kind})."}
    if isinstance(exc, httpx.ConnectError):
        category = "proxy_failed" if proxy_configured else "connection_failed"
        where = "the configured proxy" if proxy_configured else "openrouter.ai directly"
        return {"category": category, "explanation": f"Could not establish a connection to {where} ({kind})."}
    if isinstance(exc, httpx.TimeoutException):
        return {"category": "timeout", "explanation": f"The request timed out ({kind})."}
    return {"category": "unknown", "explanation": f"{kind}: {str(exc)[:300]}"}


async def health_check(*, api_key: str, base_url: str, proxy: str = "", timeout: float = 10.0) -> dict[str, Any]:
    """Raw, LangChain-independent connectivity check — a bare httpx GET to OpenRouter's real
    `GET {base_url}/key` with Bearer auth, no ChatOpenAI/schema/model involved at all. This is a
    genuine independent bisection point from OpenRouterProvider.chat()'s LangChain-wrapped path:
    if this succeeds but chat() still fails, the problem is specific to the LangChain wrapping;
    if this ALSO fails, the problem is real network/auth/proxy reachability, not LangChain.

    Never logs or persists `api_key` — it is only ever placed in the outgoing Authorization
    header, exactly like OpenRouterProvider.chat()'s existing handling of the same value.
    """
    url = f"{base_url.rstrip('/')}/key"
    client_kwargs: dict[str, Any] = {"timeout": timeout, "follow_redirects": True}
    if proxy:
        client_kwargs["proxy"] = proxy
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(**client_kwargs) as client:
            r = await client.get(url, headers={"Authorization": f"Bearer {api_key}"})
    except Exception as exc:
        log.warning("ai test-lab health check failed: %s", type(exc).__name__)
        return {
            "reachable": False,
            "authValid": False,
            "creditsRemaining": None,
            "errorDetail": _connect_error_detail(exc, proxy_configured=bool(proxy)),
            "latencyS": round(time.perf_counter() - t0, 4),
        }
    latency = round(time.perf_counter() - t0, 4)
    if r.status_code == 200:
        try:
            data = (r.json() or {}).get("data") or {}
        except ValueError:
            data = {}
        return {
            "reachable": True,
            "authValid": True,
            "creditsRemaining": data.get("limit_remaining"),
            "limit": data.get("limit"),
            "usage": data.get("usage"),
            "isFreeTier": data.get("is_free_tier"),
            "errorDetail": None,
            "latencyS": latency,
        }
    if r.status_code == 401:
        return {
            "reachable": True,
            "authValid": False,
            "creditsRemaining": None,
            "errorDetail": {"category": "auth_failed", "explanation": "401 Unauthorized — the api key was rejected."},
            "latencyS": latency,
        }
    return {
        "reachable": True,
        "authValid": False,
        "creditsRemaining": None,
        "errorDetail": {"category": "http_error", "explanation": f"Unexpected HTTP {r.status_code}: {r.text[:200]}"},
        "latencyS": latency,
    }


_ERROR_PATTERNS: list[tuple[str, str, str]] = [
    ("AuthenticationError", "auth_failed", "The api key was rejected (invalid or revoked)."),
    ("PermissionDeniedError", "insufficient_credits", "The key is valid but lacks permission or credit for this request (e.g. out of balance)."),
    ("402", "insufficient_credits", "Payment/credit required — the account likely has insufficient balance."),
    ("RateLimitError", "rate_limited", "Rate-limited by the provider — wait and retry, or reduce request frequency."),
    ("NotFoundError", "model_not_found", "The model string was not recognized by the provider."),
    ("BadRequestError", "bad_request", "The provider rejected the request shape (often an invalid/unsupported model string)."),
    ("InvalidRequestError", "bad_request", "The provider rejected the request shape — observed live for some task/model combinations (e.g. a model without tool-calling/structured-output support)."),
    ("ConnectionError", "connection_failed", "Could not reach the provider — check the base URL and proxy."),
    ("ProxyError", "connection_failed", "The configured proxy could not be reached."),
    ("ConnectError", "connection_failed", "Could not establish a connection — check the base URL and proxy."),
    ("ConnectTimeout", "connection_failed", "Connection attempt timed out — check the proxy/base URL."),
    ("TimeoutError", "timeout", "The request timed out waiting for a response (observed live: OpenAI SDK raises e.g. OpenAITimeoutError)."),
    ("TimeoutException", "timeout", "The request timed out waiting for a response."),
    ("proxy_unsupported", "proxy_unsupported", "The installed ChatOpenAI version doesn't accept a custom http client — refusing to silently drop your configured proxy. Upgrade langchain-openai, or clear the proxy to test a direct connection deliberately."),
    ("langchain-missing", "langchain_missing", "The langchain-openai package is not installed in this environment."),
    ("online_denied", "online_gate_denied", "Blocked by this app's own online-data policy gate, not the provider."),
    ("schema:", "schema_validation_failed", "The provider's response didn't match the expected structured schema."),
    ("unstructured", "unstructured_response", "The provider returned a response that wasn't structured output at all."),
]


def classify_error(error: str | None) -> dict[str, str]:
    """Best-effort, diagnostic-only classification of provider.py's coarse `error` string (see
    OpenRouterProvider.chat()'s except block — error is only ever type(exc).__name__ plus a
    handful of inline-detail prefixes). This never changes what chat() itself returns — it only
    interprets the same string more helpfully for this test surface."""
    if not error:
        return {"category": "unknown", "explanation": "No error detail was returned."}
    for pattern, category, explanation in _ERROR_PATTERNS:
        if pattern in error:
            return {"category": category, "explanation": explanation}
    return {"category": "unknown", "explanation": f"Unrecognized error shape: {error}"}


def record_test_usage(task_label: str, model: str, result: StructuredResult) -> None:
    """Same STORE.ai_usage/STORE.ai_requests mutation shape as AiRuntime._record() (runtime.py)
    so test-call cost is visible on the existing /ai/cost dashboard rather than an invisible
    blind spot — reusing that ledger, not inventing a second one. Deliberately does NOT call
    into any Budget instance: this is test-key traffic, and feeding it into get_runtime()'s real
    daily budget would silently eat into production's cap. task_label is always prefixed so test
    traffic is visible but never blended with real production task counts."""
    task = f"TEST:{task_label}"
    M.ai_requests_total.labels(task, model, "ok" if result.ok else "err").inc()
    M.ai_request_latency.labels(task).observe(result.latency_s or 0)
    M.ai_tokens_total.labels(task, "in").inc(result.tokens_in)
    M.ai_tokens_total.labels(task, "out").inc(result.tokens_out)
    if result.cost_usd:
        M.ai_cost_usd.labels(task, model).inc(result.cost_usd)
    if not result.ok:
        M.ai_failures_total.labels(task, result.error or "err").inc()
        STORE.ai_usage["failures"] = int(STORE.ai_usage.get("failures") or 0) + 1
    STORE.ai_usage["requests"] = int(STORE.ai_usage.get("requests") or 0) + 1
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
            "isTest": True,
        }
    )
    del STORE.ai_requests[:-400]
