# Ingestion

Worker: `IngestWorker.enrich_news` every `NEWS_POLL_SECONDS` (default 300). Independent of `AI_ENABLED`.

Per source: due if `poll_interval` elapsed and circuit closed. Conditional `If-None-Match` / `If-Modified-Since`. Timeout 15s. Exponential backoff. Circuit after 5 failures. One failure does not stop other sources.

SSRF: only http(s); reject loopback/private/link-local and `file:`. Max body 2MB. ElementTree (no XXE DTD load). Max 3 redirects; reject if hop is private.

RSS 2.0 and Atom. Invalid XML → empty item list, source marked failed.
