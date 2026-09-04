# Exit engine

**Status:** IMPLEMENTED in lifecycle + paper.

| Exit | Status |
|------|--------|
| ATR SL / TP | IMPLEMENTED (`geometry` atr_stop_mult / atr_target_mult) |
| Structure SL | MISSING |
| Trailing SL | IMPLEMENTED (`trailing_stop`) |

`LifecyclePolicy.trail_atr_timeframe` (`None` by default) chooses which timeframe’s ATR the trail uses:

- **`None` (default):** `snap["values"]["ATR"]` — the live monitoring snapshot, typically the signal’s entry/trigger timeframe (5m/15m). Unchanged from before this field existed.
- **`"4h"` / `"24h"` / …:** ATR from `snap.mtf.perTimeframeValues` for that timeframe (already computed by `analyze_timeframes` on each monitoring tick when those klines are in STORE). No extra exchange fetch. If that TF is missing on the snapshot, ATR is 0 and an ATR/chandelier trail does not move that tick (fail closed — it does not silently fall back to entry ATR).

**Tradeoff:** higher timeframe → wider trail, survives more noise, gives back more profit before the stop; lower timeframe → tighter, protects profit faster, more likely to stop out of a still-valid trend. Set it on the signal via `lifecyclePolicy` (continuation `config.trail_atr_timeframe`, or custom strategy `config.lifecyclePolicy`). There is no policy-editing page in the UI yet — ATR by timeframe is visible on `/vol-expansion/[symbol]`.
| Break-even | IMPLEMENTED |
| TP1 / TP2 / TP final | IMPLEMENTED |
| Partial exit | IMPLEMENTED (fractions) |
| Time exit | via EXPIRED / max age, not a separate “bars in trade” template |
| Signal reversal | INVALIDATED if HTF flips (hard rule) |
| Ambiguous bar (SL and TP same bar) | AMBIGUOUS_EXIT |

Backtest uses a simpler close-on-bar model; do not quote backtest exits as lifecycle exits.
