# Ourbit API Analysis

Source-of-truth analysis for the Ourbit Trading Intelligence Dashboard.

**Analysis date:** 2026-08-20  
**Rule:** official Ourbit documentation and official Postman/demo repos first. Live probes used only to verify hosts, intervals, and response shapes. No invented endpoints.

## 0. Official sources consulted

| Source | URL | Status on 2026-08-20 |
| --- | --- | --- |
| Spot API (English, V3) | https://ourbitdevelop.github.io/apishortdocs/spot_v3_en/ | Live |
| Generic / spot V2 docs (Chinese) | https://ourbitdevelop.github.io/apidocs/ | Live (spot V2, **not** futures) |
| Contract/Futures docs (prompt URL) | https://ourbitdevelop.github.io/apidocs/contract_en/ | **404** |
| Contract V1 English (guessed path) | https://ourbitdevelop.github.io/apidocs/contract_v1_en/ | **404** |
| Official API demo | https://github.com/ourbitdevelop/ourbit-api-demo | Live (spot REST + **spot** WebSocket only) |
| Official Postman | https://github.com/ourbitdevelop/ourbit-api-postman | Live (`OURBIT V1 contract`, V2 spot, V3) |
| Ourbit support: funding | https://www.ourbit.com/support/articles/13322295212313 | Live (product description, not REST schema) |

**Contract English HTML docs do not exist at the URL in the product brief.** Futures REST is reconstructed from:

1. Official Postman collection `OURBIT V1 contract.postman_collection.json`
2. Live verification against the working host (see §1.2)
3. Response schemas that match the Postman paths 1:1 (same path layout as the widely published MEXC contract V1 API). Schema field names below are those returned by Ourbit live, not assumed.

## 1. API base URLs

### 1.1 Documented

| Product | Documented base | Source |
| --- | --- | --- |
| Spot V3 REST | `https://api.ourbit.com` | Spot V3 English docs |
| Spot V2 REST | `https://www.ourbit.com` | Chinese `apidocs/` (“接入URL”) |
| Spot V3 WebSocket | `wss://wbs.ourbit.com/ws` | Official Python demo `spotV3_websocket_python_demo.py` |
| Contract V1 REST | `{{api_url}}` / `https://contract.ourbit.com` | Official Postman collection + environment |

### 1.2 Live verification (this environment, 2026-08-20)

| Host | DNS | Notes |
| --- | --- | --- |
| `api.ourbit.com` | Resolves | Spot V3 works (`/api/v3/time`, ticker, depth, klines) |
| `wbs.ourbit.com` | Resolves | Spot WS host from official demo |
| `www.ourbit.com` | Resolves | Spot V2 paths `/open/api/v2/...` returned **404** |
| `futures.ourbit.com` | Resolves | **`GET /api/v1/contract/ping` → `{"success":true,"code":0,"data":<ms>}`** |
| `contract.ourbit.com` | **NXDOMAIN** | Official Postman host does **not** resolve here |

**Dashboard default contract REST base:** `https://futures.ourbit.com`  
Override: `OURBIT_CONTRACT_REST_URL`.  
`https://contract.ourbit.com` is accepted only if DNS later recovers; it is **not** the runtime default.

Spot V2 (`/open/api/v2`) is documented but was 404 on both `www.ourbit.com` and `api.ourbit.com`. Dashboard **does not depend on spot V2**. Futures intelligence uses contract V1. Spot V3 is used only as optional cross-check.

### 1.3 Contract WebSocket

Ourbit official HTML and Postman **do not document** a contract WebSocket URL. Official demo only implements spot WS.

Runtime default: `wss://futures.ourbit.com/edge` (same host as live REST, path `/edge` is the only path consistent with this API family). Override: `OURBIT_CONTRACT_WS_URL`.

