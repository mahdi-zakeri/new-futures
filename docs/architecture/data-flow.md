# Data flow

```mermaid
flowchart TD
  T[GET /api/v1/contract/ticker all] --> N[Normalize Ticker]
  N --> M[Memory STORE]
  N --> CH[ClickHouse ticker_snapshots]
  K[Klines Min15/Min60/Hour4/Day1 top-N] --> F[Feature engine]
  D[Depth + deals top-N] --> F
  M --> F
  F --> S[Scores 0-100 + tags + reasons]
  S --> A[Alert rules]
  S --> R[Redis intel:universe]
  A --> UI[Dashboard / WS fan-out]
```

Latency target: ticker poll 2s; scores same cycle; kline enrich 60s; depth 10s for top-N.
