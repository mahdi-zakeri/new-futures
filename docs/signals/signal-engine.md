# Signal engine

**Status:** IMPLEMENTED. **Code:** `signals.py`, `lifecycle.py`. Does not place orders.

Requested product states vs code:

| Requested | Code |
|-----------|------|
| WATCH | AI policy stamp, not a signal status |
| CANDIDATE | yes (`CANDIDATE`) |
| CONFIRMED | AI policy, not lifecycle |
| TRIGGERED | yes |
| ACTIVE | yes |
| WEAKENED | **MISSING** as status (score decay exists) |
| CONTRADICTED | AI `CONFLICT` stamp |
| INVALIDATED | yes |
| EXPIRED | yes |
| COMPLETED | use CLOSED / TP_FINAL_HIT |

Full lifecycle: CREATED → VALIDATING → VALID / VALID_WITH_WARNING → WAITING_ENTRY → TRIGGERED → ACTIVE → TP1_HIT / TP2_HIT / TP_FINAL_HIT / SL_HIT / AMBIGUOUS_EXIT / EXPIRED / INVALIDATED / CANCELLED / FAILED / CLOSED.

## Properties (typical payload)

symbol, direction, timeframe, entry, stopLoss, takeProfit / TP1/TP2/final, confidenceScore / ruleScore, strategyId/version, reasons, sessions, featuresAtSignal, optional `aiContext`, `activity` on snapshot at create.

See [state machine](../signals-lifecycle/state-machine.md) for allowed transitions.
