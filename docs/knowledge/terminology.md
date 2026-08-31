<!-- Updated: 2026-08-26 -->

# Domain Terminology

> Maps business/trading terms to their code locations. Use this to understand what a term means in this codebase and where to find it.

## Core Domain Terms

| Term | Definition | Code Location |
|------|-----------|---------------|
| **Intel** | The scored universe of symbols. The main output of the scoring pipeline. | `app/analytics/engine.py` → `score_universe()` |
| **Score** | A 0–100 composite rating across volatility, momentum, volume, trend, liquidity, funding. | `app/analytics/engine.py` → `score_row()` |
| **Opportunity** | The combined intelligence score for a symbol (different from a trading signal). | `app/analytics/engine.py` → fields like `scores.opportunity` |
| **Signal** | A concrete trading recommendation with entry, SL, TP levels. Created by `signals.build_signal()`. | `app/trading/signals.py` |
| **Signal Lifecycle** | State machine governing signal from CREATED → VALID → ACTIVE → closed. | `app/trading/lifecycle.py` |
| **Paper Trading** | Simulated position management using the same functions as live but never calling the exchange. | `app/trading/paper.py` |
| **Backtest** | Historical simulation using the same feature/strategy/risk functions as live. Not a forecast. | `app/trading/backtest.py` |
| **Replay** | Historical market replay with virtual clock. Calls `mtf.slice_completed()` for data integrity. | `app/trading/replay.py` |

## Market Data Terms

| Term | Definition | Code Location |
|------|-----------|---------------|
| **Ticker** | Real-time price snapshot for a symbol (last, volume, funding, OI, spread). | `app/domain/models.py` → `Ticker` |
| **Kline** | OHLCV candle for a specific interval. | `app/domain/models.py` → `Candle` |
| **Trade** | Individual executed trade (aggregated from Ourbit deals endpoint). | `app/domain/models.py` → `Trade` |
| **OrderBook** | Bid/ask depth snapshot. | `app/domain/models.py` → `OrderBook` |
| **Depth** | Order book depth data (bids + asks with levels). | `app/storage/memory.py` → `STORE.depths` |
| **Deals** | Recent trades for a symbol. | `app/storage/memory.py` → `STORE.deals` |
| **Funding Rate** | Perpetual futures funding rate (8h cycle). | Ticker field: `funding_rate` |
| **Open Interest (OI)** | Total outstanding contracts. | Ticker field: `open_interest` |

## Ourbit-Specific Terms

| Term | Definition | Code Location |
|------|-----------|---------------|
| **Contract** | USDT-M perpetual futures instrument. | `app/domain/models.py` → `Contract` |
| **Interval names** | Ourbit uses `Min1`, `Min5`, `Min15`, `Min30`, `Min60`, `Hour4`, `Hour8`, `Day1`, `Week1`, `Month1`. Never `1h` or `1d`. | `app/config.py` → `contract_kline_intervals` |
| **write_paths_denied** | Blocked Ourbit private endpoints. This app never trades. | `app/config.py` → `write_paths_denied` |
| **OurbitClient** | HTTP client for Ourbit REST API (signing, rate limiting, backoff). | `app/ourbit/rest.py` |
| **contract_sign** | HMAC-SHA256 request signing for Ourbit private endpoints. | `app/ourbit/signing.py` |

## Analytics & Scoring Terms

| Term | Definition | Code Location |
|------|-----------|---------------|
| **Z-score** | Standard deviations from the mean. Used for volatility anomaly detection. | `app/analytics/engine.py` → `z_to_score()` |
| **ATR** | Average True Range. Volatility measure used for stop/target placement. | `app/trading/features.py` → `compute_atr()` |
| **ATR%** | ATR as percentage of price. Normalizes volatility across symbols. | `app/analytics/engine.py` → `atr_pct()` |
| **EMA** | Exponential Moving Average. Used for trend detection. | `app/analytics/engine.py` → `ema()` |
| **RSI** | Relative Strength Index. Momentum oscillator. | `app/analytics/engine.py` → `rsi()` |
| **Percentile Rank** | Position of a value in the universe distribution (0–100). | `app/analytics/engine.py` → `percentile_ranks()` |
| **Unusual Volatility** | Volatility significantly above the universe median. Flag `unusualVol`. | `app/analytics/engine.py` → volatility scoring |
| **Breakout** | Price breaking above recent range. Tag: `BREAKOUT`. | `app/analytics/engine.py`, `app/analytics/alerts.py` |
| **Breakdown** | Price breaking below recent range. Tag: `BREAKDOWN`. | `app/analytics/engine.py`, `app/analytics/alerts.py` |

## Trading Strategy Terms

