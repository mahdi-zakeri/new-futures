# Capital Flow Intelligence — overview

**Status:** IMPLEMENTED (rule-based, Ourbit futures). Not a buy/sell indicator. Not activity (تحرک).

**Package:** `app/trading/flow/`. Analyzer: `RuleBasedCapitalFlowAnalyzer`. Stub: `AICapitalFlowAnalyzer` (raises; not used).

Capital flow estimates **participation and positioning pressure** from price, volume, OI snapshots, funding, optional last-print tape, and book depth.

It does **not** observe smart money, whales, or account-level transfers. Missing feeds stay `UNAVAILABLE` or `NOT_SUPPORTED`. The engine never fabricates CVD from candles or liquidations from price.

```
Market data → normalize (UTC, Ourbit schema)
  → features (existing compute_features)
  → flow analysis (price/OI/volume/tape/funding)
  → flow state (deterministic hypotheses)
  → capital flow score 0–100  +  confidence (separate)
  → evidence / contradictions
  → optional strategy gates / position candidate WAIT|OPEN|REJECT
```

Activity = how active the bar is vs its own baseline.  
Capital flow = whether participation/positioning **supports** a move.  
Example: Activity 95, Flow 42 → very active, unclear positioning.

| Feed | Status |
|------|--------|
| OHLCV, RVOL, ATR, structure | AVAILABLE |
| OI (`holdVol`) change | AVAILABLE after two ingest snapshots; else UNAVAILABLE |
| Funding (ticker) | AVAILABLE; history percentile still stubbed in features |
| Last ~50 deals (tape share) | AVAILABLE on depth-top symbols; not bar CVD |
| Liquidations | NOT_SUPPORTED — `SHORT_SQUEEZE` / `LONG_SQUEEZE` will not fire |
| Spot volume / basis as spot-driven | NOT_SUPPORTED (futures path) |
| Binance / Bybit / OKX | MISSING — `marketScope=EXCHANGE_SPECIFIC`, venue=`ourbit` |

Look-ahead: scoring uses `slice_completed` / kline head at T. Replay and backtest do not inject live OI/tape unless passed in.

UI: `/flow`. API: `/api/v1/trading/flow*`. Chart markers from flow events.

Docs in this folder: architecture, market-data, volume, open-interest, funding, liquidations, order-flow, cvd, spot-vs-futures, multi-exchange, multi-timeframe, flow-states, scoring, confidence, squeeze-detection, divergence, position-validation, backtesting, alerts, future-ai.