If handshake fails, dashboard stays on REST polling. No invented channels: only `ping` / `sub.tickers` / `sub.ticker` / `sub.deal` / `sub.depth` / `sub.depth.full` / `sub.kline` / `sub.funding.rate` matching this contract API family. Those methods are **not** in surviving Ourbit HTML; they are optional and disabled until `OURBIT_CONTRACT_WS_ENABLED=true` after ops confirm the handshake.

## 2. Authentication mechanisms

Ourbit publishes **two different** signing schemes. Mixing them fails.

### 2.1 Spot V3 (Binance-like)

**Source:** Spot V3 English docs.

| Item | Value |
| --- | --- |
| Public | No signature |
| Private header | `X-OURBIT-APIKEY: <access key>` |
| Content-Type | `application/json` |
| Signature | HMAC-SHA256(secret, `totalParams`) hex **lowercase only** |
| `totalParams` | query string concatenated with request body |
| Extra query/body | `timestamp` (ms, required), `recvWindow` (optional, default 5000, max 60000) |
| Timing | `timestamp < serverTime + 1000` AND `serverTime - timestamp <= recvWindow` |
| Special | comma and similar in batch values: URL-encode for signing, **uppercase** percent-encoding |

### 2.2 Contract V1 (header HMAC)

**Source:** Official Postman pre-request script + Chinese `apidocs/` signature section (same construction as Postman).

| Item | Value |
| --- | --- |
| Public | No signature |
| Private headers | `ApiKey`, `Request-Time`, `Signature`, `Content-Type: application/json`, optional `Recv-Window` |
| `Request-Time` | 13-digit millisecond timestamp **string** |
| Signature input | `accessKey + requestTime + requestParam` |
| Algorithm | HMAC-SHA256, hex, **not** Base64 |
| GET/DELETE `requestParam` | business params, dictionary order, `key=urlencode(value)` joined by `&`; empty if none |
| POST `requestParam` | raw JSON body string |
| Null params | omit from signature (and from POST body) |
| Path params | do **not** participate in signature |
| Recv window | docs: default 10s, optional header max 60s, not recommended ≥ 30s |

Postman script signs `ApiKey + timestamp + (POST body or query object)`. Production code follows the **documented** sorted-query / raw-JSON rule, not the buggy Postman `objectString += params` coercion.

### 2.3 Keys

- Created in Ourbit personal center: Access key + Secret key + permissions + optional IP bind.
- Spot FAQ: max 30 keys/account; key without IP expires in 90 days; max 10 IPs per key.
- Dashboard requires **read-only** permissions only. Never request trade/withdraw. Never call order-submit or cancel endpoints.

## 3. Required headers (summary)

| API | Public | Private |
| --- | --- | --- |
| Spot V3 | none required | `X-OURBIT-APIKEY`, `Content-Type` |
| Contract V1 | none required | `ApiKey`, `Request-Time`, `Signature`, `Content-Type: application/json` |

## 4. Timestamp requirements

| API | Field | Unit | Window |
| --- | --- | --- | --- |
| Spot V3 | `timestamp` query/body | ms | `recvWindow` default 5000 ms, max 60000 |
| Contract V1 | `Request-Time` header | ms | default ~10s, `Recv-Window` header up to 60s |
| Spot V2 docs | `Request-Time` | docs say “13-digit timestamp” and also “以秒表示” — **internal contradiction**; value examples are milliseconds | 10s default |

Dashboard uses **milliseconds** for all signed clocks, synced from `GET /api/v1/contract/ping` (`data` is server ms) and/or spot `GET /api/v3/time` (`serverTime`).

## 5. Rate limits

### Spot V3 (English docs)

- 429 when exceeded; resume after **10 minutes** (FAQ) if frequency stays below limit.
- IP vs UID independent.
- IP-limited endpoints: 20000 weight / minute **per endpoint**.
- UID-limited endpoints: 240000 / minute **per endpoint**.
- HTTP 403: WAF. HTTP 418/429: `Retry-After` seconds. Repeat 429 → IP ban 2 minutes to 3 days.
- WebSocket: 100 messages/s; max **30 streams per connection**; no subscription → disconnect 30s; subscribed but idle 60s → disconnect; must Pong server Ping.
- Account info: **2 times/s** (endpoint text).
- Max 500 open (not fully filled) orders per account.

