# News intelligence

**Status:** IMPLEMENTED — rule-based package `app/news/`. LLM optional later (`NewsAnalyzer`).

Canonical docs: [news/overview.md](news/overview.md).

Ingest is the **market worker**, not OpenRouter. Empty `NEWS_RSS_URLS` → catalog exists but feeds stay disabled.

API: `/api/v1/news`, `/sources`, `/events`, `/signals`, `/watchlist`, `/timeline/{symbol}`, `/markers`, `/reactions/{id}`. `/api/v1/ai/news` remains as the sidecar view of the same STORE lists.
