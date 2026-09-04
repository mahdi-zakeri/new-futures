# MTF Trend Continuation (`mtf_trend_continuation`)

Version `continuation:v1.2` — BASELINE_V1 plus a configurable middle-timeframe archetype (`trend_timeframe_regime`). Conservative defaults, **not** optimized. Default `AGREE_WITH_HTF` is the v1.0/v1.1 continuation gate (unchanged).

**No AI / ML / LLM / OpenRouter.** `ruleScore` is grouped satisfied-rule strength on 0-100. It is **not** a probability of profit and does not predict the future. Historical backtest numbers are not future expectation.

This is a **fourth** catalog strategy. It does not replace `momentum_breakout_long`, `momentum_breakdown_short`, or `mean_reversion`, and it does not re-implement the Feature, Regime, Session, Risk, Signal, or Lifecycle engines — it consumes them.

## Objective

Capture continuation of an established higher-timeframe move, entering on a **structural event** (breakout or pullback) with volume and momentum confirmation, while rejecting low-volume breakouts, ranges, late/chased entries, exhaustion, thin liquidity, and opposing context.

It does not try to pick tops or bottoms.

## Layered decision ladder

Hierarchical, not `sum(all indicators)`. Any **hard** failure stops the ladder.

```mermaid
flowchart TD
  L1[Layer 1 market filter]
  L2[Layer 2 HTF direction plus trend TF]
  L3[Layer 3 regime allowlist]
  L4[Layer 4 structure breakout or pullback]
  L5[Layer 5 volume confirmation]
  L6[Layer 6 momentum confirmation]
  L7[Layer 7 microstructure]
  L8[Layer 8 BTC context]
  L9[Layer 9 session]
  L10[Layer 10 extension and stop width]
  L11[Rule score and tier]
  No[NO_SIGNAL or CANDIDATE]
  L1 --> L2 --> L3 --> L4 --> L5 --> L6 --> L7 --> L8 --> L9 --> L10 --> L11
  L1 -->|hard fail| No
  L2 -->|hard fail| No
  L3 -->|hard fail| No
  L4 -->|hard fail| No
  L5 -->|hard fail| No
  L6 -->|exhaustion| No
  L10 -->|chased or stop too wide| No
  L11 -->|below valid score| No
```

## Timeframes

| TF | Role | Source |
| --- | --- | --- |
| `htf_timeframe` (default 4h) | macro direction | native `Hour4` or aggregated from `Min60` |
| `trend_timeframe` (default 1h) | continuation stack **or** consolidation, see archetypes | native interval (e.g. `Min60`, `Min15`) |
| `timeframe` entry (default 15m) | setup, volume, momentum, pullback-to-EMA | native interval (e.g. `Min15`, `Min1`) |

`analyze_timeframes()` scores every kline interval present on the snapshot (`Min1`/`Min15`/`Hour4` included). Missing HTF or trend-TF data is a **hard fail** (`... unavailable`), never a guessed trend.

## Archetypes (`trend_timeframe_regime`)

One function, two middle-TF requirements. Catalog / `evaluate_all` `config_override` / `ReplayIn.config` / `STORE.custom_strategies` all pass the same `cfg` dict.

| Value | Default | Layer 2 hard gate | Typical stack |
| --- | --- | --- | --- |
| `AGREE_WITH_HTF` | yes | HTF not opposing; trend-TF `EMA{ema_fast}` vs `EMA{ema_slow}` and `EMA_slope` stacked with that direction | 4h trend, 1h trend, 15m breakout or pullback |
| `RANGE` | no | HTF is `TREND_UP` or `TREND_DOWN`; trend TF is `RANGE`. Direction = HTF. Trend-TF EMA stack is **not** used (a range is usually flat). | 4h trend, 15m range, 1m pullback to `EMA{pullback_ema}` |

`disabled_regimes` still applies to **entry-TF** `primaryRegime` (from `compute_features` on the entry series), not to the trend TF. A 1m pullback inside a 15m range can still be `TREND_UP` on the 1m; if the entry TF itself is `RANGE`, keep `RANGE` out of `disabled_regimes` for that variant.

