# Market data for capital flow

Normalization: Ourbit ticker/kline/depth/deal schema already used by intel. Timestamps UTC. Volume is contract volume on the perpetual. OI is `holdVol`. Funding is the current rate on the ticker.

Do not compare raw Ourbit contract volume to another venue without a later adapter.

Inputs consumed:

- Closed OHLCV per TF (`TF_MAP`)
- Ticker `holdVol`, `fundingRate`, optional `indexPrice`/`fairPrice`
- Depth top-of-book (spread/depth) when present
- Deals list when present (top-N micro ingest only)

As-of clock: `now_ms` on refresh; snapshot `ts_ms` on evaluate/replay.
