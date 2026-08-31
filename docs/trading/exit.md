# Exit engine

**Status:** IMPLEMENTED in lifecycle + paper.

| Exit | Status |
|------|--------|
| ATR SL / TP | IMPLEMENTED (`geometry` atr_stop_mult / atr_target_mult) |
| Structure SL | MISSING |
| Trailing SL | IMPLEMENTED (`trailing_stop`) |
| Break-even | IMPLEMENTED |
| TP1 / TP2 / TP final | IMPLEMENTED |
| Partial exit | IMPLEMENTED (fractions) |
| Time exit | via EXPIRED / max age, not a separate “bars in trade” template |
| Signal reversal | INVALIDATED if HTF flips (hard rule) |
| Ambiguous bar (SL and TP same bar) | AMBIGUOUS_EXIT |

Backtest uses a simpler close-on-bar model; do not quote backtest exits as lifecycle exits.