**PULLBACK** uses `values[f"EMA{pullback_ema}"]` on the **entry** snapshot (full `compute_features()`, including `EMA60`). Period 60 needs no special case. `mtf.CARRY_VALUES` does not need EMA60 — that subset is only the trend-group stack on higher TFs.

## Feature groups (7 groups, one vote each)

| Group | Cap | Inputs (all already computed) |
| --- | --- | --- |
| Trend | 25 | HTF `ema_trend`; trend-TF `EMA50`/`EMA200`/`EMA_slope` **or** RANGE; entry-TF trend |
| Structure | 25 | `range_high_N` / `range_low_N`, `EMA21`, `ATR`, bar close direction |
| Volume | 15 | `relative_volume`, `volume_rel_prev` |
| Momentum | 15 | `RSI`, `RSI_slope` |
| Microstructure | 10 | `orderbook_imbalance`, `depth` |
| Context | 10 | BTC 15m trend/volatility, session, `funding_class` |
| MarketFilter | hard only | `liquidity_class`, `liquidityScore`, `spread_percentage`, `volatility_class` |

EMA50, EMA200, slope and alignment are **one** Trend vote, not four.

Rejected for v1 (not available, redundant, or unexplainable at low cost): VWAP, MACD, stochastic, ADX/DI, volume profile, liquidations, news, 1m order-book walls.

### Feature-engine additions for this strategy

`technical:v1.5` adds only:

- `RSI_slope` — RSI now minus RSI 3 bars ago (points)
- `volume_rel_prev` — previous bar volume / 20-bar volume SMA
- `range_high_10/20/50`, `range_low_10/20/50` — closed-bar extremes excluding the current bar

`breakout_level` / `breakdown_level` / `breakout_up` / `breakdown` are unchanged. This strategy deliberately does **not** use `breakout_up`, because that flag mixes structure with `relative_volume >= 1.5`; keeping structure and volume separate is what makes the volume ablation meaningful.

## Hard rules (fail → no signal)

1. Liquidity: `liquidityScore >= min_liquidity_score`, and `liquidity_class != LOW` when `block_low_liquidity`
2. Spread: `spread_percentage <= max_spread_percentage`
   (rules 1b and 2 are only evaluated when an order book is present; see "No order book" below)
3. Volatility: `volatility_class` not in `blocked_volatility_classes`
4. HTF available and not opposing (LONG: not `TREND_DOWN`). `RANGE` archetype: HTF must be `TREND_UP` or `TREND_DOWN`
5. `AGREE_WITH_HTF`: trend-TF EMA stack aligned (LONG: `EMA50 > EMA200` and `EMA_slope > 0`). `RANGE`: trend TF `ema_trend == RANGE`
6. Entry-TF regime not opposing and not in `disabled_regimes`
7. A structural setup exists (breakout **or** pullback)
8. Volume confirmation for the chosen setup
9. Momentum on the correct side of `rsi_neutral`, and not past `rsi_exhaustion`
10. Session in `allowed_sessions`
11. Not extended: `|close - setup_ref| / ATR <= max_extension_atr`
12. Stop width in `[min_stop_atr, max_stop_atr] × ATR`
13. Rule score `>= valid_score`

Data freshness is enforced upstream by `risk.validate` (`NO_SIGNAL_DATA_STALE`) and by the lifecycle validator (`DATA_STALE`); the strategy snapshot itself carries no clock.

### No order book

Depth-derived values (`depth`, `spread_percentage`, `orderbook_imbalance`, `liquidity_class`) do not exist in a kline-only snapshot, which is every backtest. Absent a book, `classify_liquidity` reports `LOW` because depth is zero — that is *unknown*, not *bad*. So:

- the `liquidity_class` and spread gates are skipped when `depth <= 0`, and `conditions.market_filter` reports `NEUTRAL`
- the microstructure group scores `NEUTRAL` (half its cap) instead of failing
- `run_backtest` scores liquidity with `NO_BOOK_LIQUIDITY_SCORE` (70) and states this in `liquidityAssumption` on every result

