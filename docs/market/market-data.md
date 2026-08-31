# Market data

**Status:** IMPLEMENTED for Ourbit **USDT-M futures** public REST. Spot URL is configured, not used by ingest.

**Provider:** Ourbit (`OURBIT_CONTRACT_REST_URL`, default `https://futures.ourbit.com`). Client: `app/ourbit/rest.py`.

**Live path:** ingest worker poll (tickers ~2s, score ~15s, klines ~60s, depth/deals ~10s). Optional contract WS URL exists; `OURBIT_CONTRACT_WS_ENABLED` default false — **not the ingest path**.

## Inventory

| Stream | Source | Frequency | Historical | Realtime in app | Quality / limits |
|--------|--------|-----------|------------|-----------------|------------------|
| Ticker 24h | `GET` contract ticker | ~2s poll | CH `ticker_snapshots` | STORE + Redis universe | Universe-wide |
| Mark / index / last / bid1/ask1 | ticker fields | same | via ticker CH | yes | Exchange-provided |
| OI | ticker `holdVol` | same | snapshot only | yes | No exchange “OI candle” |
| Funding now | ticker `fundingRate` | same | REST `funding_history` cached in STORE for backtests | current yes; history used in backtest sim | Feature `funding_change` stubbed 0 |
| Futures OHLCV | `kline(symbol, interval)` | ~60s, top N | REST with start/end; **not stored in CH** | STORE.klines | Top `kline_top_n` (50) + unusualVol; 1m watchlist only |
| Order book | `depth` limit 20 | ~10s, top `depth_top_n` (20) | no | STORE.depths | Near-touch only |
| Trade tape | `deals` limit 50 | ~10s, same symbols | no | STORE.deals | Last 50, not a full tape |
| Liquidations | — | — | — | — | **MISSING** / activity `NOT_SUPPORTED` |
| Long/short ratio | — | — | — | — | **MISSING** |
| Spot OHLCV | spot REST URL | — | — | — | **MISSING** (config only) |

## Timeframes (Ourbit interval names)

`Min1, Min5, Min15, Min30, Min60, Hour4, Hour8, Day1` (+ Week1/Month1 in allowlist; not ingested).

Dashboard map: `1m:Min1` … `1d:Day1` (`config.dashboard_kline_map`).

## Latency

- Ticker: poll interval + HTTP RTT (seconds, not millis).
- Features/signals: after ticker cycle overlay; kline-dependent scores wait for enrich.
- Stale gate: `market_data_stale_seconds` (default 30) / risk `stale_seconds`.

## Fallback

- Missing kline TF: MTF `enrich_klines` can aggregate **closed** finer bars (Min1→Min5, …). Partial last group is not aggregated (no look-ahead).
- Missing depth/deals: features UNAVAILABLE or defaults (spread 0, relative_volume 1.0 in **feature** engine — activity does **not** treat missing RVOL as 1.0).

## Data quality behaviors

| Issue | Current behavior |
|-------|------------------|
| Missing candles | Series as returned; strategies fail “unavailable” if bars < 25 for snapshot |
| Duplicate / late ticks | Not deduped beyond last write wins in STORE |
| Timezone | Storage UTC; UI clocks UTC+3:30 (`apps/web/lib/time.ts`) |
| DST | Session windows use IANA zones |
| Exchange outage | Ingest logs; universe goes stale; risk `NO_SIGNAL_DATA_STALE` |

No SKIP/INTERPOLATE/MARK_INVALID policy object — **MISSING** as a named data-quality engine.

Related: [data-quality](../data/data-quality.md), [Ourbit analysis](../ourbit-api-analysis.md).
