# Signal validation and lifecycle

**No AI / ML / LLM / OpenRouter.** `RULE_VALIDATION_SCORE` is satisfied-rule strength, not a probability of profit.

## 1. Architecture

```
Market event (tick | candle close)
        ↓
Feature Engine (existing)
        ↓
Strategy Engine  →  Signal Generator     # "create?"
        ↓
Signal Validator                         # "still valid?"
        ↓
Signal Lifecycle Engine                  # "what happened?"
        ↓
Position entity (paper)                  # separate from Signal
        ↓
Outcome Engine (R, MFE, MAE, giveback)
```

| Component | Question |
| --- | --- |
| Generator | Should we create a signal? |
| Validator | Is this existing *unfilled* signal still valid? |
| Monitor / lifecycle | What happened (entry, TP, SL, expire)? |
| Position manager | What to do with an *open* position? (trail/reduce — later policy; exits here) |

Live, paper, and backtest share the same `apply_market()` function. Only the market-event source changes.

## 2. Entities (do not merge)

- **Signal** — intent (entry, SL, TPs, strategy versions)
- **SignalValidation** — snapshot + `RULE_VALIDATION_SCORE` + hard/soft result
- **SignalEvent** — state transition (idempotent `event_id`)
- **Position** — filled size, current stop/TP, MFE/MAE
- **PositionEvent** — stop move, partial fill, exit
- **Trade** — execution slice (entry, TP1, remainder)

## 3. States

| State | Meaning |
| --- | --- |
| CREATED | Generator emitted; not yet validated this cycle |
| VALIDATING | In a validation pass |
| VALID | Hard rules hold; waiting to arm entry |
| VALID_WITH_WARNING | Hard OK, soft failed |
| WAITING_ENTRY | Armed; price has not filled entry yet |
| TRIGGERED | Entry condition hit; fill recorded |
| ACTIVE | Position open |
| TP1_HIT | Partial TP1 filled |
| TP2_HIT | Partial TP2 filled |
| TP_FINAL_HIT | Final TP filled (flat) |
| SL_HIT | Stop filled (flat) |
| EXPIRED | Dead before or without a *failure* fill |
| INVALIDATED | Hard rule failed before fill |
| CANCELLED | Explicit cancel |
| FAILED | Filled then SL / MAE fail / strategy kill after fill |
| CLOSED | Flat with an outcome (win/loss/partial/…) |
| AMBIGUOUS_EXIT | Same observable event contains both TP and SL and no lower TF |

Terminal: `EXPIRED`, `INVALIDATED`, `CANCELLED`, `FAILED`, `CLOSED`, `TP_FINAL_HIT`, `SL_HIT` (last two also set `CLOSED`).

## 4. Transition matrix (allowed previous → next)

| From | To |
| --- | --- |
| CREATED | VALIDATING |
| VALIDATING | VALID, VALID_WITH_WARNING, INVALIDATED, EXPIRED |
| VALID, VALID_WITH_WARNING | WAITING_ENTRY, INVALIDATED, EXPIRED |
| WAITING_ENTRY | TRIGGERED, INVALIDATED, EXPIRED |
| TRIGGERED | ACTIVE, FAILED |
| ACTIVE | TP1_HIT, TP2_HIT, TP_FINAL_HIT, SL_HIT, CLOSED, FAILED, AMBIGUOUS_EXIT |
| TP1_HIT | TP2_HIT, TP_FINAL_HIT, SL_HIT, CLOSED, FAILED |
| TP2_HIT | TP_FINAL_HIT, SL_HIT, CLOSED |
| AMBIGUOUS_EXIT | CLOSED (policy resolved: CONSERVATIVE=SL) |

Illegal transitions are no-ops (idempotent). Duplicate events with the same `event_id` are ignored.

## 5. Entry

Modes (`entry_mode` in policy): `market` | `limit` | `zone`.

- LONG limit: `low <= entry` (touched) or `close <= entry` for zone high/low band
- SHORT limit: `high >= entry`
- Market: if last is already through entry, WAITING_ENTRY immediately TRIGGERED

Record `expected_entry`, `trigger_price`, `entry_slippage_pct`.

## 6. TP/SL and ambiguity

**TICK_MODE:** last trade/ticker vs levels.

**CANDLE_MODE (default backtest):** bar high/low.

If one bar `high >= TP` and `low <= SL`:

1. Prefer **lower timeframe** bars in order if present
2. Else `ambiguity_policy`: **CONSERVATIVE = SL first** (recommended default). OPTIMISTIC = TP first. Never silently pick.

Stop only moves **risk-reducing** (LONG: stop may rise, never fall).

## 7. Validation rules

**Hard → INVALIDATED:** 1h trend against position, liquidity LOW, spread > max, data stale, age > `signal_max_age`, price beyond `entry_chase_atr` from entry, session blocked if strategy requires it.

**Soft → WARNING:** relative volume below threshold, funding elevated, RSI leaving band.

`RULE_VALIDATION_SCORE` = 100 × (satisfied hard+soft weights / total weights). Decay is **policy**: `score - (age/max_age)*decay_factor`, then `score < invalidation_threshold` → INVALIDATED.

EXPIRED ≠ FAILED. Expired = never filled (or time-stop without classifying a loss). Failed = filled then SL / MAE / post-fill invalidation.

## 8. R / MFE / MAE

`risk = |entry - initial_stop|` frozen at trigger.

LONG `R = (px - entry) / risk`; SHORT inverted.

`giveback_R = MFE_R - R`. `exit_efficiency = final_R / MFE_R` if MFE_R > 0.

Outcomes: WIN, LOSS, BREAKEVEN, PARTIAL_WIN, PARTIAL_LOSS, EXPIRED, INVALIDATED, CANCELLED.

## 9. Same engine in backtest

`apply_bar(signal, high, low, close, ts)` is the only hit detector. Live ticks call the same helpers with `high=low=last`.

## 10. Implementation map

- `app/trading/lifecycle.py` — states, events, `apply_market`
- `app/trading/lifecycle_policy.py` — all thresholds
- Paper opens a **Position** on TRIGGERED; lifecycle updates signal + position
- Generator still uses `build_signal`; status starts `CREATED`