Without this, one unavailable input would have silently muted the whole strategy in every backtest — zero trades that look like "no opportunities" rather than "gate could not be evaluated".

## Soft rules (warning / score only, never override a hard rule)

- RSI inside `[rsi_min, rsi_max]` and `RSI_slope >= rsi_slope_min`
- Volume strength above the threshold (magnitude, not the binary gate)
- Order-flow agreement (`micro_severity: warning | hard | off`)
- BTC agreement for non-BTC symbols (`btc_mode: warning | hard | off`)
- Session quality bonus for preferred sessions/overlap
- Funding not extreme against the direction
- Pullback bar was low-volume (spirit of "pullback volume < impulse volume")

## Setups

**BREAKOUT (LONG).** `close > range_high_N` (N = `breakout_lookback` ∈ {10, 20, 50}), bar closed up, `relative_volume >= min_relative_volume`. Setup reference = the broken level. SHORT mirrors with `range_low_N`.

**PULLBACK (LONG).** HTF trend up (and, unless `trend_timeframe_regime=RANGE`, trend TF stacked with it), `|close - EMA{pullback_ema}| / ATR <= pullback_tolerance_atr` (default EMA21; set `pullback_ema` to 60 for EMA60), structure intact (`low > range_low_10`), continuation bar (closed up and `RSI_slope >= 0`), and volume expansion `relative_volume >= volume_rel_prev * pullback_reentry_vol_mult`. Setup reference = that EMA. SHORT mirrors.

`setup_mode`: `auto` (breakout first, then pullback), `breakout`, or `pullback`.

## Rule score and tiers

`ruleScore = Σ cap_group × satisfied_fraction_group`, rounded, 0-100.

| Tier | Condition |
| --- | --- |
| `HIGH_QUALITY_SIGNAL` (`A+`) | score ≥ `high_quality_score` and no warnings |
| `VALID_SIGNAL` (`A`) | score ≥ `valid_score` |
| `CANDIDATE` (`B`) | score ≥ `candidate_score` |
| `NO_SIGNAL` (`C`) | below that, or any hard failure |

Only `VALID_SIGNAL` / `HIGH_QUALITY_SIGNAL` set `pass = true` and therefore reach `CREATED`. Everything else is stored as `CANDIDATE` for audit, exactly like the other strategies.

## Geometry

Structure + volatility, never a bare percentage:

- LONG: `stop = range_low_S - ATR × sl_atr_buffer` (S = `swing_lookback`)
- SHORT: `stop = range_high_S + ATR × sl_atr_buffer`
- Falls back to the ATR stop from `risk.geometry` if the structural stop lands on the wrong side or is tighter than `min_stop_atr × ATR`
- `risk = |entry - stop|`, final target `= entry ± tp_final_r × risk`
- `TP1 = tp1_r`, `TP2 = tp2_r` R, remainder runs behind the trail

TP levels reach the lifecycle as fractions of the entry→final-target distance (`tp1_r / tp_final_r`, `tp2_r / tp_final_r`), which is what `attach_lifecycle` expects.

`min_risk_reward` is still enforced by `risk.validate`, but because targets are R-multiples the binding risk constraint is `max_stop_atr` — a structurally distant stop is rejected instead of being silently compensated by a distant target.

## Signal payload additions

On top of the standard signal fields:

```json
{
  "strategy": "MTFTrendContinuation",
  "setup": "BREAKOUT",
  "ruleScore": 87,
  "ruleScoreKind": "RULE_SCORE",
  "quality": "A",
  "signalTier": "VALID_SIGNAL",
  "groupScores": {"trend": 25, "structure": 25, "volume": 15, "momentum": 11, "microstructure": 5, "context": 6},
  "conditions": {"trend": "PASS", "structure": "PASS", "volume": "PASS", "momentum": "PASS", "microstructure": "NEUTRAL", "btc_context": "PASS", "session": "PASS", "extension": "PASS"}
}
```

`conditions` values: `PASS`, `WARN`, `FAIL`, `NEUTRAL` (data unavailable — degraded, not failed).

## Validation integration

