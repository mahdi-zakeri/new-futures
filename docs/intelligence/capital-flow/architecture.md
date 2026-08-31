# Architecture

Reuse: kline ingest, `compute_features`, `STORE.activity_oi_prev` pattern (flow has **its own** `flow_oi_prev` so activity cannot zero OI delta), alerts, strategy gates, replay `slice_completed`, backtest ablation, Redis `intel:trading`.

Do not reuse: activity score as a flow score; opportunity/overall as flow; news impact as flow.

```
IngestWorker klines
    → refresh_activity
    → refresh_flow (closed bars only)
        → score_flow / RuleBasedCapitalFlowAnalyzer
        → STORE.flow[symbol][tf]
        → flow events + alerts
    → Redis cache (subset of symbols)
```

Live snapshot (`build_snapshot`) may attach last deals and `flow_oi_prev`. Replay/backtest omit those unless historically known → tape/OI marked UNAVAILABLE rather than filled from the live book.

Weights: `STORE.flow_weights` overlay on `DEFAULT_WEIGHTS` in `schema.py`. Unavailable components drop out of the weighted mass (same idea as activity).

Decision path:

```
Market evidence → flow interpretation → setup validation (strategy)
  → risk.validate (unchanged) → paper/lifecycle
```

`executesTrade` is always false on flow rows. Risk engine is independent.

Storage: in-memory rings (`flow`, `flow_history`, `flow_events`). No new Postgres/ClickHouse tables in this phase (same as activity).
