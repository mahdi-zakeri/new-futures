"""AI test lab (app/ai/test_lab.py + the /api/v1/ai/test/* routes) — a diagnostic surface that
must NEVER go through the cached get_settings()/get_runtime() singleton for values the caller
submits, must work regardless of settings.ai_enabled, must never leak a full submitted api key,
and must record test spend into the SAME STORE.ai_usage/STORE.ai_requests ledger production uses
(distinctly labeled) without touching Budget. No real network calls — OpenRouterProvider.chat is
monkeypatched to capture what it was actually constructed/called with."""

from __future__ import annotations

import asyncio

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.ai.provider import OpenRouterProvider
from app.ai.schemas import StructuredResult
from app.ai.test_lab import classify_error, health_check, record_test_usage
from app.config import get_settings
from app.main import app
from app.storage.memory import STORE


@pytest.fixture(autouse=True)
def _reset_store():
    STORE.ai_requests.clear()
    STORE.ai_usage.update({"requests": 0, "failures": 0, "byTask": {}, "byModel": {}})
    yield


def _fake_chat_capturing(calls: list[dict]):
    async def _chat(self, *, messages, model, schema, timeout, max_tokens):
        calls.append({"api_key": self.api_key, "base_url": self.base_url, "proxy": self.proxy, "model": model})
        return StructuredResult(ok=True, data={"text": "ok"}, model=model, tokens_in=10, tokens_out=5, cost_usd=0.0001, latency_s=0.01)

    return _chat


def test_two_different_api_keys_both_actually_reach_the_provider(monkeypatch):
    """The core anti-singleton-leakage guarantee: two requests submitting two different api
    keys in the same process must construct two genuinely different providers — never silently
    fall back to whatever get_settings().openrouter_api_key happens to be."""
    calls: list[dict] = []
    monkeypatch.setattr(OpenRouterProvider, "chat", _fake_chat_capturing(calls))

    with TestClient(app) as tc:
        r1 = tc.post(
            "/api/v1/ai/test/run",
            json={"apiKey": "sk-first-key-aaaa", "model": "openai/gpt-4o-mini", "mode": "raw", "prompt": "hello"},
        )
        assert r1.status_code == 200
        r2 = tc.post(
            "/api/v1/ai/test/run",
            json={"apiKey": "sk-second-key-bbbb", "model": "openai/gpt-4o-mini", "mode": "raw", "prompt": "hello"},
        )
        assert r2.status_code == 200

    assert len(calls) == 2
    assert calls[0]["api_key"] == "sk-first-key-aaaa"
    assert calls[1]["api_key"] == "sk-second-key-bbbb"
    assert calls[0]["api_key"] != calls[1]["api_key"]