Reuses `lifecycle_validate.evaluate_rules` unchanged. The strategy ships a `lifecyclePolicy` on each signal so re-validation, decay and expiry use strategy-specific numbers: `signal_max_age_s`, `invalidation_threshold`, `minimum_rule_score`, `entry_chase_atr` (mirrors `max_extension_atr`), `entry_mode`.

Hard re-validation failure → `INVALIDATED`. Soft only → `VALID_WITH_WARNING`. Age → `EXPIRED`. `EXPIRED` is never reported as `FAILED`.

## Position management integration

v1 uses the existing lifecycle position path (`apply_position`): TP1/TP2 partials, break-even at `be_at_r`, ATR trail after `trail_at_r`, stop only ever moves in the risk-reducing direction.

When the position-management engine from `docs/position-management/` lands, the same config feeds `evaluate_open_position` for HOLD/REDUCE/TRAIL/MOVE_TP. ADD and REVERSE are out of scope for this strategy (never add to a loser; a reversal must be a fresh independent signal).

## Parameters (BASELINE_V1)

| Group | Parameter | Default |
| --- | --- | --- |
| TREND | `htf_timeframe` | `4h` |
| | `trend_timeframe` | `1h` |
| | `trend_timeframe_regime` | `AGREE_WITH_HTF` (`RANGE` = HTF trend + middle TF consolidating) |
| | `timeframe` (entry) | `15m` |
| STRUCTURE | `setup_mode` | `auto` |
| | `breakout_lookback` | `20` |
| | `swing_lookback` | `10` |
| | `pullback_ema` | `21` |
| | `pullback_tolerance_atr` | `0.6` |
| VOLUME | `min_relative_volume` | `1.5` |
| | `pullback_reentry_vol_mult` | `1.1` |
| | `pullback_volume_hard` | `true` |
| MOMENTUM | `rsi_neutral` | `50` |
| | `rsi_min` / `rsi_max` | `52` / `68` |
| | `rsi_slope_min` | `0.0` |
| | `rsi_exhaustion` | `78` |
| VOLATILITY | `max_extension_atr` | `1.5` |
| | `min_stop_atr` / `max_stop_atr` | `0.5` / `2.5` |
| | `sl_atr_buffer` | `0.25` |
| | `blocked_volatility_classes` | `["EXTREME"]` |
| RISK | `min_risk_reward` | `1.5` |
| | `tp1_r` / `tp2_r` / `tp_final_r` | `1.0` / `2.0` / `3.0` |
| | `tp1_close_pct` / `tp2_close_pct` | `0.3` / `0.3` |
| | `be_at_r` / `trail_at_r` | `1.0` / `2.0` |
| | `trail_kind` / `trail_atr_multiplier` | `atr` / `2.0` |
| SESSION | `allowed_sessions` | `LONDON`, `NEW_YORK`, `LONDON_NEW_YORK` |
| | `preferred_sessions` | `LONDON_NEW_YORK` |
| REGIME | `disabled_regimes` | `["RANGE"]` |
| CONTEXT | `btc_mode` | `warning` |
| | `micro_severity` | `warning` |
| | `micro_threshold` | `0.25` |
| LIQUIDITY | `min_liquidity_score` | `40` |
| | `max_spread_percentage` | `0.25` |
| | `block_low_liquidity` | `true` |
| SCORE | `candidate_score` / `valid_score` / `high_quality_score` | `55` / `70` / `85` |
| | `group_caps` | trend 25, structure 25, volume 15, momentum 15, microstructure 10, context 10 |
| VALIDATION | `signal_max_age_s` | `1800` |
| | `invalidation_threshold` | `45` |

SHORT mirrors the RSI band automatically (`100 - rsi_max`, `100 - rsi_min`, `100 - rsi_exhaustion`) so LONG and SHORT stay symmetric from one set of numbers.

Ablation switches: `use_volume`, `use_momentum`, `use_microstructure`, `use_btc_context`, `use_session_filter`, `use_extension_filter` (all `true` in baseline). Turning one off removes both its hard gate and its score contribution, so the group's real contribution is measurable.

## Backtest plan

