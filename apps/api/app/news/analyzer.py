"""Strategy pattern. MVP is RuleBasedNewsAnalyzer. LLMNewsAnalyzer is a stub for later."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.news.entities import coin_assets, extract_entities, market_wide
from app.news.events import classify_event
from app.news.impact import entity_importance, impact_label, impact_score
from app.news.sentiment import sentiment_of


class NewsAnalyzer(ABC):
    name = "base"

    @abstractmethod
    def analyze(self, article: dict[str, Any], *, known_symbols: list[str] | None = None) -> dict[str, Any]:
        ...


class RuleBasedNewsAnalyzer(NewsAnalyzer):
    name = "rules"

    def analyze(self, article: dict[str, Any], *, known_symbols: list[str] | None = None) -> dict[str, Any]:
        title = str(article.get("title") or "")
        body = str(article.get("description") or article.get("excerpt") or article.get("content") or "")
        entities = extract_entities(f"{title} {body}", known_symbols)
        assets = coin_assets(entities)
        ev = classify_event(title, body)
        sent = sentiment_of(title, body)
        importance = entity_importance(assets, entities)
        score = impact_score(
            event_type=str(ev["eventType"]),
            trust_score=float(article.get("trust_score") or 50),
            severity=float(ev["severity"]),
            entity_importance=importance,
            market_relevance=1.0 if assets or market_wide(entities) else 0.4,
        )
        direction = str(sent["direction"])
        if direction == "UNKNOWN":
            direction = "NEUTRAL"
        return {
            "analyzer": self.name,
            "entities": entities,
            "assets": assets,
            "eventType": ev["eventType"],
            "event_type": ev["eventType"],
            "matched": ev["matched"],
            "severity": ev["severity"],
            "direction": direction,
            "sentiment": direction,
            "impactScore": score,
            "impact": impact_label(score),
            "sourceQuality": article.get("sourceQuality"),
            "marketWide": market_wide(entities) or (not assets and ev["eventType"] in ("ETF", "REGULATION", "MACRO_EVENT")),
            "summary": title[:280],
            "relevance": min(1.0, score / 100.0),
        }


class LLMNewsAnalyzer(NewsAnalyzer):
    """Not used in MVP. Future OpenRouter path: only high-impact candidates after rules."""

    name = "llm"

    def __init__(self, complete=None, *, min_impact: float = 70.0) -> None:
        self.complete = complete
        self.min_impact = min_impact

    def analyze(self, article: dict[str, Any], *, known_symbols: list[str] | None = None) -> dict[str, Any]:
        raise RuntimeError("LLMNewsAnalyzer requires an injected complete() and is not enabled in MVP")


class CompositeNewsAnalyzer(NewsAnalyzer):
    """Rules first. LLM only if complete() is injected and impact exceeds the floor."""

    name = "composite"

    def __init__(self, rules: NewsAnalyzer | None = None, llm: NewsAnalyzer | None = None, min_impact: float = 70.0) -> None:
        self.rules = rules or RuleBasedNewsAnalyzer()
        self.llm = llm
        self.min_impact = min_impact

    def analyze(self, article: dict[str, Any], *, known_symbols: list[str] | None = None) -> dict[str, Any]:
        base = self.rules.analyze(article, known_symbols=known_symbols)
        if self.llm is None or float(base.get("impactScore") or 0) < self.min_impact:
            return base
        try:
            overlay = self.llm.analyze({**article, **base}, known_symbols=known_symbols)
        except Exception:
            return {**base, "llm": "skipped"}
        return {**base, **overlay, "analyzer": "composite", "ruleImpact": base.get("impactScore")}
