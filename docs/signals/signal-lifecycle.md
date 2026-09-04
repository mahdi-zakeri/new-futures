# Signal lifecycle

```
Market event (ticker / closed bar)
 → build_snapshot (features, MTF, regime, session, activity)
 → evaluate_all
 → build_signal (CREATED / CANDIDATE / INVALIDATED)
 → apply_signal (validate → wait → trigger)
 → paper on_signal (if TRIGGERED/ACTIVE)
 → apply_position (TP/SL/BE/trail; trail ATR from snapshot TF unless `trail_atr_timeframe` is set)
 → finalize_outcome (MFE/MAE)
```

Clock: live worker, or replay virtual clock. Backtest skips this diagram and closes on bar using geometry.
