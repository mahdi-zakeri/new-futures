# User journeys

## 1. See what is moving now (تحرک)

1. Open `/activity` (subtitle: تحرک بازار).
2. Pick TF (default 15m) and board (`activity` = relative composite).
3. Filter liquidity / direction / state.
4. Open a row for component breakdown (AVAILABLE vs UNAVAILABLE vs NOT_SUPPORTED).
5. Jump to `/chart?symbol=` — optional ACTIVITY_BREAKOUT / ACCELERATION markers.

**Not this journey:** `/scanner` sorted by 24h opportunity.

## 2. Scan tradable setups (opportunity)

1. `/scanner` or `/markets`.
2. Sort by overall / volatility / … / signal.
3. Open symbol scores (`/api/v1/markets/{symbol}/scores`).

## 3. Design a rule, test it, do not go live

```
Idea → custom AND conditions or catalog config
    → Replay (see signals on closed bars)
    → Backtest (metrics, by session/regime)
    → Walk-forward / ablation / sensitivity
    → Paper (live overlay)
    → Production execution: NOT AVAILABLE
```

A strategy must not jump from idea to exchange orders. This app stops at paper.

## 4. Inspect a live paper signal

1. `/signals` → row → `/signals/{id}`.
2. Read reasons (passed/failed), validation history, events, outcome.
3. Optional AI: explain / policy stamp (CONFIRMED vs CONFLICT). Conflict does not size a position; it may block paper entry only if `AI_CONFLICT_BLOCKS_NEW_ENTRIES` is true (default false).

## 5. Session-aware review

1. `/sessions` dashboard and heatmap (heatmap from **stored backtests**, not live fills).
2. Strategies already filter `allowed_sessions` in evaluate.

## 6. Operator

1. `/login` → `/system`.
2. Confirm worker ingest, Redis, CH tickers, AI spend vs daily cap.
