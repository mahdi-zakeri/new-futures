# Volume

**Status:** IMPLEMENTED with known defaulting bugs in the **feature** engine (not activity).

## Features

`volume_sma`, `volume_ema`, `relative_volume`, `volume_ratio`, `volume_change`, `volume_acceleration`, `volume_percentile`, `volume_zscore`, `volume_class` (EXTREME/HIGH/ELEVATED/NORMAL).

Input series is **USDT notional** (`Klines.amount` from the contract kline `amount` array), not contract count (`Klines.vol`). `contractSize` cancels in a self-ratio, but price moves inside the 20-bar window, so notional RVOL is the economically correct question. Missing/zero `amount` → feature UNAVAILABLE (no silent fallback to `vol`).

**Caveat:** when `amount` is present but the 20-bar SMA is 0, `relative_volume` in `compute_features` still becomes **1.0** (legacy short-series fallback). Lifecycle may treat `rel_vol == 0` as pass. Activity marks UNAVAILABLE if RVOL is None or ≤ 0. Vol-expansion stays `None` below 21 amount bars.

## Universe

Volume anomaly score (weight 0.20), flags `volumeIncreasing` / `unusualVol`, alert `VOLUME_ANOMALY`.

## Tape

`deal_features`: trade_count, taker buy share (`T=1`). Activity `trade_activity` uses deal count vs EWMA when both exist.

## Missing

Full historical volume profile, footprint, CVD as a first-class stored series.
