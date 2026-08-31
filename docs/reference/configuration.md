# Configuration

Verified from `app/config.py` and `.env.example`.

| Key | Default | Role |
|-----|---------|------|
| DASHBOARD_AUTH_REQUIRED | true | cookie gate |
| MEMORY_STORE | false | skip Redis; use with RUN_INGEST_IN_API on single-node |
| CLICKHOUSE_ENABLED | true | skip ClickHouse client when false |
| RUN_INGEST_IN_API | true locally / false in compose API | who polls Ourbit |
| INGEST_KLINE_INTERVALS | Min5,…,Day1 | worker kline TFs (fewer = lighter) |
| INGEST_KLINE_CONCURRENCY | 4 | parallel kline fetches |
| HYDRATE_INTERVAL_SECONDS | 2 | API Redis pull interval |
| NEWS_ENABLED | true | set false on small VPS |

VPS (2 GB): see [`docs/operations/vps-deploy.md`](../operations/vps-deploy.md).
| TICKER_POLL_SECONDS | 2 | ingest |
| SCORE_INTERVAL_SECONDS | 15 | |
| KLINE_ENRICH_SECONDS | 60 | |
| KLINE_TOP_N | 50 | |
| DEPTH_TOP_N | 20 | |
| SIGNAL_EVAL_TOP_N | 40 | overlay |
| MARKET_DATA_STALE_SECONDS | 30 | |
| ACTIVITY_ACCEL_DELTA | 25 | |
| ACTIVITY_BREAKOUT_PERCENTILE | 97 | |
| ACTIVITY_MIN_WEIGHT_MASS | 0.5 | |
| AI_ENABLED / OPENROUTER_* / OPENROUTER_PROXY / MAX_AI_COST_PER_DAY | off / empty / host.docker.internal:18071 / 10 | sidecar |
| AI_CONFLICT_BLOCKS_NEW_ENTRIES | false | paper gate |
| NEWS_RSS_URLS / NEWS_POLL_SECONDS | empty / 300 | |

Full list: `Settings` in `apps/api/app/config.py`.
