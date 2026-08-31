# Market scanner

**Status:** IMPLEMENTED as 24h **opportunity** ranking. Do not confuse with [activity](market-activity.md).

## Backend

- `score_universe` → `STORE.intel` / `STORE.rankings`
- HTTP: `GET /api/v1/markets/rankings`, `GET /api/v1/trading/scanner?by=`
- UI: `/scanner`, `/markets`

## Sort keys (verified)

`overall` (opportunity), `volatility`, `momentum`, `volume`, `trend`, `liquidity`, `funding`, `anomaly`, `breakouts`, plus scanner `signal` (live UI signal confidence).

## Scores (0–100, cross-sectional)

Default weights (`app/analytics/engine.py`): volatility 0.20, volume 0.20, momentum 0.15, trend 0.15, orderflow 0.10, liquidity 0.10, funding 0.05, anomaly 0.05. User override: `STORE.scoring_weights` / `POST /api/v1/settings/scoring`.

Liquidity is a **positive weight**, not a hard gate on the opportunity board.

## Flags (examples)

`unusualVol`, `volumeIncreasing`, `priceAccelerating`, `liquidityOk`, `fundingExtreme`, `volIncreasing`, `trendPersistent`, …

## What the scanner is not

| Requested board | Scanner? | Where |
|-----------------|----------|--------|
| Volatility expansion / regime | no | [volatility-expansion](volatility-expansion.md) |
| Top gainers/losers as a named list | PARTIAL | 24h `change24h` is on the row; no dedicated gainers API |
| High activity / acceleration / activity breakout | no | Activity boards |
| OI spike | PARTIAL | OI level on ticker; no spike board until deltas |
| Liquidation spike | MISSING | — |
| Per-TF movers | no | Activity |

## Filters

Query/regime/tag/min_score on rankings. Liquidity presets **LIQUID / HIGH_LIQUIDITY** are activity-board filters, not scanner.

## Timeframe

Opportunity is **not** per TF. Range expansion / Parkinson in `score_universe` use **Hour4** when present. Volume SMA comparison in intel uses **Min60** when present.