| Term | Definition | Code Location |
|------|-----------|---------------|
| **Strategy** | A named set of evaluation rules (timeframe, filters, thresholds). | `app/trading/strategies.py` → `STRATEGIES` |
| **evaluate_all** | Runs all strategies against all symbols. Returns evaluations. | `app/trading/strategies.py` → `evaluate_all()` |
| **Direction** | `LONG` or `SHORT`. Determined by strategy evaluation. | `app/trading/strategies.py` |
| **Geometry** | Entry, stop loss, take profit levels calculated from ATR. | `app/trading/risk.py` → `geometry()` |
| **Risk:Reward (R:R)** | Ratio of potential reward to risk. Minimum enforced by risk config. | `app/trading/risk.py` → `RiskConfig.min_risk_reward` |
| **RiskConfig** | Deterministic risk parameters (max risk, exposure, drawdown, ATR multipliers). | `app/trading/risk.py` → `RiskConfig` |
| **Regime** | Market state classification (trending, ranging, volatile). | `app/trading/regime.py` → `primary_regime()` |
| **Session** | Trading session: `ASIA`, `LONDON`, `NEW_YORK`, `LONDON_NEW_YORK`. | `app/trading/sessions.py` |
| **Multi-timeframe (MTF)** | Analysis across multiple candle intervals for confirmation. | `app/trading/mtf.py` |
| **Features** | Deterministic OHLC/volume/order-flow indicators computed from raw data. | `app/trading/features.py` → `compute_features()` |
| **mtf.slice_completed** | Ensures no future data leaks into historical decisions. | `app/trading/mtf.py` |

## Signal Lifecycle States

| State | Definition | Code Location |
|-------|-----------|---------------|
| **CREATED** | Signal just built, not yet validated. | `app/trading/lifecycle.py` → `CREATED` |
| **VALIDATING** | Risk checks running. | `app/trading/lifecycle.py` → `VALIDATING` |
| **VALID** | Passed all risk checks. Ready for entry. | `app/trading/lifecycle.py` → `VALID` |
| **VALID_WITH_WARNING** | Passed with non-critical warnings. | `app/trading/lifecycle.py` → `VALID_WITH_WARNING` |
| **WAITING_ENTRY** | Waiting for price to reach entry level. | `app/trading/lifecycle.py` → `WAITING_ENTRY` |
| **TRIGGERED** | Entry price hit, position opened. | `app/trading/lifecycle.py` → `TRIGGERED` |
| **ACTIVE** | Position is live. | `app/trading/lifecycle.py` → `ACTIVE` |
| **TP1_HIT** | First take-profit level reached. | `app/trading/lifecycle.py` → `TP1_HIT` |
| **TP2_HIT** | Second take-profit level reached. | `app/trading/lifecycle.py` → `TP2_HIT` |
| **TP_FINAL_HIT** | Final take-profit reached. Position closed. | `app/trading/lifecycle.py` → `TP_FINAL_HIT` |
| **SL_HIT** | Stop-loss hit. Position closed. | `app/trading/lifecycle.py` → `SL_HIT` |

## Activity & Flow Terms

| Term | Definition | Code Location |
|------|-----------|---------------|
| **Activity (تحرک)** | Market activity metric: breakouts, volume anomalies, price acceleration. NOT a signal. | `app/trading/activity/` |
| **Capital Flow** | Money flow direction from large/aggregate trades. NOT smart money. | `app/trading/flow/` |
| **Volatility Expansion** | Period of increasing volatility (not directional). NOT a buy/sell signal. | `app/trading/vol_expansion/` |
| **Relative Volume (RVOL)** | Current volume relative to session average. | `app/trading/activity/score.py` |

## AI Sidecar Terms

| Term | Definition | Code Location |
|------|-----------|---------------|
| **AI Sidecar** | LangChain + OpenRouter integration. Never in the main trading path. | `app/ai/runtime.py` |
| **AI Gate** | Budget and policy checks before AI requests execute. | `app/ai/gate.py` |
| **AI Budget** | Daily cost limit and request rate limiting for AI. | `app/ai/budget.py` |
| **AI Policy** | Controls which symbols/tasks the AI can analyze. | `app/ai/policy.py` |

## Online Data Policy Terms

| Term | Definition | Code Location |
|------|-----------|---------------|
| **Online Gate** | Master switch controlling all external data fetches. | `app/online/gate.py` |
| **Online Policy** | Rules for which data sources are allowed, budget limits. | `app/online/policy.py` |
| **Online Registry** | Registry of all declared data sources and their capabilities. | `app/online/registry.py` |
| **Online Scope** | Per-request scope resolution (symbol, timeframe, feature filters). | `app/online/scope.py` |

## Alert Types

| Alert Code | Meaning | Code Location |
|-----------|---------|---------------|
| `VOLATILITY_SPIKE` | Volatility score ≥ 90 or `unusualVol` flag. | `app/analytics/alerts.py` |
| `VOLUME_ANOMALY` | Volume score ≥ 80 or `volumeIncreasing` flag. | `app/analytics/alerts.py` |
| `BREAKOUT` | Price broke above recent range. | `app/analytics/alerts.py` |
| `BREAKDOWN` | Price broke below recent range. | `app/analytics/alerts.py` |
| `MOMENTUM_ACCELERATION` | Price accelerating + momentum ≥ 70. | `app/analytics/alerts.py` |
| `FUNDING_EXTREME` | Funding rate at extreme level. | `app/analytics/alerts.py` |
| `TREND_START` | Persistent trend + trend score ≥ 70. | `app/analytics/alerts.py` |

## Storage Terms

| Term | Definition | Code Location |
|------|-----------|---------------|
| **Persistence** | Redis + PG + CH storage layer. | `app/storage/persist.py` |
| **MemoryStore** | In-memory dict store for tests (`MEMORY_STORE=true`). | `app/storage/memory.py` |
| **Hydrate** | Load data from PG/CH into Redis for fast access. | `app/storage/persist.py` → `hydrate_store()` |
| **STORE** | Global MemoryStore singleton. | `app/storage/memory.py` → `STORE` |
