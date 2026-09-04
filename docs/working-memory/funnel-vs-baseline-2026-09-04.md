# Funnel Stages 1–4 vs ungated Stage 5 — 2026-09-03

**coverage:** `FULL` (Arm B) / `PARTIAL` (Arm A)  
**runtime:** 4945.2s  
**kind:** `SIMULATED_HISTORICAL_OUTCOME` — not a forecast.

## Verdict

**TOO_THIN**

Arm B N=54, Arm A N=5. Need at least 30 baseline trades and 15 funnel-attributed trades before claiming the pre-filter helps or hurts. Keep Stages 1–4 as an unvalidated narrowing layer until a larger sample exists.

## Investigation

### 1. Can Stages 2/3 run on historically truncated klines?

Yes for reconstruction, with caveats. `score_timeframe()` and `detect_pattern()` are 
pure functions of closed bars; `refresh_activity()` already calls `slice_completed()`. 
`refresh_vol_expansion()` likewise scores at `now_ms`. This script therefore calls the 
**real** `stage1_eligibility`, `stage2_activity`, `stage3_coherence`, and `stage4_routing` 
on a `MemoryStore` whose klines are the fetched history — it does not reimplement ranking 
or pattern logic.

Live Stages 2–4 read `STORE.activity` (and Redis weight ZSETs). Historical reconstruction 
uses the memory fallback of `_weight_ranking` (redis=None). Deals, OI, depth, and session 
RVOL rings are empty, so activity coverage is **PARTIAL** (price/vol/volume components 
only). Stage 2 `min_activity_score` / `min_weight` stay `None`, matching `run_funnel` 
defaults — narrowing is top_k by vol-expansion weight, then coherent patterns 
`SUSTAINED, FULL_EXPANSION, HTF_EXPANSION`, then catalog `direction`/`kind` routing.

Stage 1 historically is **not** the live Redis-trimmed admitted set 
(`redis_cache_max_activity_symbols`). It is “symbols we fetched and that 
`refresh_activity` scored.” That is disclosed as a universe proxy, not identity.

### 2. Historical kline depth (this run, this exchange)

Ourbit contract kline pulls have no pagination here (same as `continuation_research.py`). 
Depth is whatever one `GET /contract/kline/{symbol}` returns.

| interval | symbols | min bars | median bars | max bars | median span (days) |
|---|---:|---:|---:|---:|---:|
| Min1 | 20 | 1999 | 2000 | 2000 | 1.39 |
| Min5 | 20 | 1999 | 2000 | 2000 | 6.94 |
| Min15 | 20 | 1033 | 2000 | 2000 | 20.82 |
| Min30 | 20 | 517 | 2000 | 2000 | 41.65 |
| Min60 | 20 | 259 | 2000 | 2000 | 83.29 |
| Hour4 | 20 | 65 | 2000 | 2000 | 333.17 |
| Day1 | 20 | 11 | 861 | 2000 | 860.5 |

Replay primary TF: `15m` (`Min15`). Window: 2026-08-30T18:30:00+00:00 → 
2026-09-03T22:15:00+00:00 (400 primary bars after warmup clamp).

### 3. Harness reuse (`scripts/continuation_research.py`)

**Reused:** `OurbitClient` + `Klines.from_api` + `online_scope("research_klines")` fetch 
loop (extended to all `ACTIVITY_TFS` intervals, not just entry+HTF).

**Not reused:** `run_backtest`, `param_sweep`, `ablation`, `walk_forward`. Those are a 
single-strategy parameter study. This comparison must use the shared replay clock and 
`evaluate_all` inside `ReplaySession` so Arm A and Arm B cannot drift from live Stage 5.

Walk-forward splits are optional robustness, not the A vs B question. They were left out 
so the sample is not sliced even thinner.

## Methodology

1. Universe: top 20 `_USDT` by live `amount24` (ticker dump N=739).
2. Arm B: for every symbol × catalog strategy, `create_session` → `ReplaySession.run()`. 
Closed paper trades are the baseline. Same fee/slippage/capital as the replay defaults.
3. Funnel snapshots: every `--stride` closed primary bars, reconstruct Stages 1–4 at that 
virtual clock (`top_k=50`, stride=32, lookback snaps=
16). Membership is cached. Lookback warms `activity_history` 
before the first replay bar so Stage 3 is not an artifact of a cold start.
4. Arm A: Arm B trades whose `(symbol, strategyId)` is in the Stage-4 pair set at the 
last snapshot with `ts <= entryTime`. Equivalent to “Stage 5 would not have been asked 
to evaluate this pair.” Replay is not re-run on a smaller symbol list (that would freeze 
membership at t0 and leak look-ahead if t0 were the sample end).

Strategies: `momentum_breakout_long, momentum_breakdown_short, mtf_trend_continuation, mean_reversion`.

## Sample sizes

| arm | N trades | wins | losses | symbols with trades | coverage |
|---|---:|---:|---:|---:|---|
| B ungated replay | 54 | 28 | 26 | 14 | `FULL` |
| A funnel-at-entry | 5 | 2 | 3 | 2 | `PARTIAL` |

Unattributed (entry before first funnel snapshot): **0** (excluded from Arm A, kept in Arm B).

### Strategy mix

| strategy | Arm B | Arm A |
|---|---:|---:|
| `mean_reversion` | 2 | 0 |
| `momentum_breakdown_short` | 29 | 3 |
| `momentum_breakout_long` | 16 | 0 |
| `mtf_trend_continuation` | 7 | 2 |

## Expectancy / win-rate

| metric | Arm B (ungated) | Arm A (Stages 1–4 then gate) |
|---|---:|---:|
| win-rate | 0.5185 | 0.4000 |
| expectancy (net PnL / trade) | 3.348580 | -17.279137 |
| average R | 0.2512 | -0.2420 |
| sum net PnL | 180.823294 | -86.395683 |

Expectancy is **per closed trade**, equal-weighted across symbols. It is not portfolio 
compounding and not live slippage. `coverage: PARTIAL` means do not quote these as a 
validated edge.

## Funnel width on the snapshot grid

Snapshots: **29**. Mean survivors: Stage1 `20.0`, Stage2 `19.38`, Stage3 `3.97`, Stage4 `3.97`, symbol×strategy pairs `7.38`.

If Stage 2 ≈ Stage 1, `top_k` did not bind (universe smaller than 50). Stage 3/4 are then the only pre-filters being tested.

## Caveats

- Universe is a **live** notional ranking (or a hand list), not the historical admitted set.
- Activity/vol-expansion reconstruction lacks tape, OI, and depth; weight ranking is kline-only.
- Funnel membership is sampled every 32 primary bars, not every bar the live funnel could refresh.
- Replay `build_snapshot` is called with `intel=None` (same as `ReplaySession._snapshot`): 
no live spread/liquidity/BTC overlay.
- Small N: one losing continuation trade can dominate expectancy.
- Anti-drift: funnel engine, `evaluate_all`, and replay were not modified for this study.

## How to re-run

```
PYTHONPATH=apps/api python scripts/funnel_vs_baseline.py --dry-run
PYTHONPATH=apps/api python scripts/funnel_vs_baseline.py --top-n 20
```

Last runtime on this machine: **4945.2s**.