### Contract V1

Ourbit HTML does not publish per-contract-endpoint weights. Chinese generic docs: default **20 req/s** if unspecified; 429 on exceed; keyed endpoints limited by account, public by IP.

Dashboard: token bucket per route class, exponential backoff on 429, honor `Retry-After`, never hammer after 429.

### Spot V2 Chinese docs

Default 20/s if unspecified.

## 6. Pagination

| Surface | Mechanism |
| --- | --- |
| Spot V3 orders/trades | `startTime`, `endTime`, `limit` (default 500, max 1000). `allOrders`: default last 24h, max 7 days. `myTrades`: max 1 month via API |
| Contract history (funding, risk reverse, orders, positions, transfers, deals) | `page_num` (default 1), `page_size` (typically default 20, max 100 or 1000 depending on endpoint). Response: `pageSize`, `totalCount`, `totalPage`, `currentPage`, `resultList` |
| Contract kline | `start`/`end` **seconds**. Max **2000** bars per request (API-family docs; live returns large arrays) |

## 7. Public vs private

| Class | Auth | Used in dashboard |
| --- | --- | --- |
| Contract market (`/api/v1/contract/*` except `/private/*`) | Public | Yes — core intel |
| Spot V3 market (`/api/v3/*` unsigned) | Public | Optional |
| Contract `/api/v1/private/*` | Signed | Optional read-only |
| Spot V3 account/orders/trades | Signed | Optional read-only |
| Contract order submit/cancel/plan/stop mutations | Signed trade | **Never called** |

## 8. Error codes

### Spot V3 HTTP

4xx malformed; 403 WAF; 429 rate limit; 5xx exchange-side — **do not treat 5xx as proven failure** (execution unknown).

### Spot V3 body codes (docs)

Includes `-2011`, `26`, `400`, `401`, `403`, `429`, `500`, `503`, `504`, `602`, `10001`…`140002`, `700001`–`700008`, `730000`–`730707`. Duplicate codes exist (`730001`/`730002` listed twice with different text).

### Contract live / family

Envelope: `{ "success": bool, "code": int, "data": ..., "message"?: string }`.  
Success: `success=true`, `code=0`.  
Live invalid kline interval: `success=false`, `code=600` (parameter error).

Family codes (not re-listed in Ourbit HTML): `0` success, `401` unauthorized, `402` key expired, `406` IP not whitelisted, `510` frequency, `513` time window, `600` parameter, `602` verify failed, `701`–`704` permission classes, `1001` contract does not exist, etc.

## 9. Known inconsistencies in official documentation

1. **Prompt URL `.../apidocs/contract_en/` is 404.** No English contract HTML on GitHub Pages.
2. **Postman host `contract.ourbit.com` NXDOMAIN.** Live host: `futures.ourbit.com`.
3. **Postman copy-paste bugs** (same collection, wrong URLs reused):
   - `DepthBySymbol` URL is `support_currencies` (not depth).
   - `IndexPriceBySymbol`, `FairPriceBySymbol`, `FundingRateBySymbol` URLs are `depth_commits/BTC_USDT/20`.
   - `OpenPositions` and `FundingRecords` URLs are `history_positions`.
   - `ExternalByExternalOid` URL is `history_orders`.
