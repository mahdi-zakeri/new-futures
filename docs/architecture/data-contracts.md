# Data Contracts

> Redis keys, ClickHouse tables, PostgreSQL schemas. Source of truth for data shapes.

## Redis Keys

All values are JSON-encoded strings. TTLs prevent stale data accumulation.

### `intel:universe`
- **Written by**: `Persistence.cache_intel()` — `apps/api/app/storage/persist.py:51`
- **Read by**: `Persistence.hydrate_store()` — `apps/api/app/storage/persist.py:144`
- **TTL**: 300 seconds
- **Shape**: `JSON Array<IntelRow>` — same as `STORE.intel`

### `intel:alerts`
- **Written by**: `Persistence.cache_intel()` — `apps/api/app/storage/persist.py:53`
- **Read by**: `Persistence.hydrate_store()` — `apps/api/app/storage/persist.py:147`
- **TTL**: 300 seconds
- **Shape**: `JSON Array<AlertRow>` — max 500 entries

### `intel:trading`
- **Written by**: `Persistence.cache_trading()` — `apps/api/app/storage/persist.py:134`
- **Read by**: `Persistence.hydrate_store()` — `apps/api/app/storage/persist.py:156`
- **TTL**: 300 seconds
- **Shape**:
```json
{
  "signals": [...],
  "paper": {...},
  "notifications": [...],
  "klineCount": 0,
  "aiAnalyses": [...],
  "aiNewsSignals": [...],
  "aiNewsArticles": [...],
  "aiNewsEvents": [...],
  "newsSources": {...},
  "newsStories": [...],
  "newsReactions": [...],
  "newsMetrics": {...},
  "aiUsage": {...},
  "activity": {...},
  "flow": {...},
  "flowEvents": [...],
  "volExpansion": {...},
  "volExpEvents": [...],
  "volExpTimeline": {...},
  "volExpOiPrev": {...},
  "volExpOiHist": {...}
}
```

### `pubsub:intel`
- **Written by**: `Persistence.cache_intel()` — `apps/api/app/storage/persist.py:54`
- **Purpose**: Notify subscribers that intel data was updated
- **Payload**: `"updated"` (string)

## ClickHouse Tables

Defined in `infra/clickhouse/init.sql`.

### `ourbit.ticker_snapshots`
- **Engine**: MergeTree
- **Partition**: `toDate(ts)`
- **Order**: `(symbol, ts)`
- **TTL**: 30 days
- **Written by**: `Persistence.insert_tickers()` — `apps/api/app/storage/persist.py:195-231`

| Column | Type | Description |
|--------|------|-------------|
| `ts` | DateTime64(3) | Unix timestamp in seconds |
| `symbol` | LowCardinality(String) | e.g. "BTC_USDT" |
| `last_price` | Float64 | Last traded price |
| `volume24` | Float64 | 24h volume (contracts) |
| `amount24` | Float64 | 24h notional amount |
| `high24` | Float64 | 24h high |
| `low24` | Float64 | 24h low |
| `change24` | Float64 | 24h percentage change |
| `funding` | Float64 | Current funding rate |
| `hold_vol` | Float64 | Open interest (contracts) |

### `ourbit.klines`
- **Engine**: ReplacingMergeTree
- **Partition**: `toDate(ts)`
- **Order**: `(symbol, interval, ts)`
- **TTL**: 180 days

| Column | Type | Description |
|--------|------|-------------|
| `symbol` | LowCardinality(String) | e.g. "BTC_USDT" |
| `interval` | LowCardinality(String) | e.g. "Min15", "Hour4", "Day1" |
| `ts` | DateTime | Candle open time |
| `open` | Float64 | Open price |
| `high` | Float64 | High price |
| `low` | Float64 | Low price |
| `close` | Float64 | Close price |
| `vol` | Float64 | Volume (contracts) |
| `amount` | Float64 | Notional amount |

## PostgreSQL Tables

Defined in `infra/postgres/init.sql`.

### Core Trading Tables

