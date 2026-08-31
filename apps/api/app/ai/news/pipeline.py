"""Deterministic cluster + decay. Classification is rule-based; LLM analyzer is optional later."""

from app.news.dedupe import cluster_articles, cluster_key, confirmation
from app.news.impact import HALF_LIFE_S, IMPACT_N, decay_impact
from app.news.signals import news_as_of, to_news_signal

WINDOW_S = 6 * 3600

__all__ = [
    "HALF_LIFE_S",
    "IMPACT_N",
    "WINDOW_S",
    "confirmation",
    "cluster_key",
    "cluster_articles",
    "decay_impact",
    "to_news_signal",
    "news_as_of",
]
