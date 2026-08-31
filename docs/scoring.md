# Scoring

> **DEPRECATED as SSOT (August 2026).** Weights, alert names, and kline list in this file do not match `app/analytics/engine.py`. Use [analytics/scoring.md](analytics/scoring.md) and [market/market-scanner.md](market/market-scanner.md). Activity is documented in [market/market-activity.md](market/market-activity.md), not here.

All scores are 0–100. Cross-sectional ranks use the live universe (percentile). Time-series z-scores use klines when present.

## Inputs

From ticker (always): last, bid1, ask1, high24, low24, volume24, amount24, holdVol, riseFallRate, riseFallValue, index, fair, funding, `riseFallRates.r7/r30` when present.

From klines (enrichment): OHLCV arrays at Min15 / Min60 / Hour4 / Day1.

From depth: spread bps, near-mid notional, book imbalance.

From deals: taker buy vs sell volume (`T=1` buy, `T=2` sell).

From funding history: mean/std of recent fundingRate.

## Building blocks

- Range24 = (high24 − low24) / last
- Log return r = ln(c_t / c_{t-1})
- Realized vol = std(r) * sqrt(bars_per_year)
- Parkinson = sqrt( sum(ln(H/L)^2) / (4 n ln 2) ) * sqrt(bars_per_year)
- Z(x) clipped to [−4, 4], mapped with 50 + 12.5 z (0–100)
- Percentile rank mapped 0–100

## Scores

| Score | Intent |
| --- | --- |
| volatility | 24h range percentile + RV/Parkinson z + |r7|/|r30| magnitude |
| momentum | |ROC| 1h/4h/1d + acceleration (short ROC − longer ROC) |
| volume_anomaly | volume24 vs universe percentile + vs SMA(vol) when klines exist |
| liquidity | inverse spread bps + log depth within 50 bps of mid; ticker fallback uses 1-tick spread |
| trend | EMA alignment + sign persistence of Hour4 returns + ADX-like DI |
| order_flow | deal buy share + book imbalance; 50 if no micro data |
| funding | |rate| / cap + z vs history; sign kept as `funding_bias` |
| opportunity | weighted blend + **persistence bonus** when high vol lasts many Hour4/Day1 bars |

Default weights: vol 0.22, momentum 0.14, volume 0.12, trend 0.14, flow 0.10, liquidity 0.10, funding 0.08, persistence 0.10.

## Regime / direction

- Direction: `up` / `down` / `flat` from blended ROC + EMA slope
- Regime: `breakout` | `continuation` | `reversal` | `noise` | `high_vol_trend` | `high_vol_chop` | `low_vol_trend` | `low_vol_chop`

Heuristics (deterministic):

- High vol (vol score ≥ 80) + strong trend (≥ 65) + volume confirm → breakout if recent range expansion else continuation
- High vol + weak trend → high_vol_chop / noise
- Funding extreme opposite to price + flow flip → reversal candidate
- Else low/high vol + trend/chop from ADX-like and RV

## Alerts

- `vol_extreme`: range24 ≥ 99th pct or vol score ≥ 90
- `vol_persistent`: ≥ N Hour4 bars with range% ≥ 90th of that symbol's 14d Hour4 ranges (N default 6 ≈ 1 day)
- `momentum_spike`, `volume_spike`, `funding_extreme`, `liquidity_thin`

BTW_USDT-class names surface because 24h range and r7/r30 are huge versus BTC-like names, then persistence keeps them ranked while the move lasts.
