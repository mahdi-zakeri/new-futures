"""Analyst entry points. Trading never calls these; the queue worker does."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from app.ai.runtime import AiRuntime


async def classify_news(rt: AiRuntime, article: dict[str, Any]):
    return await rt.complete(
        "NEWS_CLASSIFICATION",
        {"title": article.get("title"), "excerpt": article.get("excerpt"), "source": article.get("source")},
    )


async def impact_news(rt: AiRuntime, payload: dict[str, Any]):
    return await rt.complete("NEWS_IMPACT", payload)


async def analyze_market(rt: AiRuntime, symbol: str):
    return await rt.analyze_coin(symbol)


async def analyze_chart(rt: AiRuntime, symbol: str, timeframe: str = "15m"):
    return await rt.analyze_chart(symbol, timeframe)


async def signal_context(rt: AiRuntime, signal: dict[str, Any]):
    return await rt.stamp_signal(signal)


async def explain_signal(rt: AiRuntime, signal: dict[str, Any]):
    return await rt.explain_signal(signal)


async def research(rt: AiRuntime, question: str, symbol: str | None = None):
    return await rt.research(question, symbol)
