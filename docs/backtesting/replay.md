# Historical strategy replay

Visual bar replay at `/replay`, engine in `apps/api/app/trading/replay.py`, HTTP in `apps/api/app/api/replay.py`.

One trading path. Only the data source differs from live: the replay feed hands the live pipeline
(`build_snapshot` → `evaluate_all` → `build_signal` → `apply_signal` → `apply_position` → paper book)
a window that ends at the virtual clock. Visual play, fast forward and the full-period run all call
the same `ReplaySession.step`.

## Virtual clock

The clock is the **close time** of a primary-timeframe bar: `open + bar duration`. Kline `time` is the
bar open (seconds from Ourbit, ms in fixtures — `mtf.to_ms` normalises both).

Everything downstream uses that timestamp, never `time.time()`: `build_signal(now=…)` sets `createdAt`,
`market_event(ts=…)` drives lifecycle and expiry, `paper.on_signal(now=…)` stamps `openedAt`.

## No look-ahead

- Primary series is cut by index to `[:i+1]`.
- Every other timeframe goes through `mtf.slice_completed`, which keeps only bars whose close is at or
  before the clock. A 1h bar opening at 10:00 is invisible to a 15m bar closing at 10:15.
- `mtf.enrich_klines` still aggregates complete groups only, and it runs *after* the slice.
- The browser is only sent candles up to the cursor: context before the start point, then one candle
  per step. Future bars are not in the page at all.

Tests in `apps/api/tests/test_replay.py` assert that appending later candles leaves the features,
decision trace, events and equity at T unchanged.

## Warmup

A session starts at the first bar where every timeframe the strategy reads is populated
(`ReplaySession._min_start_index`). The trend timeframe needs `ema_slow` bars, others need 25, because
an EMA shorter than its period reads 0. A requested start earlier than that is moved forward and
flagged as `startClamped`. Timeframes missing from the store are aggregated from closed primary bars
and reported as `aggregatedIntervals`.

## Execution

- Entry trigger: `lifecycle.entry_hit` with the signal's `entryMode`. Fill price is the bar close plus
  slippage, which is what live paper trading does — the trigger is intrabar, the fill is not.
- Exits: `lifecycle.apply_position` → `resolve_bar_exit`, so partial TPs, break-even and trailing behave
  exactly as live. Exits fill at the resolved level (`gap_fill_mode`), with no extra exit slippage.
- Same-bar TP and SL: resolved by the session `ambiguity_policy`, `CONSERVATIVE` by default, shown in
  the UI and stored in the session config.
- Fees are charged on entry and on every exit leg and are recorded per position (`feesPaid`).
- Leverage only decides how much margin a position must be affordable at. PnL is marked to market from
  cash plus position value and is never multiplied by leverage. Liquidation is not modelled.
- One position at a time per session. While a signal is live the strategy is still evaluated and traced,
  and a passing evaluation is logged as `SignalSuppressed` rather than silently dropped.

## Session state

`CREATED → RUNNING ⇄ PAUSED → COMPLETED | STOPPED | FAILED`. Illegal transitions are no-ops. `reset`
rewinds the clock and clears signals, the paper book, trades and events. Sessions are in-process in
`STORE.replay_sessions` (8 most recent), like `STORE.backtests`; nothing is persisted yet.

The live `STORE.signals` and `STORE.paper` are never touched.

## Cost

Per bar the feature engine recomputes over a growing window, same as `run_backtest`. Expect tens of
milliseconds per bar, so `POST /replay/{id}/run` over a long period takes minutes. Step and play are
comfortable; the run endpoint is sync so it does not block the event loop.

## Not in this version

Tick replay, portfolio replay, walk-forward and A/B comparison UI, Monte Carlo, chart annotations,
parameter optimisation, WebSocket streaming, persisted sessions, ClickHouse-backed multi-year ranges.
Replay is limited to the candles the API store holds for the symbol.
