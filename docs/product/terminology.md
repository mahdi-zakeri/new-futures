# Terminology

These words are **not** interchangeable. Using them as synonyms produces wrong product decisions.

See also [domain-model.md](domain-model.md) for the conceptual Opportunity Type taxonomy and data lifecycle vocabulary that extends this page — including explicit disambiguation of "Opportunity" (score below) vs. "Opportunity Type" and "Prediction" (below) vs. "Opportunity Type: Prediction".

## Market objects

| Term | Meaning in this product |
|------|-------------------------|
| **Market data** | Raw exchange facts: ticker, OHLCV, depth, deals, funding, OI snapshot. |
| **Feature** | Deterministic number computed from market data at a closed bar (`compute_features`). |
| **Indicator** | A named feature family (RSI, ATR, EMA). A feature is an instance at a symbol×TF×time. |
| **Market condition** | A classified state of one or more features (e.g. `volume_class=HIGH`). |
| **Market activity (تحرک)** | Unsigned intensity of the *current closed bar* vs the symbol’s own baseline on that TF. Not 24h gainers. |
| **Market regime** | Coarse structure tag: TREND_UP / TREND_DOWN / RANGE plus optional HIGH/LOW_VOLATILITY, BREAKOUT, BREAKDOWN. |
| **Opportunity / overall** | Cross-sectional 0–100 attractiveness of a contract on ~24h ticker stats (`score_universe`). Different question from activity. Not the same as "Opportunity Type" in [domain-model.md](domain-model.md) — see that doc's disambiguation table. |
| **Capital flow** | Participation / positioning **hypothesis** from price, volume, OI, funding, optional tape. Not whale watching. Score and confidence are separate. Distinct from activity. |

## Decision objects

| Term | Meaning |
|------|---------|
| **Rule** | One boolean or scored check (RSI > 50, HTF trend, custom `{field,op,value}`). |
| **Strategy** | Named bundle of rules + config (timeframes, sessions, risk geometry hints). Versioned in catalog (`catalog:v1.1`). |
| **Signal** | Output of strategy + risk at a timestamp: direction, entry/SL/TP, status, reasons. Not a prediction. |
| **Validation** | Re-check of a live signal against later bars (`lifecycle_validate`). PASS / WARNING / FAIL / DATA_STALE. |
| **Risk decision** | Deterministic allow/deny and size (`risk.validate`, `geometry`). Never skipped by AI. |
| **Position** | Paper (or future live) inventory after a fill. Lifecycle after TRIGGERED. |
| **Execution** | Placing an exchange order. **Not implemented** for this app (denied write paths). Paper simulates fills only. |

## Time machines

| Term | Meaning |
|------|---------|
| **Live** | Worker clock; forming exchange bar may exist in STORE; activity/replay slice closed bars. |
| **Replay** | Virtual clock over closed candles; same `build_snapshot` → `evaluate_all` → lifecycle → paper. |
| **Backtest** | Fast bar loop; same features/strategies/risk; **simplified fills** (no full lifecycle state machine). |
| **Paper trading** | Simulated book on live (or replay) signals. Same risk engine. No Ourbit orders. |
| **Walk-forward** | Sequential in-sample / out-of-sample windows on one series (`walk_forward`). |

## Intelligence (read-only)

| Term | Meaning |
|------|---------|
| **Prediction** | Unused. `IntelligenceProvider.predict()` returns `None`. |
| **Forecast** | Not a product object. Event-study *forward returns after a predicate* are historical statistics, not forecasts. |
| **News intelligence** | Ingest + classify + impact + decay. Feeds policy stamps. |
| **AI analysis** | LLM sidecar (LangChain + OpenRouter). Context, explanation, research. Cannot set signal status or size. |
| **Policy stamp** | Deterministic merge of rule score + AI + news: `CONFIRMED` / `CONFLICT` / `WATCH` / `NEWS_ALERT` / `AI_UNCONFIRMED`. |

## Relationship

```
Market Data
    → Features / Indicators
    → Market State (regime, session, activity, opportunity)
    → Rules
    → Strategy
    → Signal
    → Validation
    → Risk
    → Paper position
    → (Execution: not in this app)
```

News and AI attach **context** to a signal. They do not replace Risk.
