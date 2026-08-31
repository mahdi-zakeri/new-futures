# Deployment

```mermaid
flowchart TB
  subgraph compose
    web
    api
    worker
    postgres
    redis
    clickhouse
  end
  LB[localhost:3000] --> web
  web --> api
  worker --> futuresOurbit[futures.ourbit.com]
```

```bash
cp .env.example .env
docker compose up --build
```

Observability profile:

```bash
docker compose --profile obs up
```

Do not commit `.env`. Set `SESSION_SECRET` and dashboard password before exposing the port.
