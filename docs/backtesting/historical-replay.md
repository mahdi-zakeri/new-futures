# Historical replay

**Status:** IMPLEMENTED.

**Code:** `app/trading/replay.py`. UI `/replay`. API `/api/v1/trading/replay`.

Session: CREATED / RUNNING / PAUSED / COMPLETED / STOPPED / FAILED.

Controls: start, pause, resume, stop, step N, run-to-end, reset.

**Candle source:** `CLOSED_CANDLES_ONLY` only. Tick replay **MISSING**. Speed is UI-driven stepping, not a kernel time-scale.

No look-ahead: `slice_completed` + `head(primary, i+1)`. Same `build_snapshot` / `evaluate_all` / lifecycle / paper as live.

In-process only (not Redis). Max sessions capped in API.

See also [backtesting/replay.md](replay.md).
