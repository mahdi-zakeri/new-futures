# Signal validation

**Status:** IMPLEMENTED (`lifecycle_validate.evaluate_rules`).

```
Strategy pass
 → risk.validate (create)
 → CREATED → VALIDATING
 → hard/soft revalidation on later bars
 → WAITING_ENTRY / INVALIDATED / EXPIRED
 → optional AI policy stamp (does not rewrite hard fails)
```

## Hard (critical)

htf_trend, liquidity, spread, max_age, entry_chase, optional session match.

## Soft (warning)

rel_volume, funding cap.

## Results

`PASS` path → VALID or VALID_WITH_WARNING. Hard fail → INVALIDATED. Stale market data → `DATA_STALE` (skip, do not invent a verdict).

Rejection strings also from `risk.validate` at create: `NO_SIGNAL_DATA_STALE`, liquidity/spread/RR/exposure/daily loss/drawdown/duplicate/cooldown/session/invalid size.

News validation as a hard gate: **MISSING** (policy stamp only).
