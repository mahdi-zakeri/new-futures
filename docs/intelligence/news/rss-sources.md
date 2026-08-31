# RSS sources

Configurable rows on `STORE.news_sources`. Fields: `source_id`, `name`, `url`, `language`, `category`, `publisher`, `enabled`, `priority`, `poll_interval`, `trust_score` (0–100), `trust_tier`, `last_success`, `last_error`.

Seed catalog: CoinDesk, Cointelegraph, The Block, Decrypt (disabled until `NEWS_RSS_URLS` or admin enable).

Categories include CRYPTO_NEWS, EXCHANGE, REGULATION, MACRO, ETF, … plus custom strings.

Trust affects `sourceQuality` (PRIMARY_SOURCE / HIGH_QUALITY_MEDIA / …), impact, and confirmation. Sources are never treated as equal.

Admin: `GET/POST /api/v1/news/sources`, `PATCH /api/v1/news/sources/{id}`, `POST .../test`, `POST /api/v1/news/poll`.