4. **Postman kline `start`/`end` for last-price kline uses 13-digit ms** (`1609992674000`); index/fair kline comments and MEXC-family docs use **seconds**. Live Ourbit last-price kline accepted `interval=Min15` without times. Dashboard sends **seconds** for `start`/`end`.
5. **Spot V3 kline enum vs live:** docs list `1m,5m,15m,30m,60m,4h,1d,1W,1M`. Live `1h` and `1W` → `{"msg":"Invalid interval.","code":-1121}`. Working: `1m,5m,15m,30m,60m,4h,8h,1d`. **8h works live but is absent from the spot V3 enum list.**
6. **Spot V2 Chinese kline enum** includes `1m…60m,4h,1d,1M` — no `8h`, uses `60m` not `1h`.
7. **Spot V2 ticker** documents `symbol` as mandatory, but the sample is an **array** (all tickers). Live V2 ticker 404 in this environment.
8. **Spot V2 `Request-Time` described as seconds and as 13-digit ms** in the same paragraph.
9. **Spot `myTrades` response table** names `isBuyerMaker` while sample uses `isBuyer` / `isMaker`.
10. **Spot `allOrders` table** typo `origOty`.
11. **Spot V2 docs are not futures.** Using them for BTW_USDT perpetuals is wrong.
12. **Contract WS** undocumented by Ourbit. Optional only.
13. **Spot FAQ** says 429 cools down for 10 minutes; limits section describes `Retry-After` and escalating IP bans. Implement both.

## 10. WebSocket reconnect behavior (documented)

### Spot V3 FAQ / limits

- No valid subscription: disconnect in **30s**.
- Subscribed, no traffic: disconnect in **60s**.
- Must reply **Pong** to server **Ping**.
- Max **30 channels** per connection; extra subscriptions invalid.
- >100 msg/s: disconnect; repeat → possible IP ban.

Dashboard reconnect: exponential backoff 1s–60s, jitter, resubscribe, never log listenKey/signature.

### Contract WS

Not documented by Ourbit. If enabled: send `{"method":"ping"}` every 10–20s; family docs say disconnect if no ping within 1 minute.

## 11. API limitations (operational)

- Contract ticker-all: **714** symbols on 2026-08-20 (live).
- Depth `limit` is “tier”; live `limit=5` returns 5 levels. Each level: `[price, volume, orderCount]`.
- Deals `limit` max 100 (family docs). `T`: 1 buy, 2 sell.
- Kline contract intervals (Postman comment + live Min15): `Min1, Min5, Min15, Min30, Min60, Hour4, Hour8, Day1, Week1, Month1`. Spot-style `1h`/`1d` rejected (`code=600`).
- Dashboard **must not hard-code** intervals: fetch/allow-list from config + reject API `code=600` / spot `-1121`.
- Private history windows are short; do not assume years of API history.
- `risk_reverse` with `symbol` still returned **many symbols** live (query may be ignored). Filter client-side.
- Never store secrets in the frontend. Private calls only from backend.

## 12. Endpoint catalog

Rate-limit column: **official number if documented**, else `unspecified (treat as ≤20/s, backoff on 429)`.

Caching/persistence are **dashboard** strategies, not exchange features.

---

### 12.1 Contract V1 — market (public)

Base: `https://futures.ourbit.com` (live). Postman: `https://contract.ourbit.com` (stale DNS).

#### Ping / server time

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/ping` |
| Method | GET |
| Auth | Public |
| Parameters | none |
| Response | `{success, code, data}` `data` = server time **ms** |
| Rate limit | unspecified |
| Purpose | Clock sync, health |
| Module | Market Service |
| Caching | 1s memory |
| Persistence | none |

#### Contract detail / metadata

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/detail` |
| Method | GET |
| Auth | Public |
| Parameters | `symbol` string optional |
| Response | object or list. Live BTW_USDT fields include: `symbol`, `displayName`, `displayNameEn`, `positionOpenType`, `baseCoin`, `quoteCoin`, `settleCoin`, `contractSize`, `minLeverage`, `maxLeverage`, `priceScale`, `volScale`, `amountScale`, `priceUnit`, `volUnit`, `minVol`, `maxVol`, `takerFeeRate`, `makerFeeRate`, `state`, … |
| Rate limit | unspecified |
| Purpose | Tick size, qty precision, status, leverage bounds, contract size |
| Module | Market Service, Feature Engine (liquidity scaling) |
| Caching | Redis 300s |
| Persistence | Postgres `contracts` upsert |

