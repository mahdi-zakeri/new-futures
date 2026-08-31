"""Rule-based RSS news intelligence. LLM plugs in later via NewsAnalyzer."""

from app.news.analyzer import CompositeNewsAnalyzer, LLMNewsAnalyzer, NewsAnalyzer, RuleBasedNewsAnalyzer
from app.news.dedupe import cluster_articles, cluster_key
from app.news.engine import poll_sources, process_articles
from app.news.signals import news_as_of, to_news_signal

__all__ = [
    "NewsAnalyzer",
    "RuleBasedNewsAnalyzer",
    "LLMNewsAnalyzer",
    "CompositeNewsAnalyzer",
    "cluster_articles",
    "cluster_key",
    "news_as_of",
    "to_news_signal",
    "process_articles",
    "poll_sources",
]
