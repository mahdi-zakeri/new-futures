# Event flow

Not a Kafka bus. In-process + Redis pubsub `intel` message `"updated"`.

1. Ticker poll → put_tickers → score_universe → emit_alerts → Redis universe
2. Kline enrich → put_kline → refresh_activity → activity events merged into alerts
3. `_trading_overlay` → evaluate_universe → advance_store (lifecycle) → paper marks → cache_trading → `on_market_tick` AI
4. WS `/ws/markets`, `/ws/alerts`, `/v1/intel/ws` push on STORE `_rev`

Activity is not a separate websocket.
