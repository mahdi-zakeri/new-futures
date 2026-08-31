# News intelligence overview

**Status:** IMPLEMENTED (rule-based). LLM overlay is an interface only.

**Package:** `app/news/`. Storage reuses `STORE` (`ai_news_*` aliases). Ingest runs in the market worker, **not** the AI sidecar. OpenRouter is not required.

News is market context. It never places orders (`write_paths_denied` unchanged; news signals set `executesTrade: false`).

```
RSS sources → fetch (ETag, timeout, circuit) → normalize (UTC)
  → dedupe (guid / URL / title / similarity) → story cluster
  → RuleBasedNewsAnalyzer (entities, event, sentiment, impact)
  → news signals + alerts + snapshot.news
  → strategy gates / rule builder / charts / replay / backtest
```

Future: `LLMNewsAnalyzer` / `CompositeNewsAnalyzer` after a rule filter and impact floor. Do not send every article to an LLM.

Look-ahead: at time T only rows with `discovered_at <= T` (fallback `published_at`) may enter a snapshot.

| Doc | Topic |
|-----|--------|
| [rss-sources](rss-sources.md) | Catalog, trust, admin |
| [ingestion](ingestion.md) | Poll, backoff, SSRF |
| [normalization](normalization.md) | Common article model |
| [deduplication](deduplication.md) | Four levels |
| [story-clustering](story-clustering.md) | Story vs article |
| [entity-extraction](entity-extraction.md) | Dictionary, no blind tickers |
| [event-classification](event-classification.md) | Phrase + negatives |
| [sentiment](sentiment.md) | Not trade direction |
| [impact-scoring](impact-scoring.md) | 0–100 configurable weights |
| [confidence](confidence.md) | Separate from impact |
| [news-signals](news-signals.md) | States; no execution |
| [market-reaction](market-reaction.md) | After-event klines |
| [strategy-integration](strategy-integration.md) | Gates + rule builder |
| [backtesting](backtesting.md) | `news_enabled` + ablation |
| [ai-integration](ai-integration.md) | Analyzer strategy |
| [operations](operations.md) | Metrics, health, env |
