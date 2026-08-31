# Rule engine

**Status:** IMPLEMENTED as Python strategy functions + a generic AND builder. Not a separate interpreted language.

## Catalog rules

Each strategy function pushes `passed` / `failed` / `warnings` and a weight dict; `_conf` aggregates confidence. Typical checks: TF trend, confirmation TF, `min_relative_volume`, RSI band, `breakout_up`, liquidity score, spread, session allowlist, continuation layers (HTF/structure/volume/momentum/micro/BTC/session/extension).

Logical combine: **implicit AND** of failed-list empty.

## Custom builder

```json
{ "field": "RSI", "op": ">", "value": 50 }
```

Ops: `> >= < <= = != in`  
Combine: **AND only**. OR / NOT / nested groups: **MISSING**.

Fields: any key on `snap.values` plus `trend`, `session`, `activity_score`, `HIGH_ACTIVITY`, `ACTIVITY_ACCELERATING`, `ACTIVITY_BREAKOUT`.

## Serialization

Custom spec stored as JSON on `STORE.custom_strategies` (`id`, `name`, `config.conditions`, `direction`). No protobuf.

## Weighted rules / min score

Continuation uses layer weights and `valid_score`. Custom builder confidence is fraction of conditions true. No separate “priority” field.
