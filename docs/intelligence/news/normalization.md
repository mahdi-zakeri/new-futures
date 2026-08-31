# Normalization

Common article: `id`, `source_id`, `source_name`, `title`, `description`, `content`, `url`, `canonical_url`, `author`, `published_at`, `discovered_at`, `processed_at`, `language`, `category`, `image_url`, `guid`, `raw_hash`, `content_hash`.

`published_at` is the publisher timestamp (UTC). `discovered_at` is ingest time. Backtests must not confuse them. Missing pubDate → discovered time (and must not invent a past date).
