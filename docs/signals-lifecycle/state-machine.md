# Signal state machine

Version: `lifecycle:v1.0`. No AI/ML. Transitions are explicit; illegal ones are no-ops.

## States

| State | Kind | Meaning |
| --- | --- | --- |
| CREATED | pre-fill | Generator emitted a pass+risk-ok signal. Not yet validated this cycle. |
| VALIDATING | pre-fill | In a validation pass. |
| VALID | pre-fill | Hard rules hold. Soft rules hold. |
| VALID_WITH_WARNING | pre-fill | Hard rules hold. One or more soft rules failed. |
| WAITING_ENTRY | pre-fill | Armed. Price has not satisfied the entry mode. |
| TRIGGERED | fill | Entry condition hit. Fill recorded (`triggerPrice` vs `entry`). |
| ACTIVE | in-trade | Paper/backtest **position** is open. Signal and position are separate rows. |
| TP1_HIT | in-trade | Partial TP1 filled. Remainder still open. |
| TP2_HIT | in-trade | Partial TP2 filled. Remainder still open. |
| TP_FINAL_HIT | terminal | Final TP filled. Position flat. Outcome WIN (or PARTIAL_WIN if earlier reduce). |
| SL_HIT | terminal | Stop filled. Position flat. |
| AMBIGUOUS_EXIT | terminal | Same observable event contained both TP and SL; no lower-TF order. Closed by ambiguity policy. |
| EXPIRED | terminal | Dead **without a fill** (age / session / event). Not a failure. |
| INVALIDATED | terminal | Hard rule failed **before fill**. |
| CANCELLED | terminal | Explicit cancel. |
| FAILED | terminal | **Filled**, then SL / MAE kill / post-fill strategy invalidation. |
| CLOSED | terminal | Flat with a classified outcome. Also set alongside TP_FINAL_HIT / SL_HIT. |
| CANDIDATE | generator | Strategy did not fully pass. Not a lifecycle signal. |

`DATA_STALE` is a **condition**, not a state: skip new validation; open positions keep `dataStale=true`.

## Allowed transitions

| From | To | Trigger | Data | Idempotency |
| --- | --- | --- | --- | --- |
| CREATED | VALIDATING | validation cycle | snapshot or tick | once per cycle |
| VALIDATING | VALID | all hard+soft hold | snapshot | same result reused if `eventId` repeats |
| VALIDATING | VALID_WITH_WARNING | hard OK, soft fail | snapshot | warning event once per rule id per cycle |
| VALIDATING | INVALIDATED | hard fail or score &lt; threshold | snapshot | no resurrection |
| VALIDATING | EXPIRED | `now >= expiresAt` | clock | — |
| VALID, VALID_WITH_WARNING | WAITING_ENTRY | arm | — | skip if already waiting |
| VALID, VALID_WITH_WARNING, WAITING_ENTRY | INVALIDATED | hard fail / decay / chase | snapshot+price | — |
| VALID, VALID_WITH_WARNING, WAITING_ENTRY | EXPIRED | age / session | clock | — |
| WAITING_ENTRY | TRIGGERED | entry mode satisfied | tick or bar OHLC | cannot trigger twice |
| TRIGGERED | ACTIVE | position opened | fill | cannot open twice (`positionId`) |
| ACTIVE | TP1_HIT | TP1 touched, SL not same-event unresolved | OHLC/tick | `tp1Done` |
| TP1_HIT | TP2_HIT | TP2 touched | OHLC/tick | `tp2Done` |
| ACTIVE, TP1_HIT, TP2_HIT | TP_FINAL_HIT | final TP | OHLC/tick | `closed` |
| ACTIVE, TP1_HIT, TP2_HIT | SL_HIT | stop touched | OHLC/tick | `closed` |
| ACTIVE, TP1_HIT, TP2_HIT | AMBIGUOUS_EXIT | TP and SL in same event | bar + policy | `closed` |
| ACTIVE | FAILED | MAE kill / strategy kill after fill | snapshot | `closed` |
| TRIGGERED | FAILED | fill then immediate SL/gap | tick | `closed` |
| * (pre-fill) | CANCELLED | explicit | — | — |

Any other pair: **no-op** (log `ignored_illegal_transition`). Duplicate `eventId`: no-op.

## Entry modes

| Mode | LONG | SHORT |
| --- | --- | --- |
| `stop` (default) | `high/last >= entry` | `low/last <= entry` |
| `limit` | `low/last <= entry` | `high/last >= entry` |
| `zone` | price overlaps `[entryLow, entryHigh]` | same |
| `market` | last within `entry_tolerance` of entry | same |

Record `expectedEntry`, `triggerPrice`, `entrySlippagePct`, `triggerTime`, `latencyMs`.

## TP / SL (direction-aware)

LONG: SL `low/last <= stop`; TP `high/last >= tp`.  
SHORT: SL `high/last >= stop`; TP `low/last <= tp`.

**TICK_MODE:** last (and bid/ask if present).  
**CANDLE_MODE:** bar high/low.

If one bar has both TP and SL: do **not** guess. Prefer lower-timeframe bars in time order. Else `ambiguity_policy`:

- `CONSERVATIVE` (default): SL first, mark `AMBIGUOUS_EXIT`
- `OPTIMISTIC`: TP first, still mark `AMBIGUOUS_EXIT`

Stop may only move **risk-reducing** (LONG: stop never decreases).

## FAILED vs EXPIRED vs INVALIDATED

| | Fill? | Meaning |
| --- | --- | --- |
| INVALIDATED | no | Hard rule / decay / chase before entry |
| EXPIRED | no | Time/session/event expiry before entry |
| FAILED | yes | SL, MAE, or post-fill strategy kill |
| CLOSED | yes | Any completed trade including TP |

A signal that never reached TP is **not** FAILED merely because it is slow.
