# Lifecycle schema (events, DB, API)

Live overlay still persists the signal **JSON** (Redis `intel:trading`). Postgres tables below are the audit model and are created on init.

## Event envelope

Every lifecycle event:

```json
{
  "eventId": "dedupe-key",
  "type": "EntryTriggered",
  "ts": 1710000000.0,
  "tsMs": 1710000000000,
  "sequence": 42,
  "processedAt": 1710000000.2,
  "signalId": "abc",
  "positionId": "pos_abc",
  "fromState": "WAITING_ENTRY",
  "toState": "TRIGGERED",
  "reason": "stop_entry_long",
  "price": 100050,
  "lifecycleVersion": "lifecycle:v1.0"
}
```

Out-of-order: if `ts` &lt; last processed market `ts` minus skew, skip hits and record `OutOfOrderIgnored`.

## Validation snapshot

```json
{
  "signalId": "abc",
  "ts": 1710000000.0,
  "price": 100000,
  "trend": "TREND_UP",
  "momentum": 61,
  "volume": 70,
  "volatility": 55,
  "oi": null,
  "funding": 0.0001,
  "orderflow": 50,
  "regime": "TREND_UP",
  "session": "LONDON",
  "liquidity": 72,
  "ruleScore": 84,
  "scoreKind": "RULE_VALIDATION_SCORE",
  "result": "VALID_WITH_WARNING",
  "hard": [{"id": "htf_trend", "ok": true}],
  "soft": [{"id": "rel_volume", "ok": false, "severity": "warning"}]
}
```

`ruleScore` is **satisfied-rule strength / 100**, not P(profit).

## Postgres (additive)

See `infra/postgres/init.sql`:

- `signal_validation_events`
- `signal_state_transitions`
- `signal_targets`
- `signal_outcomes`
- `paper_positions` / `position_events` / `position_stop_history` / `position_tp_history`
- `trade_executions`
- `market_event_snapshots`

Runtime source of truth for the dashboard remains Redis JSON on the signal (`events`, `validations`, `outcome`) and paper book (`positions`, `closed`).

## HTTP

| Method | Path |
| --- | --- |
| GET | `/api/v1/trading/signals` |
| GET | `/api/v1/trading/signals/{id}` |
| GET | `/api/v1/trading/signals/{id}/validation` |
| GET | `/api/v1/trading/signals/{id}/events` |
| GET | `/api/v1/trading/signals/{id}/outcome` |
| GET | `/api/v1/trading/positions` |
| GET | `/api/v1/trading/positions/{id}` |
| GET | `/api/v1/trading/positions/{id}/events` |
| GET | `/api/v1/trading/positions/{id}/performance` |
| GET | `/api/v1/trading/strategies/{id}/signal-performance` |
| GET | `/api/v1/trading/strategies/{id}/validation-performance` |
| GET | `/api/v1/trading/lifecycle/policy` |
| GET | `/api/v1/trading/lifecycle/metrics` |

Paper positions are **not** Ourbit `/api/v1/positions` (exchange read, currently denied for writes).

## Outcome fields

`riskDistance = abs(entry - initialStop)` frozen at trigger.

LONG `R = (px - entry) / riskDistance`; SHORT inverted.

Stored: `maxFavorableR`, `maxAdverseR`, `finalR`, `mfe`, `mae`, `timeToMfe`, `timeToMae`, `givebackR = maxFavorableR - finalR`, `exitEfficiency = finalR / maxFavorableR` (if MFE_R &gt; 0).

Classifier: WIN, LOSS, BREAKEVEN, PARTIAL_WIN, PARTIAL_LOSS, EXPIRED, INVALIDATED, CANCELLED.

## Backtest

Same `resolve_bar_exit` as live. MarketEvent source = historical bars. Default ambiguity = CONSERVATIVE (SL first) + `AMBIGUOUS_EXIT` when both sides of a bar qualify. Lower-TF bars used when `extra_klines` contains a finer interval overlapping the parent bar.