Same `run_backtest` path, `strategyId=mtf_trend_continuation`, config copied per run (the catalog is never mutated). Same-bar TP+SL stays CONSERVATIVE / `AMBIGUOUS_EXIT`.

1. **Baseline** across several symbols (BTC + majors + a few alts), reported `by_session`, `by_regime`, `by_hour`, `by_day_of_week`. No optimization first.
2. **Sensitivity** on parameters that are genuinely wired: `breakout_lookback` ∈ {10, 20, 50}, `min_relative_volume` 1.3-1.8, `max_extension_atr` 1.0-2.0, `sl_atr_buffer` 0.15-0.4, RSI band ±3. Prefer **plateaus** over single peaks; a lone spike is treated as noise.
3. **Walk-forward** with the existing helper; `LOW_ROBUSTNESS` when most OOS windows are negative.
4. **Ablation** (mandatory): ALL, then each of `use_volume`, `use_momentum`, `use_microstructure`, `use_btc_context`, `use_session_filter`, `use_extension_filter` off. Report trade count, win rate, profit factor, expectancy, max drawdown, Sharpe, average R.
5. Never conclude from one month of one symbol on one timeframe.

Backtests run one symbol at a time, so BTC context is unavailable there (`NEUTRAL`). BTC-context value must therefore be judged live/paper or by a dedicated multi-symbol study, not from a single-symbol ablation.

### How to run it

```bash
POST /api/v1/trading/backtests            # baseline, strategyId=mtf_trend_continuation
POST /api/v1/trading/backtests/ablation   # ALL + one group disabled per run
POST /api/v1/trading/backtests/sweep      # one parameter at a time (CONTINUATION_GRID by default)
POST /api/v1/trading/backtests/sensitivity
POST /api/v1/trading/backtests/walk-forward
```

Offline, fetching klines straight from Ourbit and printing a markdown report (baseline, ablation, sweep, walk-forward, by session/regime):

```bash
python scripts/continuation_research.py --symbols BTC_USDT,ETH_USDT,SOL_USDT --json-out /tmp/continuation.json
```

Every run copies the config with `deepcopy`, so `STRATEGIES` is never mutated — a sweep cannot leak parameters into the live catalog. Results carry `strategyVersion`, `featureVersion` and `liquidityAssumption` for reproducibility.

## Monitoring

Existing metrics already label by strategy: `signals_generated{strategy="mtf_trend_continuation"}`, `signals_invalidated`, `signals_triggered`, plus `/lifecycle/metrics` and `/strategies/{id}/signal-performance` and `/validation-performance`. Setup mix (breakout vs pullback) is available from the signal rows; ablation output belongs to backtest results, not Prometheus.

## Files

| File | Change |
| --- | --- |
| `app/trading/features.py` | `RSI_slope`, `volume_rel_prev`, `range_high/low_10/20/50`; version `technical:v1.5` |
| `app/trading/mtf.py` | `perTimeframeValues` (small numeric subset per timeframe) |
| `app/trading/strategies.py` | `mtf_trend_continuation` (one function, both directions, `trend_timeframe_regime`) + catalog `continuation:v1.2` |
| `app/trading/risk.py` | `geometry_from_stop` |
| `app/trading/signals.py` | honor `geometry` / `lifecyclePolicy` hints, carry strategy extras |
| `app/trading/pipeline.py` | optional `btc_context` attached to the snapshot |
| `app/trading/versions.py` | feature + catalog version bump |
| `app/trading/backtest.py` | `ablation`, `param_sweep`, `CONTINUATION_GRID`, multi-timeframe snapshots, no-book liquidity |
| `app/api/trading.py` | `POST /backtests/ablation`, `POST /backtests/sweep` |
| `scripts/continuation_research.py` | offline baseline / ablation / sweep / walk-forward runner |
| `apps/web/app/strategies/[id]`, `apps/web/app/signals` | decision layers, setup, grade, group scores, layer conditions |

`lifecycle.py`, `paper.py`, `risk.validate` and the Ourbit ingest keep their existing behaviour; `backtest.py` gained the research entry points but the trade loop is unchanged.