#### Support currencies

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/support_currencies` |
| Method | GET |
| Auth | Public |
| Parameters | none |
| Response | `data: ["USDT"]` live |
| Rate limit | unspecified |
| Purpose | Settlement currencies |
| Module | Market Service |
| Caching | 1h |
| Persistence | optional |

#### Depth

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/depth/{symbol}` |
| Method | GET |
| Auth | Public |
| Parameters | path `symbol`; query `limit` optional |
| Response | `data.asks/bids`: `[price, volume, orderCount][]`, `version`, `timestamp` |
| Rate limit | unspecified |
| Purpose | Spread, near-mid liquidity, book imbalance |
| Module | Market Service, Feature Engine (liquidity + order-flow) |
| Caching | Redis 1–2s |
| Persistence | ClickHouse sampled snapshots |

**Postman name `DepthBySymbol` is wrong URL.** Live path above verified.

#### Depth commits (snapshots)

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/depth_commits/{symbol}/{limit}` |
| Method | GET |
| Auth | Public |
| Parameters | path symbol, path limit |
| Response | list of `{asks,bids,version}` |
| Rate limit | unspecified |
| Purpose | Incremental-depth recovery / integrity |
| Module | Market Service (WS repair, optional) |
| Caching | none |
| Persistence | none by default |

#### Index price

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/index_price/{symbol}` |
| Method | GET |
| Auth | Public |
| Parameters | path `symbol` |
| Response | `{symbol, indexPrice, timestamp}` |
| Rate limit | unspecified |
| Purpose | Index vs last (basis) |
| Module | Market Service, Feature Engine |
| Caching | 2s |
| Persistence | ClickHouse |

#### Fair price

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/fair_price/{symbol}` |
| Method | GET |
| Auth | Public |
| Parameters | path `symbol` |
| Response | `{symbol, fairPrice, timestamp}` |
| Rate limit | unspecified |
| Purpose | Mark/fair vs last |
| Module | Market Service, Feature Engine |
| Caching | 2s |
| Persistence | ClickHouse |

#### Funding rate (current)

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/funding_rate/{symbol}` |
| Method | GET |
| Auth | Public |
| Parameters | path `symbol` |
| Response | `{symbol, fundingRate, maxFundingRate, minFundingRate, collectCycle, nextSettleTime, timestamp}` live BTC: cycle 8h, cap ±0.002 |
| Rate limit | unspecified |
| Purpose | Funding score / extremes |
| Module | Market Service, Feature Engine |
| Caching | 15s |
| Persistence | ClickHouse + history table |

**Postman URL for this name is wrong** (`depth_commits`). Live path verified.

#### Last-price kline

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/kline/{symbol}` |
| Method | GET |
| Auth | Public |
| Parameters | path `symbol`; `interval`; `start` seconds optional; `end` seconds optional |
| Response | `{time[], open[], close[], high[], low[], vol[], amount[]}` parallel arrays |
| Rate limit | unspecified |
| Purpose | Realized vol, momentum, trend, volume anomaly, persistence |
| Module | Market Service, Feature Engine |
| Caching | Redis keyed by symbol+interval, TTL = min(interval/3, 30s) for unfinished bar |
| Persistence | ClickHouse `klines` ReplacingMergeTree |

Supported intervals (do not hard-code as the only possible set; this is the documented allow-list):  
`Min1, Min5, Min15, Min30, Min60, Hour4, Hour8, Day1, Week1, Month1`.

Map from dashboard labels: 1m→Min1, 5m→Min5, 15m→Min15, 30m→Min30, 1h→Min60, 4h→Hour4, 8h→Hour8, 1d→Day1.

#### Index-price kline

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/kline/index_price/{symbol}` |
| Method | GET |
| Auth | Public |
| Parameters | same as last-price kline |
| Response | same array envelope |
| Rate limit | unspecified |
| Purpose | Index trend vs last |
| Module | Feature Engine |
| Caching | 30s |
| Persistence | ClickHouse |