| Table | PK | Purpose |
|-------|-----|---------|
| `intel_scores` | `symbol TEXT` | Scored intel snapshots (JSONB payload + opportunity score) |
| `intel_alerts` | `id BIGSERIAL` | Alert history with severity and message |
| `audit_log` | `id BIGSERIAL` | Actor/action audit trail |
| `scoring_config` | `id INT DEFAULT 1` | Singleton scoring weights (JSONB) |
| `watchlists` | `id BIGSERIAL` | Named symbol lists (unique per owner+name) |

### Strategy & Signal Tables

| Table | PK | Purpose |
|-------|-----|---------|
| `strategies` | `id TEXT` | Strategy definitions (name, version, kind, config) |
| `strategy_versions` | `id BIGSERIAL` | Strategy version history |
| `signals` | `id TEXT` | Active signals (symbol, direction, status, payload) |
| `signal_validation_events` | `id BIGSERIAL` | Validation audit trail per signal |
| `signal_state_transitions` | `id BIGSERIAL` | State machine transitions (unique event_id) |
| `signal_targets` | `signal_id TEXT` | Entry/SL/TP price targets |
| `signal_outcomes` | `signal_id TEXT` | Final R-multiple, max favorable/adverse excursion |

### Paper Trading Tables

| Table | PK | Purpose |
|-------|-----|---------|
| `paper_positions` | `id TEXT` | Paper position records |
| `position_events` | `id BIGSERIAL` | Position lifecycle events (unique event_id) |
| `position_stop_history` | `id BIGSERIAL` | Stop loss adjustment history |
| `position_tp_history` | `id BIGSERIAL` | Take profit hit history |
| `trade_executions` | `id BIGSERIAL` | Individual trade fills |

### Backtest Tables

| Table | PK | Purpose |
|-------|-----|---------|
| `backtest_runs` | `id TEXT` | Backtest results (config + result JSONB) |
| `session_definitions` | `name TEXT` | Trading session windows (ASIA, LONDON, NEW_YORK) |
| `market_event_snapshots` | `id BIGSERIAL` | Market event snapshots per symbol |

### AI Tables

| Table | PK | Purpose |
|-------|-----|---------|
| `ai_tasks` | `id TEXT` | AI job queue persistence |
| `ai_requests` | `id BIGSERIAL` | AI request audit (model, latency, cost, cache_hit) |
| `ai_analyses` | `id TEXT` | AI analysis results (symbol, task, payload) |
| `ai_news_articles` | `id TEXT` | News articles with classification |
| `ai_news_events` | `id TEXT` | Aggregated news events |
| `ai_news_signals` | `id TEXT` | Per-symbol news signals |
| `ai_signal_traces` | `id TEXT` | AI decision traces per signal |
| `ai_usage_daily` | `(day, model, task)` | Daily usage aggregation |
| `ai_feedback` | `id BIGSERIAL` | User feedback on AI outputs |

## In-Memory Store (STORE)

Defined in `apps/api/app/storage/memory.py:8-211`.

The `MemoryStore` singleton (`STORE`) is the central data hub. Key attributes:

| Attribute | Type | Description |
|-----------|------|-------------|
| `tickers` | `dict[symbol → dict]` | Latest ticker data per symbol |
| `klines` | `dict[symbol → dict[interval → dict]]` | OHLCV kline data |
| `depths` | `dict[symbol → dict]` | Order book depth |
| `deals` | `dict[symbol → list]` | Recent trades |
| `intel` | `list[dict]` | Scored intel rows (sorted by opportunity) |
| `alerts` | `list[dict]` | Alert history (max 500) |
| `signals` | `list[dict]` | Active strategy signals |
| `paper` | `dict` | Paper trading book (positions, closed, equity) |
| `activity` | `dict[symbol → dict[tf → dict]]` | Market activity scores |
| `flow` | `dict[symbol → dict[tf → dict]]` | Capital flow scores |
| `vol_expansion` | `dict[symbol → dict[tf → dict]]` | Volatility expansion data |
| `ai_analyses` | `list[dict]` | AI analysis results (max 400) |
| `ai_traces` | `list[dict]` | AI decision traces (max 400) |
| `ai_usage` | `dict` | Usage counters (spend, requests, cache hits) |
| `_rev` | `int` | Revision counter — incremented on each data update |

## Last Updated

2026-08-26 | @mahdi
