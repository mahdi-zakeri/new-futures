"""Task registry: model tier, schema, prompt, budget, cache, cooldown, priority."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from app.ai.schemas import (
    MarketAnalysis,
    NewsClassification,
    NewsImpact,
    ResearchAnswer,
    SignalContextOut,
    SignalExplanation,
)

P0, P1, P2, P3, P4 = 0, 1, 2, 3, 4


@dataclass(frozen=True)
class TaskSpec:
    id: str
    tier: str
    schema: type[BaseModel]
    prompt_id: str
    prompt_version: str
    timeout_s: float
    retries: int
    max_tokens: int
    cache_ttl_s: float
    cooldown_s: float
    priority: int
    critical: bool = False


TASKS: dict[str, TaskSpec] = {
    "NEWS_CLASSIFICATION": TaskSpec(
        "NEWS_CLASSIFICATION",
        "fast",
        NewsClassification,
        "news.classify",
        "1",
        20,
        2,
        400,
        3600,
        0,
        P0,
        True,
    ),
    "NEWS_IMPACT": TaskSpec(
        "NEWS_IMPACT", "fast", NewsImpact, "news.impact", "1", 20, 2, 400, 3600, 0, P0, True
    ),
    "NEWS_EVENT_CLUSTER": TaskSpec(
        "NEWS_EVENT_CLUSTER", "fast", NewsImpact, "news.cluster", "1", 15, 1, 200, 1800, 0, P1
    ),
    "COIN_MARKET_ANALYSIS": TaskSpec(
        "COIN_MARKET_ANALYSIS",
        "standard",
        MarketAnalysis,
        "market.coin",
        "1",
        30,
        2,
        800,
        120,
        120,
        P2,
    ),
    "CHART_STRUCTURED": TaskSpec(
        "CHART_STRUCTURED", "standard", MarketAnalysis, "chart.structured", "1", 30, 2, 800, 120, 60, P2
    ),
    "SIGNAL_CONTEXT": TaskSpec(
        "SIGNAL_CONTEXT", "standard", SignalContextOut, "signal.context", "1", 25, 2, 600, 90, 30, P1
    ),
    "SIGNAL_EXPLAIN": TaskSpec(
        "SIGNAL_EXPLAIN", "standard", SignalExplanation, "signal.explain", "1", 25, 2, 600, 300, 10, P3
    ),
    "RESEARCH_QA": TaskSpec(
        "RESEARCH_QA", "strong", ResearchAnswer, "research.qa", "1", 45, 1, 1200, 60, 5, P4
    ),
}


def model_for(settings: Any, spec: TaskSpec) -> str:
    return {
        "fast": settings.ai_model_fast,
        "standard": settings.ai_model_standard,
        "strong": settings.ai_model_strong,
        "vision": settings.ai_model_vision or settings.ai_model_standard,
    }.get(spec.tier, settings.ai_model_standard)