def test_blank_fields_fall_back_to_settings_not_to_a_stale_previous_request(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(OpenRouterProvider, "chat", _fake_chat_capturing(calls))
    settings = get_settings()

    with TestClient(app) as tc:
        tc.post(
            "/api/v1/ai/test/run",
            json={"apiKey": "sk-explicit-key", "model": "m", "mode": "raw", "prompt": "hi"},
        )
        tc.post("/api/v1/ai/test/run", json={"model": "m", "mode": "raw", "prompt": "hi"})  # apiKey blank

    assert calls[0]["api_key"] == "sk-explicit-key"
    assert calls[1]["api_key"] == settings.openrouter_api_key  # falls back, not the previous request's key


def test_endpoint_works_when_ai_enabled_is_false(monkeypatch):
    """Must NOT be gated the way /api/v1/ai/analyze/* is — settings.ai_enabled is False by
    default in this whole test suite (conftest.py never sets it), which is itself the test."""
    assert get_settings().ai_enabled is False
    calls: list[dict] = []
    monkeypatch.setattr(OpenRouterProvider, "chat", _fake_chat_capturing(calls))

    with TestClient(app) as tc:
        r = tc.post(
            "/api/v1/ai/test/run",
            json={"apiKey": "sk-x", "model": "openai/gpt-4o-mini", "mode": "raw", "prompt": "hello"},
        )
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert len(calls) == 1


def test_masked_echo_never_contains_the_full_submitted_key(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(OpenRouterProvider, "chat", _fake_chat_capturing(calls))
    secret_keys = ["sk-abcdefghijklmno1234", "sk-or-v1-zzzzzzzzzzzzzzzzzzzzzzzzz9999", "short-key"]

    with TestClient(app) as tc:
        for key in secret_keys:
            r = tc.post("/api/v1/ai/test/run", json={"apiKey": key, "model": "m", "mode": "raw", "prompt": "hi"})
            body_text = r.text
            assert key not in body_text, f"full key leaked in response body for {key!r}"
            assert r.json()["keyUsed"] != key


def test_task_mode_uses_registered_task_schema_and_prompt(monkeypatch):
    calls: list[dict] = []

    async def _chat(self, *, messages, model, schema, timeout, max_tokens):
        calls.append({"schema": schema.__name__, "system": messages[0]["content"], "timeout": timeout, "max_tokens": max_tokens})
        return StructuredResult(ok=True, data={"answer": "x"}, model=model, latency_s=0.01)

    monkeypatch.setattr(OpenRouterProvider, "chat", _chat)

    with TestClient(app) as tc:
        r = tc.post(
            "/api/v1/ai/test/run",
            json={"apiKey": "sk-x", "model": "m", "mode": "task", "task": "RESEARCH_QA", "payload": {"question": "hi"}},
        )
    assert r.status_code == 200
    assert calls[0]["schema"] == "ResearchAnswer"
    assert "RESEARCH_QA" in calls[0]["system"]


def test_unknown_task_rejected():
    with TestClient(app) as tc:
        r = tc.post("/api/v1/ai/test/run", json={"model": "m", "mode": "task", "task": "NOT_A_REAL_TASK", "payload": {}})
    assert r.status_code == 400


def test_get_tasks_lists_all_seven_with_default_payloads():
    with TestClient(app) as tc:
        r = tc.get("/api/v1/ai/test/tasks")
    assert r.status_code == 200
    body = r.json()
    ids = {item["id"] for item in body["items"]}
    assert ids == {
        "NEWS_CLASSIFICATION",
        "NEWS_IMPACT",
        "NEWS_EVENT_CLUSTER",
        "COIN_MARKET_ANALYSIS",
        "CHART_STRUCTURED",
        "SIGNAL_CONTEXT",
        "SIGNAL_EXPLAIN",
        "RESEARCH_QA",
    }
    for item in body["items"]:
        assert item["defaultPayload"]
    assert "defaults" in body
    assert "baseUrl" in body["defaults"]


def test_get_tasks_never_exposes_the_real_api_key():
    with TestClient(app) as tc:
        r = tc.get("/api/v1/ai/test/tasks")
    body_text = r.text
    assert "openrouter_api_key" not in body_text
    assert isinstance(r.json()["defaults"]["apiKeyConfigured"], bool)


# ---- record_test_usage: same ledger, distinct label, never touches Budget ----


def test_record_test_usage_writes_same_ledger_with_test_prefix():
    result = StructuredResult(ok=True, data={}, model="openai/gpt-4o-mini", tokens_in=100, tokens_out=50, cost_usd=0.01, latency_s=0.5)
    record_test_usage("RESEARCH_QA", "openai/gpt-4o-mini", result)
    assert STORE.ai_usage["requests"] == 1
    assert STORE.ai_usage["byTask"]["TEST:RESEARCH_QA"] == 1
    assert STORE.ai_requests[-1]["task"] == "TEST:RESEARCH_QA"
    assert STORE.ai_requests[-1]["isTest"] is True


def test_record_test_usage_counts_failures():
    result = StructuredResult(ok=False, error="AuthenticationError", model="m", latency_s=0.1)
    record_test_usage("RAW", "m", result)
    assert STORE.ai_usage["failures"] == 1
    assert STORE.ai_requests[-1]["ok"] is False


def test_record_test_usage_never_touches_get_runtime_budget(monkeypatch):
    from app.ai.runtime import get_runtime

    rt = get_runtime()
    spend_before = rt.budget.spend
    result = StructuredResult(ok=True, data={}, model="m", tokens_in=1000, tokens_out=1000, cost_usd=5.0, latency_s=0.1)
    record_test_usage("RAW", "m", result)
    assert rt.budget.spend == spend_before  # untouched despite a nonzero cost_usd


# ---- error classification ----


@pytest.mark.parametrize(
    "raw,expected_category",
    [
        ("AuthenticationError", "auth_failed"),
        ("OpenAIAuthenticationError", "auth_failed"),  # observed live against the real OpenRouter API
        ("PermissionDeniedError", "insufficient_credits"),
        ("RateLimitError", "rate_limited"),
        ("APIConnectionError", "connection_failed"),
        ("OpenAIConnectionError", "connection_failed"),
        ("ProxyError", "connection_failed"),
        ("APITimeoutError", "timeout"),
        ("OpenAITimeoutError", "timeout"),  # observed live: LAN proxy hang
        ("OpenAIInvalidRequestError", "bad_request"),  # observed live: RESEARCH_QA vs openai/gpt-4o-mini
        ("langchain-missing:no module", "langchain_missing"),
        ("schema:2", "schema_validation_failed"),
        ("unstructured", "unstructured_response"),
        (None, "unknown"),
        ("SomeWeirdThing", "unknown"),
    ],
)
def test_classify_error(raw, expected_category):
    assert classify_error(raw)["category"] == expected_category


# ---- health_check: raw, LangChain-independent GET /key — an independent bisection point from
# the chat-based test path. respx mocks httpx at the transport level; no real network calls. ----


@respx.mock
def test_health_check_reachable_and_auth_valid():
    respx.get("https://openrouter.ai/api/v1/key").mock(
        return_value=httpx.Response(
            200,
            json={"data": {"label": "test", "limit": 10.0, "limit_remaining": 7.5, "usage": 2.5, "is_free_tier": False}},
        )
    )
    result = asyncio.run(health_check(api_key="sk-real", base_url="https://openrouter.ai/api/v1"))
    assert result["reachable"] is True
    assert result["authValid"] is True
    assert result["creditsRemaining"] == 7.5
    assert result["limit"] == 10.0
    assert result["errorDetail"] is None


@respx.mock
def test_health_check_401_is_reachable_but_auth_invalid():
    respx.get("https://openrouter.ai/api/v1/key").mock(return_value=httpx.Response(401, json={"error": "bad key"}))
    result = asyncio.run(health_check(api_key="sk-bad", base_url="https://openrouter.ai/api/v1"))
    assert result["reachable"] is True
    assert result["authValid"] is False
    assert result["errorDetail"]["category"] == "auth_failed"


@respx.mock
def test_health_check_connect_error_without_proxy_is_connection_failed():
    respx.get("https://openrouter.ai/api/v1/key").mock(side_effect=httpx.ConnectError("boom"))
    result = asyncio.run(health_check(api_key="sk-x", base_url="https://openrouter.ai/api/v1", proxy=""))
    assert result["reachable"] is False
    assert result["errorDetail"]["category"] == "connection_failed"


@respx.mock
def test_health_check_connect_error_with_proxy_is_proxy_failed():
    """The whole point: with a proxy configured, a connect-stage failure should read as
    "check your proxy", not a generic unlabeled connection error."""
    respx.get("https://openrouter.ai/api/v1/key").mock(side_effect=httpx.ConnectError("boom"))
    result = asyncio.run(
        health_check(api_key="sk-x", base_url="https://openrouter.ai/api/v1", proxy="http://127.0.0.1:1")
    )
    assert result["reachable"] is False
    assert result["errorDetail"]["category"] == "proxy_failed"


@respx.mock
def test_health_check_timeout():
    respx.get("https://openrouter.ai/api/v1/key").mock(side_effect=httpx.ConnectTimeout("boom"))
    result = asyncio.run(health_check(api_key="sk-x", base_url="https://openrouter.ai/api/v1", proxy=""))
    assert result["reachable"] is False
    assert result["errorDetail"]["category"] == "timeout"


def test_health_endpoint_masks_key_and_falls_back_to_settings(monkeypatch):
    calls = []

    async def _fake_health_check(*, api_key, base_url, proxy="", timeout=10.0):
        calls.append({"api_key": api_key, "base_url": base_url, "proxy": proxy})
        return {"reachable": True, "authValid": True, "creditsRemaining": 5.0, "errorDetail": None, "latencyS": 0.1}

    monkeypatch.setattr("app.api.ai.health_check", _fake_health_check)

    with TestClient(app) as tc:
        r = tc.post("/api/v1/ai/test/health", json={"apiKey": "sk-super-secret-key-0000"})
    assert r.status_code == 200
    body = r.json()
    assert body["keyUsed"] != "sk-super-secret-key-0000"
    assert "sk-super-secret-key-0000" not in r.text
    assert calls[0]["api_key"] == "sk-super-secret-key-0000"  # really used, not silently ignored
    assert calls[0]["base_url"] == get_settings().openrouter_base_url  # blank field falls back
