# Signal invalidation breakdown — 2026-09-04

**Read-only analysis.** Nothing here modifies any signal, strategy config, or STORE 
state — GET requests only, against the running app's own existing 
`GET /api/v1/trading/signals` endpoint. Raw distributions only — no claim that any 
strategy or threshold is miscalibrated; that judgment is left to the reader.

## Investigation: two distinct invalidation paths, two authoritative reason fields

Confirmed by reading `app/trading/lifecycle.py`, `app/trading/lifecycle_validate.py`, 
`app/trading/signals.py`, and `app/trading/risk.py`:

1. **Lifecycle revalidation** (`lifecycle.py::apply_signal` -> `transition()`, ~line 
307): a signal that already passed its strategy's own gates is re-checked 
periodically against `lifecycle_validate.py`'s fixed hard-rule set — `htf_trend`, 
`liquidity`, `spread`, `max_age`, `entry_chase`, `session` — or a decayed composite 
score (fallback category `score_threshold`). On failure, `transition()` sets 
`signal["statusReason"]` to a comma-joined list of the failed rule ids. This is a 
small, already-canonical, closed vocabulary — no numeric values embedded in the 
category names themselves (a numeric detail, where the rule has one, lives 
separately in that signal's last `validations[-1]["hard"]` entry).
2. **Creation-time rejection** (`signals.py::build_signal`, ~line 86-87): a signal 
whose strategy conditions passed but `risk.py::validate()`'s portfolio/risk checks 
failed (`cooldown`, `duplicate signal`, exposure/drawdown limits, ...) — or one whose 
strategy conditions failed but a risk check also happened to fail — is recorded as 
INVALIDATED immediately and **never reaches `transition()`/`statusReason` at all**. 
For these, `statusReason` is `None` and `signal["reasons"]["failed"]` (the merged 
strategy-gate + risk-gate failure strings) is the only record of why.

**This script reads `statusReason` when present, and falls back to `reasons.failed` 
only when it is not** — using whichever field is actually authoritative per signal, 
not just each signal's original creation-time reasons as the task brief's own example 
reason strings (`"relative volume 0.30x"`, `"RSI 58.6"`, `"cooldown"`, 
`"session blocked"`) assumed. In practice, on this run's live data, the large 
majority of invalidations are creation-time rejections (path 2) — see below.

## Sample size

`GET /api/v1/trading/signals` hardcodes `items[:200]` (see `app/api/trading.py`) with no pagination parameter, and the API process's own `STORE.signals` is independently capped at `redis_cache_max_signals` (default 200) by the Redis cross-process cache trim in `app/storage/persist.py::cache_trading()` — confirmed empirically this run: filtering with `?status=INVALIDATED` returned the exact same count as the unfiltered call's INVALIDATED subset, proving the cap binds before status filtering even applies, not at the endpoint's own trailing slice. The **true** generation history lives only in the worker process's own live `STORE.signals`, capped at 500 by `app/trading/signals.py::merge_signals(limit=500)` — and since `INVALIDATED` is not in `lifecycle.py::PROTECTED_MERGE`, invalidated signals are the *first* candidates dropped as that 500-cap is exceeded. This script, reading only the existing HTTP API (per the task's constraint against inventing a new connection method), cannot see past the ~200-signal window below — this is a real, reportable ceiling, not a bug in this script.

- Signals fetched this run: **200**
- Of those, INVALIDATED: **163**
- Status breakdown: `AMBIGUOUS_EXIT`=1, `CANDIDATE`=35, `INVALIDATED`=163, `SL_HIT`=1

## Per-strategy breakdown

### `mean_reversion`

- Fired (any status, this sample): **50** · Invalidated: **42** 
· Invalidation rate (this sample): **84.0%**
- Reason source: `reasons.failed`=37, `statusReason`=5

**Market-condition reasons** (ranked by frequency — a signal can appear under more than one category if multiple conditions failed together):

| category | count | min | median | max | n with value |
|---|---:|---:|---:|---:|---:|
| distance from mid | 33 | 0.293 | 2.761 | 4.997 | 33 |
| RSI not extreme | 21 | 33.5 | 42.5 | 67.7 | 21 |
| regime TREND_UP | 18 | — | — | — | 0 |
| regime TREND_DOWN | 12 | — | — | — | 0 |
| volatility EXTREME | 5 | — | — | — | 0 |
| htf_trend | 5 | — | — | — | 0 |
| spread above maximum | 1 | — | — | — | 0 |

**Operational/structural reasons** (rate-limiting, not a market-condition read — kept separate so they don't dilute the above):

| category | count |
|---|---:|
| cooldown | 36 |
| NO_SIGNAL_DATA_STALE | 10 |
| duplicate signal | 4 |

### `momentum_breakdown_short`

- Fired (any status, this sample): **50** · Invalidated: **42** 
· Invalidation rate (this sample): **84.0%**
- Reason source: `reasons.failed`=37, `statusReason`=5

**Market-condition reasons** (ranked by frequency — a signal can appear under more than one category if multiple conditions failed together):

| category | count | min | median | max | n with value |
|---|---:|---:|---:|---:|---:|
| no breakdown close | 25 | — | — | — | 0 |
| 1h trend TREND_UP | 22 | — | — | — | 0 |
| RSI | 21 | 15.8 | 46.5 | 75.9 | 21 |
| 15m trend TREND_UP | 18 | — | — | — | 0 |
| relative volume | 16 | 0.51 | 0.955 | 1.47 | 16 |
| 15m trend RANGE | 7 | — | — | — | 0 |
| 1h trend RANGE | 7 | — | — | — | 0 |
| htf_trend | 5 | — | — | — | 0 |
| spread | 1 | 0.283 | 0.283 | 0.283 | 1 |
| spread above maximum | 1 | — | — | — | 0 |

**Operational/structural reasons** (rate-limiting, not a market-condition read — kept separate so they don't dilute the above):

| category | count |
|---|---:|
| cooldown | 36 |
| NO_SIGNAL_DATA_STALE | 10 |
| duplicate signal | 2 |

### `momentum_breakout_long`

- Fired (any status, this sample): **50** · Invalidated: **41** 
· Invalidation rate (this sample): **82.0%**
- Reason source: `reasons.failed`=36, `statusReason`=5

**Market-condition reasons** (ranked by frequency — a signal can appear under more than one category if multiple conditions failed together):

| category | count | min | median | max | n with value |
|---|---:|---:|---:|---:|---:|
| no breakout close | 35 | — | — | — | 0 |
| RSI | 31 | 15.8 | 34.0 | 75.9 | 31 |
| relative volume | 16 | 0.51 | 0.955 | 1.47 | 16 |
| 15m trend TREND_DOWN | 12 | — | — | — | 0 |
| 1h trend TREND_DOWN | 8 | — | — | — | 0 |
| 15m trend RANGE | 7 | — | — | — | 0 |
| 1h trend RANGE | 7 | — | — | — | 0 |
| htf_trend | 5 | — | — | — | 0 |
| spread | 1 | 0.283 | 0.283 | 0.283 | 1 |
| spread above maximum | 1 | — | — | — | 0 |

**Operational/structural reasons** (rate-limiting, not a market-condition read — kept separate so they don't dilute the above):

| category | count |
|---|---:|
| cooldown | 35 |
| NO_SIGNAL_DATA_STALE | 10 |
| duplicate signal | 4 |

### `mtf_trend_continuation`

- Fired (any status, this sample): **50** · Invalidated: **38** 
· Invalidation rate (this sample): **76.0%**
- Reason source: `reasons.failed`=37, `statusReason`=1

**Market-condition reasons** (ranked by frequency — a signal can appear under more than one category if multiple conditions failed together):

| category | count | min | median | max | n with value |
|---|---:|---:|---:|---:|---:|
| no structural setup | 11 | 0.0163 | 1.9437 | 983.43 | 11 |
| no 1h/4h alignment | 11 | -0.0115 | -0.0001 | 0.0406 | 11 |
| volatility EXTREME blocked | 5 | — | — | — | 0 |
| breakout without volume | 2 | 0.86 | 1.105 | 1.35 | 2 |
| regime RANGE disabled | 2 | — | — | — | 0 |
| RSI past exhaustion | 2 | 16.9 | 18.45 | 20.0 | 2 |
| structural stop too wide | 2 | 2.89 | 3.1 | 3.31 | 2 |
| liquidity class LOW | 1 | — | — | — | 0 |
| spread above maximum | 1 | — | — | — | 0 |
| htf_trend | 1 | — | — | — | 0 |
| regime BREAKDOWN opposes LONG | 1 | — | — | — | 0 |

**Operational/structural reasons** (rate-limiting, not a market-condition read — kept separate so they don't dilute the above):

| category | count |
|---|---:|
| cooldown | 36 |
| NO_SIGNAL_DATA_STALE | 10 |
| duplicate signal | 4 |

## How to re-run

```
python scripts/invalidation_breakdown.py --api-url http://localhost:8000
```

