# Volume

Reuses `compute_features`: `relative_volume`, percentile, z-score, acceleration.

Volume states (deterministic):

| State | Rule |
|-------|------|
| VOLUME_CLIMAX | RVOL ≥ 3 |
| VOLUME_EXPANSION | RVOL ≥ 2 |
| HIGH_VOLUME | RVOL ≥ 1.5 |
| VOLUME_DRYUP | 0 < RVOL < 0.6 |
| NORMAL_VOLUME | otherwise |

High volume is **not** a trade. It raises participation evidence only.
