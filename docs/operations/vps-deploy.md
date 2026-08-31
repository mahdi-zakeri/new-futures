# VPS deployment (2 GB RAM)

Full `docker compose up` runs **7+ containers** (~2.5–3.5 GB RAM). A 2 GB VPS will OOM-kill ClickHouse, Postgres, or Python workers.

## Recommended: minimal stack

Only **api + web**. Ingest runs inside `api` (`MEMORY_STORE=true`), no Redis/ClickHouse/worker duplicate memory.

```bash
cp .env.vps.example .env
# edit CORS_ORIGINS, SESSION_SECRET, DASHBOARD_PASSWORD
./scripts/deploy-vps.sh
```

Equivalent:

```bash
docker compose -f docker-compose.yml -f docker-compose.vps.yml up -d --build api web
```

Expected RAM: **~600–900 MB** for apps + **~300 MB** OS/Docker overhead.

## Why the full stack dies

| Service | Typical RAM |
|---------|-------------|
| ClickHouse | 500 MB–1 GB+ |
| Postgres | 100–300 MB |
| Worker + API (split) | 2× Python STORE (~300–600 MB each) |
| Redis | 50–200 MB |
| Next.js web | 150–350 MB |

## Tunables (`.env`)

| Key | VPS default | Effect |
|-----|-------------|--------|
| `MEMORY_STORE` | `true` | one Python process, no Redis |
| `RUN_INGEST_IN_API` | `true` | no separate worker container |
| `CLICKHOUSE_ENABLED` | `false` | skip CH client |
| `KLINE_TOP_N` | `20` | fewer kline REST calls |
| `INGEST_KLINE_INTERVALS` | `Min5,Min15,Min60,Day1` | 4 TFs instead of 6 |
| `TICKER_POLL_SECONDS` | `5` | less CPU |
| `KLINE_ENRICH_SECONDS` | `120` | less burst load |
| `NEWS_ENABLED` | `false` | skip RSS fetch |
| `AI_ENABLED` | `false` | skip AI worker task |

## Full stack on larger VPS

```bash
docker compose --profile full up -d --build
```

Add swap (2 GB) if you must run ClickHouse on 4 GB:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
```

## Monitor

```bash
docker stats --no-stream
dmesg | tail | grep -i oom   # Linux OOM kills
```
