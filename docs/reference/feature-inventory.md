# Feature inventory

Source: `apps/api` + `apps/web`, August 2026. Owner: unassigned.

Legend — Status: IMPLEMENTED | PARTIALLY_IMPLEMENTED | EXPERIMENTAL | PLANNED | MISSING | DEPRECATED  
Realtime = worker/API live path. Historical = stored series. Backtest/Replay columns = that engine can consume it.

| ID | Feature | Category | Status | Description | Backend | Frontend | API | DB | Realtime | Historical | Backtest | Replay | Strategy | Rule | AI | Deps | Risk | Priority | Maturity | Docs |
|----|---------|----------|--------|-------------|---------|----------|-----|----|----------|------------|----------|--------|----------|------|----|------|------|----------|----------|------|
| F01 | Futures ticker universe | Market data | IMPLEMENTED | Ourbit contract ticker poll | ingest, rest.py | /markets | /markets | CH tickers | Y | PARTIAL | Y via last kline | Y | N | N | context | Ourbit | L | P0 | high | [market-data](../market/market-data.md) |
| F02 | Spot OHLCV | Market data | MISSING | Spot URL unused | — | — | — | — | N | N | N | N | N | N | N | — | L | P4 | none | |
| F03 | Futures OHLCV | Market data | IMPLEMENTED | Top-N + unusualVol; 1m watchlist | ingest | /chart | /candles | CH DDL only | Y | PARTIAL | Y | Y | Y | Y | compact OHLC | Ourbit | L | P0 | high | |
| F04 | Trades tape | Market data | PARTIALLY_IMPLEMENTED | Last 50 deals | ingest | symbol | /trades | N | Y | N | N | N | micro | N | N | Ourbit | L | P2 | med | |
| F05 | Order book | Market data | PARTIALLY_IMPLEMENTED | Depth 20, top 20 symbols | ingest | chart | /orderbook | N | Y | N | N | N | spread | Y | N | Ourbit | M | P1 | med | |
| F06 | Funding now | Market data | IMPLEMENTED | ticker + /funding | ingest | /funding | /funding | N | Y | PARTIAL REST | stub | stub | warn | Y | context | Ourbit | L | P1 | med | [funding](../market/funding.md) |
| F07 | Funding history in features | Market data | PARTIALLY_IMPLEMENTED | client exists; features stub 0/50 | rest.py | /funding | /funding | N | N | REST | N | N | N | N | N | Ourbit | L | P1 | low | |
| F08 | Open interest snapshot | Market data | IMPLEMENTED | holdVol | ticker | markets | intel | CH via ticker | Y | snapshot | N | N | N | N | context | Ourbit | L | P1 | med | [oi](../market/open-interest.md) |
| F09 | OI velocity | Market data | PARTIALLY_IMPLEMENTED | activity_oi_prev | activity | /activity | activity | mem | PARTIAL | N | N | N | optional | Y | oi_change | F08 | L | P1 | low | |
| F10 | Liquidations | Market data | MISSING | NOT_SUPPORTED component | activity schema | board empty | empty board | N | N | N | N | N | N | N | N | Ourbit? | H | P2 | none | [liq](../market/liquidations.md) |
| F11 | Mark/index/fair | Market data | IMPLEMENTED | ticker fields | domain | markets | markets | CH | Y | PARTIAL | N | N | N | N | context | Ourbit | L | P3 | high | |
| F12 | Long/short ratio | Market data | MISSING | — | — | — | — | — | N | N | N | N | N | N | N | — | L | P4 | none | |
| F13 | Opportunity scoring | Scanner | IMPLEMENTED | 0–100 cross-section | engine.py | /scanner | rankings | mem+Redis | Y | N | N | N | overlay scores | N | context | F01 F03 | L | P0 | high | [scanner](../market/market-scanner.md) |
| F14 | Scanner sorts | Scanner | IMPLEMENTED | overall…breakouts+signal | STORE.rankings | /scanner | scanner | mem | Y | N | N | N | N | N | N | F13 | L | P0 | high | |
| F15 | Gainers/losers board | Scanner | PARTIALLY_IMPLEMENTED | change24h on row | intel | markets | markets | mem | Y | N | N | N | N | N | N | F01 | L | P3 | med | |
| F16 | Activity score | Activity | IMPLEMENTED | per-TF closed bar | activity/ | /activity | /activity | mem+Redis | Y | ring | optional gate | via snap | optional | Y | context | F03 | L | P0 | high | [activity](../market/market-activity.md) |
| F17 | Activity boards | Activity | IMPLEMENTED | board= filters | rank.py | /activity | /activity | mem | Y | N | N | N | N | N | N | F16 | L | P0 | high | |
| F18 | Activity matrix | Activity | IMPLEMENTED | 1m–1d columns | engine.matrix_for | /activity /watchlists | /matrix | mem | Y | N | N | N | N | N | N | F16 | L | P1 | med | |
| F19 | Activity acceleration/breakout | Activity | IMPLEMENTED | events + optional strategy keys | events.py | markers | /events | mem | Y | N | Y if keyed | Y | optional | Y | stamp fields | F16 | L | P1 | med | |
| F20 | Session-aware activity | Activity | PARTIALLY_IMPLEMENTED | UNAVAILABLE until cache | score.py | filter session | query | mem | PARTIAL | N | N | N | N | N | N | F16 sessions | L | P2 | low | |
| F21 | Indicators RSI/EMA/ATR/BB | Features | IMPLEMENTED | compute_features | features.py | chart EMAs | /features | N | Y | via klines | Y | Y | Y | Y | allowlist | F03 | L | P0 | high | [indicators](../market/indicators.md) |
| F22 | MACD / ADX-like | Features | IMPLEMENTED | analytics engine | engine.py | scores | scores | N | Y | Y | N | N | opportunity | N | allowlist | F03 | L | P2 | med | |
| F23 | VWAP / Stochastic | Features | MISSING | — | — | — | — | — | N | N | N | N | N | N | N | — | L | P3 | none | |
| F24 | Relative volume | Volume | IMPLEMENTED | feature default 1.0 if SMA0; activity UNAVAILABLE | features + activity | /activity | both | N | Y | Y | Y | Y | min_relative_volume | Y | context | F03 | M | P0 | high | [volume](../market/volume.md) |
| F25 | Volatility ratio / ATR | Volatility | IMPLEMENTED | | features | /activity | features | N | Y | Y | Y | Y | continuation | Y | context | F03 | L | P0 | high | |
| F26 | Market structure BOS/CHOCH | Structure | MISSING | | — | — | — | — | N | N | N | N | N | N | N | — | L | P3 | none | [structure](../market/market-structure.md) |
| F27 | Breakout_up / range high | Structure | IMPLEMENTED | closed lookback | features | chart S/R separate | features | N | Y | Y | Y | Y | momentum | Y | N | F03 | L | P0 | high | |
| F28 | Client S/R | Structure | IMPLEMENTED | UI only | — | /chart | — | N | Y | N | N | N | N | N | N | candles | L | P2 | med | |
| F29 | MTF alignment | MTF | IMPLEMENTED | slice_completed | mtf.py | continuation | snapshot | N | Y | Y | Y | Y | continuation | Y | compact TFs | F03 | L | P0 | high | [mtf](../market/multi-timeframe.md) |
| F30 | Sessions Asia/LN/NY | Sessions | IMPLEMENTED | IANA DST | sessions.py | /sessions | /sessions | N | Y | Y | Y | Y | allowlist | Y | N | clock | L | P0 | high | [sessions](../market/sessions.md) |
| F31 | Regime tags | Regime | IMPLEMENTED | ema_trend + tags | regime.py | tags | intel | mem | Y | via backtest bucket | Y | Y | filters | Y | context | F21 | L | P0 | high | [regime](../market/market-regime.md) |
| F32 | Accumulation/distribution | Regime | MISSING | | — | — | — | — | N | N | N | N | N | N | N | — | L | P4 | none | |
| F33 | Catalog strategies | Strategy | IMPLEMENTED | 4 ids | strategies.py | /strategies | /strategies | mem | Y | Y | Y | Y | Y | Y | N | F21 F29 F30 | M | P0 | high | [overview](../strategy/overview.md) |
| F34 | Custom AND builder | Rule builder | PARTIALLY_IMPLEMENTED | no OR/NOT | custom_builder | /strategies | POST strategies | mem | Y | Y | Y | Y | Y | Y | N | F21 | M | P1 | med | [rule-builder](../strategy/rule-builder.md) |
| F35 | Nested rule groups | Rule builder | MISSING | | — | — | — | — | N | N | N | N | N | N | N | — | L | P3 | none | |
| F36 | Strategy version workflow | Versioning | PARTIALLY_IMPLEMENTED | string versions; PG unused | versions.py | — | backtest JSON | PG DDL | N | N | snapshot JSON | N | Y | N | N | F33 | M | P1 | low | |
| F37 | Signal lifecycle | Signals | IMPLEMENTED | CREATED…CLOSED | lifecycle.py | /signals | /signals | mem+Redis | Y | N | N | Y | consumes | N | stamp | F33 F40 | H | P0 | high | [signal-engine](../signals/signal-engine.md) |
| F38 | Signal validation | Signals | IMPLEMENTED | hard/soft | lifecycle_validate | /signals/id | /validation | mem | Y | N | N | Y | N | Y | N | F37 F40 | H | P0 | high | |
| F39 | Decision traces | Signals | PARTIALLY_IMPLEMENTED | replay + reasons | replay.py | /replay | /decision-traces | mem | PARTIAL | N | N | Y | Y | Y | optional | F37 | L | P1 | med | |
| F40 | Risk engine | Risk | IMPLEMENTED | RiskConfig | risk.py | implicit | policy | N | Y | N | Y | Y | size | N | cannot skip | F01 | H | P0 | high | [risk](../trading/risk-management.md) |
| F41 | TP/SL/trail/BE | Exit | IMPLEMENTED | lifecycle + geometry | lifecycle_hits | chart | signals | mem | Y | N | simpler | Y | continuation cfg | N | N | F40 | H | P0 | high | [exit](../trading/exit.md) |
| F42 | Paper trading | Paper | IMPLEMENTED | simulated book | paper.py | /portfolio | /paper | mem+Redis | Y | N | N | Y | fills | N | optional block | F37 F40 | M | P0 | high | [paper](../trading/paper.md) |
| F43 | Live execution | Execution | MISSING | denied write paths | config | — | — | — | N | N | N | N | N | N | forbidden | — | H | P4 | none | [boundary](../trading/live-boundary.md) |
| F44 | Historical replay | Replay | IMPLEMENTED | closed candles | replay.py | /replay | /replay | mem | N | Y | N | Y | Y | Y | N | F03 F37 | M | P0 | high | [replay](../backtesting/historical-replay.md) |
| F45 | Tick replay | Replay | MISSING | field unused | ReplayConfig | — | — | — | N | N | N | N | N | N | N | — | L | P4 | none | |
| F46 | Backtest | Backtest | IMPLEMENTED | bar fills | backtest.py | /backtests | /backtests | mem | N | Y | Y | N | Y | Y | N | F03 F33 F40 | M | P0 | high | [overview](../backtesting/overview.md) |
| F47 | Walk-forward | Backtest | IMPLEMENTED | is/oos bars | walk_forward | API/UI PARTIAL | POST walk-forward | mem | N | Y | Y | N | Y | Y | N | F46 | M | P1 | med | |
| F48 | Ablation | Backtest | IMPLEMENTED | continuation switches | ablation | API | POST ablation | mem | N | Y | Y | N | Y | Y | N | F46 | L | P1 | med | |
| F49 | Param sweep / sensitivity | Optimization | PARTIALLY_IMPLEMENTED | not Bayesian | param_sweep, sensitivity | API | POST | mem | N | Y | Y | N | Y | Y | N | F46 | M | P2 | med | |
| F50 | Monte Carlo | Robustness | MISSING | | — | — | — | — | N | N | N | N | N | N | N | — | M | P3 | none | |
| F51 | Strategy comparison job | Compare | PARTIALLY_IMPLEMENTED | /compare | trading.py | /backtests | /compare | mem | N | Y | Y | N | Y | N | N | F46 F42 | L | P2 | low | |
| F52 | Prediction/forecast | Prediction | MISSING | predict() is None | intelligence.py | — | — | — | N | N | N | N | N | N | N | — | H | P4 | none | [prediction](../prediction/overview.md) |
| F53 | News intelligence | News | IMPLEMENTED | RSS/Atom rules | app/news | /news /ai | /api/v1/news | mem | Y | Y | Y | Y | Y | Y | Y | net | M | P0 | high | [news](../intelligence/news/overview.md) |
| F54 | AI analysis sidecar | AI | IMPLEMENTED | OpenRouter | app/ai | /ai | /ai/* | mem | Y | N | N | N | context | N | Y | key | M | P1 | med | [ai](../intelligence/ai.md) |
| F55 | AI cost caps | AI ops | IMPLEMENTED | daily USD + RPM | budget.py | /system /ai | /ai/cost | mem | Y | N | N | N | N | N | Y | F54 | L | P1 | med | [cost](../operations/cost-management.md) |
| F56 | Alerts intel+activity | Alerts | IMPLEMENTED | UI+WS | alerts.py + events.py | /alerts | /alerts /ws/alerts | mem+Redis | Y | N | N | N | N | N | N | F13 F16 | L | P0 | high | |
| F57 | Telegram/email alerts | Alerts | MISSING | | — | — | — | — | N | N | N | N | N | N | N | — | L | P4 | none | |
| F58 | Watchlists | Watchlist | IMPLEMENTED | memory; 1m klines | STORE | /watchlists | /watchlists | PG unused | Y | N | N | N | N | N | N | F03 | L | P1 | med | |
| F59 | Watchlist activity cols | Watchlist | IMPLEMENTED | matrix fetch | — | /watchlists | /matrix | mem | Y | N | N | N | N | N | N | F18 F58 | L | P1 | med | |
| F60 | Chart intelligence | Chart | IMPLEMENTED | overlays+markers | — | /chart | candles, markers | N | Y | N | N | Y | N | N | markers | F03 F37 F54 F16 | L | P0 | high | [charts](../frontend/charts.md) |
| F61 | Event studies / analogues | Research | IMPLEMENTED | Euclidean analogues | research.py | /research | /research | N | N | Y | N | N | N | predicates | N | F03 | L | P2 | med | |
| F62 | Experiment registry | Experiments | MISSING | | — | — | — | PG DDL | N | N | N | N | N | N | N | — | L | P2 | none | |
| F63 | Dataset versioning | Data | MISSING | | — | — | — | — | N | N | N | N | N | N | N | — | M | P1 | none | |
| F64 | Postgres persist runtime | Storage | PARTIALLY_IMPLEMENTED | DDL, no INSERTs | init.sql | — | health | PG | N | N | N | N | N | N | N | — | M | P1 | low | [data-model](../data/data-model.md) |
| F65 | ClickHouse klines | Storage | PARTIALLY_IMPLEMENTED | table, no insert | init.sql | — | — | CH | N | N | N | N | N | N | N | — | L | P1 | low | |
| F66 | Redis intel cache | Storage | IMPLEMENTED | universe+trading | persist.py | — | hydrate | Redis | Y | TTL | N | N | N | N | Y | worker | M | P0 | high | |
| F67 | Observability metrics | Ops | IMPLEMENTED | Prometheus | metrics.py | /system | /metrics | — | Y | N | duration | N | N | N | usage | — | L | P0 | high | |
| F68 | Dashboard auth | Security | IMPLEMENTED | JWT cookie | auth.py | /login | /v1/auth | — | Y | N | N | N | N | N | N | — | H | P0 | high | |
| F69 | No-lookahead replay/activity | Quality | IMPLEMENTED | slice_completed | mtf.py | /replay | replay | N | PARTIAL live | Y | prefix | Y | Y | Y | as_of news | F03 | H | P0 | high | |
| F70 | Opportunity vs activity merge | Product | DEPRECATED | must not merge | — | — | — | — | — | — | — | — | — | — | — | — | H | — | — | |
| F71 | Capital flow score/state | Intelligence | IMPLEMENTED | rules; score≠confidence; Ourbit only | trading/flow | /flow | /trading/flow | mem+Redis | Y | ring | flow_enabled | via snap | optional gates | Y | N | F03 F08 | L | P0 | med | [capital-flow](../intelligence/capital-flow/overview.md) |
| F72 | Confirmed squeeze / global flow | Intelligence | MISSING | needs liquidations + other venues | — | covering board only | — | — | N | N | N | N | N | N | N | F10 | H | P2 | none | |
| F73 | Online data policy | Platform | IMPLEMENTED | feature≠online; modes; budget | app/online | /online | /online-data | mem | Y | N | N | N | N | N | N | ingest | L | P0 | high | [online-data](../architecture/online-data.md) |
| F74 | Volatility Expansion monitor | Scanner | IMPLEMENTED | expansion≠high vol; score≠BUY | vol_expansion/ | /vol-expansion | /trading/vol-expansion | mem | Y | timeline | N | Y | N | Y | N | F03 | L | P0 | high | [volatility-expansion](../market/volatility-expansion.md) |
| F73 | Online data policy | Platform | IMPLEMENTED | feature enabled ≠ online; fail-closed gate | online/ | /online | /online-data | mem | Y | N | N | N | N | N | N | ingest REST | L | P0 | high | [online-data](../architecture/online-data.md) |

Documentation status: this table **is** the inventory SSOT.
