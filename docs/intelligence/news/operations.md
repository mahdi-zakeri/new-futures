# Operations

Env: `NEWS_RSS_URLS` (comma URLs), `NEWS_POLL_SECONDS`, `NEWS_API_KEY` (unused in MVP).

Metrics: `news_sources_total`, `news_sources_healthy`, `rss_fetch_success_total`, `rss_fetch_failure_total`, `articles_ingested`, `news_signals_generated`.

Health: `GET /api/v1/news/sources` (`healthy`, `last_error`, `due`). Redis `intel:trading` now includes articles/events/sources.

Rebuild web image after UI: `docker-compose build web`.
