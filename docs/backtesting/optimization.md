# Parameter optimization

**Status:** PARTIALLY_IMPLEMENTED.

| Method | Status |
|--------|--------|
| One-at-a-time `param_sweep` | IMPLEMENTED |
| `sensitivity` grid (atr_stop_mult × min_relative_volume) | IMPLEMENTED |
| `CONTINUATION_GRID` helper | IMPLEMENTED (not auto-run) |
| Grid search over full cartesian | MISSING as a job |
| Random search | MISSING |
| Bayesian | MISSING |

Overfitting protection: use walk-forward + ablation; do not take the best sweep cell as production without OOS.