#### Fair-price kline

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/kline/fair_price/{symbol}` |
| Method | GET |
| Auth | Public |
| Parameters | same as last-price kline |
| Response | same array envelope |
| Rate limit | unspecified |
| Purpose | Fair/mark trend |
| Module | Feature Engine |
| Caching | 30s |
| Persistence | ClickHouse |

#### Deals / trades

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/deals/{symbol}` |
| Method | GET |
| Auth | Public |
| Parameters | path `symbol`; `limit` optional max 100 |
| Response | `{p, v, T, O, M, t}` price, volume, side 1/2, open-flag, self-trade, time ms |
| Rate limit | unspecified |
| Purpose | Buy/sell aggression, trade count, order-flow |
| Module | Market Service, Feature Engine |
| Caching | 1s |
| Persistence | ClickHouse `trades` (capped retention) |

#### Ticker

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/ticker` |
| Method | GET |
| Auth | Public |
| Parameters | `symbol` optional. Omit = **all** (714 live) |
| Response | Live fields: `contractId, symbol, lastPrice, bid1, ask1, volume24, amount24, holdVol, lower24Price, high24Price, riseFallRate, riseFallValue, indexPrice, fairPrice, fundingRate, maxBidPrice, minAskPrice, timestamp, riseFallRates {zone,r,v,r7,r30,r90?}, riseFallRatesOfTimezone` |
| Rate limit | unspecified; **primary poll**, 1–2s for all-tickers |
| Purpose | Universe ranking seed, 24h range, OI (`holdVol`), funding snapshot, 7d/30d return (`r7`,`r30`) |
| Module | Market Service, Feature Engine, Dashboard |
| Caching | Redis 1–2s |
| Persistence | ClickHouse `ticker_snapshots` |

`riseFallRates.r7` / `r30` are **undocumented extras** in live JSON. Used as features; labeled `exchange_provided`, not invented.

#### Risk reverse (insurance)

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/risk_reverse` |
| Method | GET |
| Auth | Public |
| Parameters | Postman has optional `symbol`; live still returned many rows |
| Response | `{symbol, currency, available, timestamp}[]` |
| Rate limit | unspecified |
| Purpose | Insurance-fund context |
| Module | Market Service |
| Caching | 60s |
| Persistence | ClickHouse / Postgres snapshot |

