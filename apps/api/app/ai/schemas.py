"""Structured AI contracts. Free-form LLM text never enters trading logic."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Bias = Literal["BULLISH", "BEARISH", "NEUTRAL"]
Impact = Literal["LOW", "MEDIUM", "HIGH"]
Urgency = Literal["LOW", "MEDIUM", "HIGH"]
Horizon = Literal["SHORT_TERM", "MEDIUM_TERM", "LONG_TERM", "INTRADAY"]
SourceQuality = Literal["PRIMARY_SOURCE", "HIGH_QUALITY_MEDIA", "SECONDARY_MEDIA", "SOCIAL_MEDIA", "UNKNOWN"]
Recommendation = Literal[
    "WATCH_LONG",
    "WATCH_SHORT",
    "LONG_CONFIRMATION",
    "SHORT_CONFIRMATION",
    "NO_TRADE",
    "HIGH_RISK",
    "NEWS_ALERT",
    "MARKET_ALERT",
]
EventType = Literal[
    "LISTING",
    "DELISTING",
    "REGULATION",
    "SECURITY_BREACH",
    "HACK",
    "EXPLOIT",
    "PARTNERSHIP",
    "FUNDING",
    "TOKEN_UNLOCK",
    "MAINNET",
    "UPGRADE",
    "ETF",
    "LEGAL",
    "EXCHANGE_EVENT",
    "MACRO",
    "WHALE_ACTIVITY",
    "PROTOCOL_EVENT",
    "OTHER",
]
PolicyStatus = Literal["WATCH", "CANDIDATE", "CONFIRMED", "CONFLICT", "INVALIDATED", "EXPIRED", "AI_UNCONFIRMED", "NEWS_ALERT"]
MarketContextTag = Literal["FAVORABLE", "ADVERSE", "NEUTRAL"]


class Grounding(BaseModel):
    observed: list[str] = Field(default_factory=list)
    inference: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)


class NewsClassification(BaseModel):
    event_type: EventType = "OTHER"
    assets: list[str] = Field(default_factory=list)
    source_quality: SourceQuality = "UNKNOWN"
    relevance: float = Field(ge=0, le=1, default=0.0)
    entities: list[str] = Field(default_factory=list)
    observed: list[str] = Field(default_factory=list)
    inference: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)


class NewsImpact(BaseModel):
    direction: Bias = "NEUTRAL"
    impact: Impact = "LOW"
    confidence: float = Field(ge=0, le=1, default=0.0)
    time_horizon: Horizon = "SHORT_TERM"
    urgency: Urgency = "LOW"
    summary: str = ""
    reason: str = ""
    observed: list[str] = Field(default_factory=list)
    inference: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)


class MarketAnalysis(BaseModel):
    symbol: str
    bias: Bias = "NEUTRAL"
    confidence: float = Field(ge=0, le=1, default=0.0)
    regime: str = "UNKNOWN"
    time_horizon: Horizon = "INTRADAY"
    trend: dict[str, str] = Field(default_factory=dict)
    structure: str = "UNKNOWN"
    momentum: str = "NEUTRAL"
    volume: str = "UNKNOWN"
    risk: Impact = "MEDIUM"
    news: str = "NEUTRAL"
    strategy_alignment: Literal["HIGH", "MEDIUM", "LOW", "NONE"] = "NONE"
    contradictions: list[str] = Field(default_factory=list)
    key_levels: dict[str, list[float]] = Field(default_factory=dict)
    summary: str = ""
    recommendation: Recommendation = "NO_TRADE"
    observed: list[str] = Field(default_factory=list)
    inference: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)


class SignalContextOut(BaseModel):
    bias: Bias = "NEUTRAL"
    confidence: float = Field(ge=0, le=1, default=0.0)
    alignment: Literal["HIGH", "MEDIUM", "LOW", "NONE"] = "NONE"
    recommendation: Recommendation = "NO_TRADE"
    contradictions: list[str] = Field(default_factory=list)
    summary: str = ""
    observed: list[str] = Field(default_factory=list)
    inference: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)


class SignalExplanation(BaseModel):
    summary: str = ""
    observed: list[str] = Field(default_factory=list)
    inference: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)


class ResearchAnswer(BaseModel):
    answer: str = ""
    sources: list[dict[str, Any]] = Field(default_factory=list)
    observed: list[str] = Field(default_factory=list)
    inference: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)


class StructuredResult(BaseModel):
    ok: bool = True
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    model: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_s: float = 0.0
    cache_hit: bool = False
    prompt_id: str = ""
    prompt_version: str = ""
