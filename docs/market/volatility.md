# Volatility

**Status:** IMPLEMENTED (two layers).

## 24h / universe (`score_universe`)

- Cross-sectional volatility score (default weight 0.20)
- Parkinson / realized vol on **Hour4** when klines exist
- Flags: `unusualVol`, `volIncreasing`
- Alert: `VOLATILITY_SPIKE`

## Per-TF features (`compute_features`)

| Feature | Notes |
|---------|--------|
| ATR, ATR_percentage | Wilder-style via analytics helpers |
| rolling_stdev, rolling_return_volatility | window on closes |
| volatility_percentile | rank in lookback |
| volatility_ratio | current ATR / prior ATR |
| volatility_class | EXTREME / HIGH / NORMAL / LOW |

## Activity

`relative_volatility` component; event `VOLATILITY_EXPANSION` if `volatility_ratio` ≥ 1.5.

## Missing

Named “volatility regime HMM”, implied vol, options surface.
