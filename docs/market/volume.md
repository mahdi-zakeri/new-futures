# Volume

**Status:** IMPLEMENTED with known defaulting bugs in the **feature** engine (not activity).

## Features

`volume_sma`, `volume_ema`, `relative_volume`, `volume_ratio`, `volume_change`, `volume_acceleration`, `volume_percentile`, `volume_zscore`, `volume_class` (EXTREME/HIGH/ELEVATED/NORMAL).

**Caveat:** `relative_volume` in `compute_features` becomes **1.0** if SMA is 0. Lifecycle may treat `rel_vol == 0` as pass. Activity computes RVOL from **prior** 20 bars and marks UNAVAILABLE if baseline is 0.

## Universe

Volume anomaly score (weight 0.20), flags `volumeIncreasing` / `unusualVol`, alert `VOLUME_ANOMALY`.

## Tape

`deal_features`: trade_count, taker buy share (`T=1`). Activity `trade_activity` uses deal count vs EWMA when both exist.

## Missing

Full historical volume profile, footprint, CVD as a first-class stored series.
