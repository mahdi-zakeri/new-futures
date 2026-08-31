# Market regime

**Status:** IMPLEMENTED (rule tags, not a hidden Markov model).

**Code:** `app/trading/regime.py`, plus intel tags from `score_universe`.

## States

| State | Source |
|-------|--------|
| TREND_UP / TREND_DOWN / RANGE | `ema_trend` (EMA stack / slope) |
| HIGH_VOLATILITY / LOW_VOLATILITY | vol class or intel |
| BREAKOUT / BREAKDOWN | feature flags or intel tags |
| MOMENTUM_UP / MOMENTUM_DOWN | RSI/ROC side |
| VOLUME_ANOMALY | relative volume |
| REVERSAL / RANGING | intel extras |
| UNKNOWN | fallback |
| ACCUMULATION / DISTRIBUTION | **MISSING** |

## Primary regime

Priority: BREAKOUT → BREAKDOWN → TREND_UP → TREND_DOWN → RANGE → first tag → UNKNOWN.

## Timeframes

Per-TF trend in `mtf.perTimeframe`. Primary snapshot uses entry TF features + intel tags.

## Confidence

No numeric regime confidence. MTF `alignmentScore` is a separate 0–100-ish count of agreeing TFs.

## Transitions

Not a stored state machine. Recomputed each snapshot. Historical behavior: backtest `by_regime` buckets trades by tag at entry.

## Inputs

EMAs, ATR/vol class, breakout_up/breakdown, intel tags. Not news, not AI.
