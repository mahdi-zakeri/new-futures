# Volatility Expansion monitoring

**Status:** IMPLEMENTED. Package `app/trading/vol_expansion/`. UI `/vol-expansion`.

Analytical monitoring for **regime change** on Ourbit futures — not the 24h opportunity scanner, not activity (تحرک).

## Distinctions

| Concept | Meaning |
|---------|---------|
| High volatility | Large abs moves |
| Volatility expansion | Current abs-vol ≫ 7D baseline (`volatilityRatio`) |
| Directional volatility | High `directionalEfficiency` |
| Confirmed expansion | Expansion + volume/efficiency |
| Exhaustion / normalization | Ratio falling after extreme |

High vol alone does **not** produce a BUY/SELL.

## Data

Compute-only on cached klines (`ingest_klines`). No dedicated online fetch.

| TF | Source |
|----|--------|
| 5m / 15m / 1h / 4h / 24h | Native Ourbit intervals |
| 12h | Derived from Min60 (12 bars); marked `derived_min60` |

Baselines: 1h / 6h / 12h / 24h / 3D / 7D / 30D average absolute bar change (Min15 preferred, Min60 fallback). Insufficient history → `UNAVAILABLE` / `SPARSE` coverage — never invented.

## Score (100)

| Component | Max |
|-----------|-----|
| Volatility expansion | 25 |
| Volatility acceleration | 15 |
| MTF direction | 20 |
| Directional efficiency | 15 |
| Volume expansion | 10 |
| OI confirmation | 10 |
| Liquidity / squeeze | 5 |

Unavailable components rescale remaining mass. OI uses ticker `holdVol` deltas in-process.

## States

`NORMAL` → `EARLY_EXPANSION` → `CONFIRMED_EXPANSION` → `EXTREME` → `EXHAUSTION` → `NORMALIZATION`

## API

Prefix: `/api/v1/trading/vol-expansion`

- `GET /` scanner (filters + sort)
- `GET /rankings`, `/heatmap`, `/signals`, `/signals/history`, `/performance`
- `GET /{symbol}` full analysis
- `GET /{symbol}/volatility|volume|open-interest|signals|momentum-flow`

Freshness: `LIVE` / `DELAYED` / `STALE` / `NO_DATA` from STORE age.

Performance / MFE-MAE: `UNAVAILABLE` until a vol-expansion strategy persists outcomes.

## UI

- `/vol-expansion` — scanner, heatmap, alerts, top ranks
- `/vol-expansion/[symbol]` — MTF, regime, expansion, acceleration, momentum-flow chart, efficiency, volume, OI, score breakdown, entry overlay
- `/chart?symbol=…` — price chart merged with vol expansion: **Range** drag measures quiet windows; auto markers for compression→jump (e.g. avg |Δ| &lt; 0.2% then expand); live board score from `/vol-expansion/{symbol}`. Predictive WATCH only — not BUY/SELL.

Charts: CSS bars via theme tokens (`AnalyticBars`). Momentum flow: signed SVG area (`MomentumFlowChart`, teal/amber via `--color-chart-up`/`--color-chart-down`). Price canvas: zoom / pan / range select.

## Changelog

- **2026-09-03** — **Values breaking change** (API shape unchanged): `volumeRatio` / `volumeZscore` / `volume` / `avgVolume` now use **USDT notional** (`kl.amount`) via `compute_features()`, not contract count (`kl.vol`). The 21-bar availability gate now counts `amount` bars (still UNAVAILABLE/`None` below 21). Thresholds on the ratio (1.5 / 2.0 / 3.0) were not recalibrated. No field renamed or removed.
- **2026-08-30** — **Values breaking change** (API shape additive): `volatility_acceleration` now uses a full-ladder weighted composite vs the symbol’s own longest baseline, times a soft leverage-tier relevance gate (`0.2 + 0.8 × clip(currentRangePct / minRelevantRangePct, 0, 1)`). Cap remains 15/100. Missing leverage → `UNKNOWN`, legacy accel formula, never hidden. New fields: `maxLeverage`, `leverageTier`, `minRelevantRangePct`, `accelerationComposite`. New route: `GET /{symbol}/momentum-flow`.
- **2026-08-31** — **Values breaking change** (API shape unchanged): `volumeRatio`/`volumeZscore` now source from `app/trading/features.py::compute_features()` — the same `relative_volume`/`volume_zscore` fields strategy gates, replay/backtest, and the funnel already use — instead of a separate local `prior-20-bar` SMA/z computation. Numbers may shift slightly (self-inclusive 20-bar SMA baseline vs the old prior-20-excluding-current baseline). Insufficient-history threshold unchanged (`UNAVAILABLE`/`None` below 21 bars). No field renamed or removed.
