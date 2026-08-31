"""AI intelligence layer. Fake provider only — no live OpenRouter in CI."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.ai.circuit import CircuitBreaker
from app.ai.news.pipeline import cluster_articles, news_as_of, to_news_signal
from app.ai.policy import decide
from app.ai.provider import FakeProvider
from app.ai.runtime import AiRuntime, reset_runtime
from app.config import Settings
from app.main import app
from app.storage.memory import STORE
from app.trading.paper import empty_book, on_signal
from app.trading.risk import RiskConfig


def _settings(**kw) -> Settings:
    base = dict(
        ai_enabled=True,
        app_env="test",
        memory_store=True,
        dashboard_auth_required=False,
        openrouter_api_key="",
        max_ai_cost_per_day=10.0,
        max_ai_requests_per_minute=60,
    )
    base.update(kw)
    return Settings(**base)


def _rt(provider: FakeProvider | None = None, **kw) -> AiRuntime:
    rt = AiRuntime(_settings(**kw), provider or FakeProvider())
    reset_runtime(rt)
    STORE.ai_analyses.clear()
    STORE.ai_news_articles.clear()
    STORE.ai_news_signals.clear()
    STORE.ai_news_events.clear()
    STORE.ai_traces.clear()
    STORE.ai_requests.clear()
    STORE.ai_usage.update({"spendUsd": 0.0, "requests": 0, "cacheHits": 0, "failures": 0, "byTask": {}, "byModel": {}})
    return rt


@pytest.fixture(autouse=True)
def _reset():
    yield
    reset_runtime()


@pytest.mark.asyncio
async def test_schema_reject_then_discard():
    bad = FakeProvider({"NewsClassification": {"event_type": "NOT_A_REAL_TYPE"}})
    rt = _rt(bad)
    res = await rt.complete("NEWS_CLASSIFICATION", {"title": "x"})
    assert res.ok is False
    assert "schema" in (res.error or "")
    assert bad.calls == 2  # retry once


@pytest.mark.asyncio
async def test_circuit_open_leaves_signal_created():
    fp = FakeProvider(fail_n=20)
    rt = _rt(fp)
    for _ in range(5):
        await rt.complete("SIGNAL_CONTEXT", {"symbol": "BTC_USDT"}, symbol="BTC_USDT")
    assert rt.circuit.open
    sig = {"id": "s1", "symbol": "BTC_USDT", "direction": "LONG", "status": "CREATED", "confidenceScore": 70}
    STORE.signals.append(sig)
    ctx = await rt.stamp_signal(sig)
    assert sig["status"] == "CREATED"
    assert ctx["status"] == "AI_UNCONFIRMED"


def test_news_cluster_four_articles_one_signal():
    ts = time.time()
    arts = [
        {
            "id": f"a{i}",
            "assets": ["ETH_USDT"],
            "eventType": "HACK",
            "source": f"src{i}",
            "sourceQuality": "HIGH_QUALITY_MEDIA",
            "direction": "BEARISH",
            "impact": "HIGH",
            "publishedTs": ts,
            "title": f"hack {i}",
        }
        for i in range(4)
    ]
    events = cluster_articles(arts)
    assert len(events) == 1
    assert events[0]["sourceCount"] == 4
    assert events[0]["confirmation"] == "HIGH"
    sigs = [to_news_signal(e) for e in events]
    assert len(sigs) == 1


def test_policy_long_plus_high_bearish_news_conflict():
    out = decide(
        rule_pass=True,
        direction="LONG",
        ai_bias="BEARISH",
        ai_confidence=0.8,
        news_direction="BEARISH",
        news_impact="HIGH",
        news_confidence=0.9,
        error=None,
    )
    assert out["status"] == "CONFLICT"
    assert out["marketContext"] == "ADVERSE"


def test_policy_conflict_does_not_skip_risk_or_fill_by_default():
    book = empty_book()
    sig = {
        "id": "sx",
        "symbol": "BTC_USDT",
        "direction": "LONG",
        "status": "TRIGGERED",
        "positionSize": 0.01,
        "stopLoss": 95.0,
        "takeProfit": 110.0,
        "aiContext": {"status": "CONFLICT", "blocksEntry": False},
    }
    out = on_signal(book, sig, last=100.0, cfg=RiskConfig())
    assert out["openCount"] == 1


def test_conflict_blocks_entry_when_flagged():
    book = empty_book()
    sig = {
        "id": "sy",
        "symbol": "BTC_USDT",
        "direction": "LONG",
        "status": "TRIGGERED",
        "positionSize": 0.01,
        "stopLoss": 95.0,
        "takeProfit": 110.0,
        "aiContext": {"status": "CONFLICT", "blocksEntry": True},
    }
    out = on_signal(book, sig, last=100.0, cfg=RiskConfig())
    assert out["openCount"] == 0


@pytest.mark.asyncio
async def test_cache_identical_context_zero_extra_calls():
    fp = FakeProvider()
    rt = _rt(fp)
    payload = {"symbol": "BTC_USDT", "contextHash": "abc"}
    a = await rt.complete("COIN_MARKET_ANALYSIS", payload, symbol="BTC_USDT")
    b = await rt.complete("COIN_MARKET_ANALYSIS", payload, symbol="BTC_USDT")
    assert a.ok and b.ok
    assert b.cache_hit is True
    assert fp.calls == 1


def test_replay_as_of_excludes_future_news():
    T = 1_700_000_000.0
    rows = [
        {"id": "old", "publishedAt": T - 100, "title": "old"},
        {"id": "new", "publishedAt": T + 100, "title": "future"},
    ]
    seen = news_as_of(rows, T)
    assert [r["id"] for r in seen] == ["old"]


def test_budget_drops_p3_keeps_p0_until_hard_cap():
    rt = _rt()
    rt.budget._roll()
    rt.budget.spend = rt.budget.max_usd
    dropped = rt.enqueue("RESEARCH_QA", symbol="BTC_USDT", payload={"question": "x"})
    kept = rt.enqueue("NEWS_CLASSIFICATION", payload={"title": "x"})
    assert dropped is None
    assert kept is not None
    rt.budget.spend = rt.budget.max_usd * 1.3
    hard = rt.enqueue("NEWS_CLASSIFICATION", payload={"title": "y"})
    assert hard is None
    assert rt.budget.allow(critical=True) is False


def test_circuit_opens_after_five_failures():
    c = CircuitBreaker(failures=5, cool_s=300)
    for _ in range(5):
        c.failure()
    assert c.open


def test_api_status_without_key_unavailable():
    reset_runtime(AiRuntime(_settings(ai_enabled=False), FakeProvider()))
    with TestClient(app) as client:
        r = client.get("/api/v1/ai/status")
        assert r.status_code == 200
        assert r.json()["status"] == "UNAVAILABLE"


@pytest.mark.asyncio
async def test_stamp_confirmed_on_aligned_bias():
    rt = _rt(FakeProvider({"SignalContextOut": {
        "bias": "BULLISH",
        "confidence": 0.7,
        "alignment": "HIGH",
        "recommendation": "WATCH_LONG",
        "contradictions": [],
        "summary": "aligns",
        "observed": ["rsi"],
        "inference": [],
        "uncertainty": [],
    }}))
    sig = {"id": "s2", "symbol": "BTC_USDT", "direction": "LONG", "status": "CREATED", "confidenceScore": 80}
    STORE.signals.append(sig)
    ctx = await rt.stamp_signal(sig)
    assert ctx["status"] == "CONFIRMED"
    assert ctx["ruleScore"] == 80
    assert "aiConfidence" in ctx
    assert sig["aiContext"]["status"] == "CONFIRMED"


@pytest.mark.asyncio
async def test_news_ingest_clusters_via_runtime():
    articles = [
        {
            "id": f"h{i}",
            "hash": f"h{i}",
            "title": "Exchange hack",
            "url": f"https://ex.example/{i}",
            "source": f"media{i}",
            "excerpt": "hot wallet drained",
            "publishedTs": 1_700_000_000,
            "publishedAt": 1_700_000_000,
        }
        for i in range(4)
    ]
    fp = FakeProvider(
        {
            "NewsClassification": {
                "event_type": "HACK",
                "assets": ["ETH_USDT"],
                "source_quality": "HIGH_QUALITY_MEDIA",
                "relevance": 0.9,
                "entities": ["exchange"],
                "observed": ["title"],
                "inference": [],
                "uncertainty": [],
            },
            "NewsImpact": {
                "direction": "BEARISH",
                "impact": "HIGH",
                "confidence": 0.8,
                "time_horizon": "SHORT_TERM",
                "urgency": "HIGH",
                "summary": "hack",
                "reason": "exploit",
                "observed": [],
                "inference": [],
                "uncertainty": [],
            },
        }
    )
    rt = _rt(fp)
    sigs = await rt.ingest_news(articles)
    assert len(sigs) == 1
    assert sigs[0]["eventType"] == "HACK"


def test_ai_routes_exist():
    rt = _rt()
    with TestClient(app) as client:
        assert client.get("/api/v1/ai/status").status_code == 200
        assert client.get("/api/v1/ai/usage").status_code == 200
        assert client.get("/api/v1/ai/cost").status_code == 200
        assert client.get("/api/v1/ai/news").status_code == 200
        assert client.get("/api/v1/ai/events").status_code == 200
        body = client.post("/api/v1/ai/analyze/coin", json={"symbol": "BTC_USDT"})
        assert body.status_code in (200, 503)


def test_openrouter_provider_stores_proxy():
    from app.ai.provider import OpenRouterProvider

    p = OpenRouterProvider(api_key="sk-test", base_url="https://openrouter.ai/api/v1", proxy="http://host.docker.internal:18071")
    assert p.proxy == "http://host.docker.internal:18071"
    rt = AiRuntime(_settings(openrouter_api_key="sk-test", openrouter_proxy="http://127.0.0.1:20171"), p)
    snap = rt.snapshot()
    assert snap["proxyConfigured"] is True