#### Risk reverse history

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/risk_reverse/history` |
| Method | GET |
| Auth | Public |
| Parameters | `symbol` required, `page_num`, `page_size` |
| Response | paginated `resultList` with `available`, `snapshotTime` |
| Rate limit | unspecified |
| Purpose | Insurance trend |
| Module | Market Service |
| Caching | 5 min |
| Persistence | on demand |

#### Funding rate history

| Field | Value |
| --- | --- |
| Endpoint | `/api/v1/contract/funding_rate/history` |
| Method | GET |
| Auth | Public |
| Parameters | `symbol`, `page_num`, `page_size` |
| Response | `{symbol, fundingRate, settleTime, collectCycle}` |
| Rate limit | unspecified |
| Purpose | Funding z-score vs history |
| Module | Feature Engine |
| Caching | 60s |
| Persistence | ClickHouse `funding_history` |

---

### 12.2 Contract V1 — private read (optional)

All: HMAC header scheme. **Trade-write endpoints exist in Postman and are implemented as hard-denied in the adapter.**

Correct paths (Postman name vs actual path; Postman bugs noted):

| Endpoint | Method | Auth | Parameters | Purpose | Module | Cache | Persist |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `/api/v1/private/account/assets` | GET | Private | none | Balances | Account | 5s user | Postgres optional snapshot |
| `/api/v1/private/account/asset/{currency}` | GET | Private | path currency | Single asset | Account | 5s | optional |
| `/api/v1/private/account/transfer_record` | GET | Private | `currency,state,type,page_num,page_size` | Transfers | Account | none | on demand |
| `/api/v1/private/position/list/history_positions` | GET | Private | `symbol,type,page_num,page_size` | Historical positions | Account | none | on demand |
| `/api/v1/private/position/open_positions` | GET | Private | `symbol` optional | Open positions | Account | 3s | optional. **Postman OpenPositions URL is wrong** |
| `/api/v1/private/position/funding_records` | GET | Private | paginated + symbol | Account funding | Account | none | **Postman FundingRecords URL is wrong** |
| `/api/v1/private/order/list/open_orders/{symbol}` | GET | Private | `page_num,page_size` | Open orders | Account | 3s | optional |
| `/api/v1/private/order/list/history_orders` | GET | Private | `page_num,page_size,states,category,start_time,end_time,side,symbol` | Order history | Account | none | on demand |
| `/api/v1/private/order/external/{symbol}/{external_oid}` | GET | Private | path | Lookup by client id | Account | none | **Postman URL is wrong** |
| `/api/v1/private/order/get/{order_id}` | GET | Private | path | Order by id | Account | none | none |
| `/api/v1/private/order/batch_query` | GET | Private | `order_ids` comma, max 50 | Batch orders | Account | none | none |
| `/api/v1/private/order/deal_details/{order_id}` | GET | Private | path | Fills for order | Account | none | on demand |
| `/api/v1/private/order/list/order_deals` | GET | Private | `symbol,page_num,page_size,start_time,end_time` | Account deals | Account | none | on demand |
| `/api/v1/private/planorder/list/orders` | GET | Private | filters + paging | Plan orders | Account | 5s | optional |
| `/api/v1/private/stoporder/list/orders` | GET | Private | filters + paging | Stop orders | Account | 5s | optional |
| `/api/v1/private/account/risk_limit` | GET | Private | none | Risk limit | Account | 60s | optional |
| `/api/v1/private/account/tiered_fee_rate` | GET | Private | `symbol` | Fee tier | Account | 60s | optional |
| `/api/v1/private/position/leverage` | GET | Private | `symbol` | Leverage | Account | 10s | optional |
| `/api/v1/private/position/position_mode` | GET | Private | — | Position mode | Account | 30s | optional. **Postman PositionMode URL wrongly points at leverage** |

Rate limit: unspecified / 429. Permission errors `701`–`704` / `700007`.

**Hard-deny list (present in Postman, never called):**

- `POST /api/v1/private/order/submit`
- `POST /api/v1/private/order/cancel`
- `POST /api/v1/private/order/cancel_with_external`
- `POST /api/v1/private/order/cancel_all`
- `POST /api/v1/private/planorder/place|cancel|cancel_all`
- `POST /api/v1/private/stoporder/cancel|cancel_all|change_price|change_plan_price`
- `POST /api/v1/private/position/change_margin|change_leverage|change_position_mode`

---

### 12.3 Spot V3 — public (optional)

Base: `https://api.ourbit.com`

Live-verified:

| Endpoint | Method | Auth | Parameters | Response | Rate | Purpose | Module | Cache | Persist |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `/api/v3/time` | GET | Public | none | `{serverTime}` ms | unspecified | Clock | Market | 1s | none |
| `/api/v3/ticker/24hr` | GET | Public | `symbol` | last, 24h high/low, volume, priceChangePercent, bid/ask | weight in docs incomplete; 429 applies | Spot cross-check | Market | 2s | optional |
| `/api/v3/depth` | GET | Public | `symbol`, `limit` | `bids/asks` `[price,qty]`, `lastUpdateId`, `timestamp` | unspecified | Spot book | Market | 1s | optional |
| `/api/v3/klines` | GET | Public | `symbol`, `interval`, `limit` | `[openTime, open, high, low, close, volume, closeTime, quoteVolume]` | unspecified | Spot candles | Market | by interval | optional |
| `/api/v3/exchangeInfo` | GET | Public | none | symbols, filters, `rateLimits: []` live | unspecified | Spot metadata | Market | 300s | optional |

Docs also describe signed `GET /api/v3/account` (weight IP 10, **2/s**), `GET /api/v3/allOrders`, `GET /api/v3/myTrades`. Dashboard may expose them read-only if spot keys exist; futures intel does not require them.

Spot WS (official demo): `SUBSCRIPTION` with `spot@public.deals.v3.api@BTCUSDT` etc.; ping `{"method":"ping"}` every 30s in demo.

---

### 12.4 Spot V2 — documented, not used

Chinese `apidocs/` lists `/open/api/v2/market/symbols|ticker|depth|deals|kline`, `/open/api/v2/common/timestamp|ping`, account/order private routes. Live 404 on 2026-08-20. **Out of runtime path.** Recorded so we do not silently “fall back” to invented hosts.

## 13. WebSocket streams (spot, official)

| Stream (demo comments) | Auth | Purpose |
| --- | --- | --- |
| `spot@public.deals.v3.api@{symbol}` | Public | Trades |
| `spot@public.kline.v3.api@{symbol}@{interval}` | Public | Kline |
| `spot@public.increase.depth.v3.api@{symbol}` | Public | Incremental depth |
| `spot@public.limit.depth.v3.api@{symbol}@{levels}` | Public | Partial depth |
| `spot@public.bookTicker.v3.api@{symbol}` | Public | BBO |
| `spot@private.account.v3.api` | listenKey | Account |
| `spot@private.orders.v3.api` | listenKey | Orders |
| `spot@private.deals.v3.api` | listenKey | Fills |

Reconnect: new connection + resubscribe; private needs listenKey refresh (demo: POST/PUT/DELETE listenKey on spot V3 — **not implemented in dashboard unless documented methods are wired later from spot V3 HTML**). Futures dashboard does not require spot WS.

## 14. Mapping to product modules

| Product need | Exchange source |
| --- | --- |
| Symbols, tick/qty, status, leverage | `detail` |
| Last, 24h high/low/volume/change | `ticker` |
| Multi-day unusual vol (BTW_USDT) | `ticker.riseFallRates` + `kline` Min60/Hour4/Day1 + 24h range |
| Klines 1m–1d | contract intervals above; skip unsupported |
| Order book / spread / imbalance | `depth` |
| Trades / aggression | `deals` (`T`) |
| Funding current + history | `funding_rate`, `funding_rate/history` |
| Index / fair / mark | `index_price`, `fair_price`, ticker fields, kline variants |
| Risk reverse | `risk_reverse` (+ history) |
| Account (optional) | private GET list in §12.2 |

## 15. Conflicts vs this product prompt

| Prompt assumption | Finding | Adaptation |
| --- | --- | --- |
| `apidocs/contract_en/` exists | 404 | Use Postman + live `futures.ourbit.com` |
| Contract host implied as docs | `contract.ourbit.com` dead | Default `futures.ourbit.com` |
| Spot-style `1h` kline | Invalid on both spot (`-1121`) and contract (`600`) | Use `60m` / `Min60` |
| `1W` spot kline | Invalid live | Do not request; `Week1` only on contract if needed |
| Hard-code intervals | Docs disagree with live | Config allow-list + error handling |
| Always use WebSocket | Contract WS undocumented | REST primary |
| Spot V2 market | 404 | Unused |

## 16. Security notes for implementers

- Secrets: `OURBIT_API_KEY`, `OURBIT_API_SECRET` on backend only.
- Never log secret, signature, `ApiKey` header values, or signed private payloads.
- Mask keys in audit logs (`ob_…****abcd`).
- Browser never calls Ourbit private URLs.
- Read-only key recommended; adapter refuses write paths even if key has trade permission.
