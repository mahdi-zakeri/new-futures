# Market activity (تحرک بازار)

**Status:** IMPLEMENTED (MVP). Backend names stay English. UI subtitle: تحرک بازار.

**Package:** `apps/api/app/trading/activity/`  
**UI:** `/activity`  
**API:** `/api/v1/trading/activity*`

## Definition

Unsigned intensity of the **current closed bar** on a given timeframe versus that symbol’s **own** recent baseline on the same TF. Direction is a separate field (`BULLISH` / `BEARISH` / `NEUTRAL` from signed bar return).

Opportunity scoring answers a different question (24h cross-section). Do not rename `unusualVol` to activity.

## Score

Weights (renormalized over AVAILABLE only; if available mass &lt; 0.50 → `coverage: PARTIAL`, no EXTREME):

| Component | Default weight | Typical status |
|-----------|----------------|----------------|
| price_movement | 0.20 | AVAILABLE |
| relative_volatility | 0.20 | AVAILABLE |
| relative_volume | 0.20 | AVAILABLE if `compute_features()`'s 20-bar USDT-notional SMA (`kl.amount`) &gt; 0 (shared with strategy gates/replay/funnel); UNAVAILABLE if amount is missing/zero — never falls back to contract count (`kl.vol`) |
| range_expansion | 0.10 | AVAILABLE |
| momentum | 0.10 | AVAILABLE if enough bars |
| trade_activity | 0.05 | UNAVAILABLE until deal EWMA |
| oi_activity | 0.05 | UNAVAILABLE until prior holdVol |
| liquidation_activity | 0.05 | **NOT_SUPPORTED** (weight redistributes) |
| session_activity | 0.05 | UNAVAILABLE until session RVOL cache ≥ 8 |

Headline `activityScore` = relative blend. Also: `absoluteActivityScore`, `priceActivityScore`, `futuresActivityScore`.

**Relative vs absolute:** relative uses own-history ratios / percentile of the composite (ring of last N scores). UI default sort = relative.

## Categories and states

- Categories: VERY_HIGH ≥90, HIGH ≥75, MEDIUM ≥50, LOW ≥25, VERY_LOW
- States: QUIET / NORMAL / ACTIVE / EXPANDING / EXTREME  
  EXPANDING = acceleration and score ≥ 50; EXTREME = VERY_HIGH and FULL coverage

## Events

`ACTIVITY_ABOVE_THRESHOLD`, `ACTIVITY_ACCELERATION` (Δ≥25 or ratio ≥1.5), `ACTIVITY_BREAKOUT` (own-history percentile ≥97), `VOLATILITY_EXPANSION`, `VOLUME_ANOMALY` (RVOL), `MULTI_TIMEFRAME_ACTIVITY_ALIGNMENT`. Distinct from price tag `BREAKOUT`.

## Boards (`board=`)

`activity`, `price_movement`, `volatility`, `volume_anomaly`, `momentum`, `oi_activity`, `liquidation_activity` (empty while NOT_SUPPORTED).

Liquidity: `ALL` / `LIQUID` / `HIGH_LIQUIDITY`. Illiquid + high relative → `HIGH_ACTIVITY_HIGH_RISK`.

## Timeframes

1m, 5m, 15m, 30m, 1h, 4h, 1d. Matrix: one row per symbol, null if UNAVAILABLE.

**1m ingest:** watchlist symbols only. **Patterns:** SHORT_EXPLOSION, SUSTAINED, HTF_EXPANSION, FULL_EXPANSION, EXHAUSTION (deterministic).

## Look-ahead

`refresh_activity` and snapshots score `slice_completed` series. Rankings at T use only scores already computed at T (relative-to-self is safe; peer rank is the snapshot at T).

## Storage

Hot: `STORE.activity` + Redis `intel:trading.activity`. History: in-memory ring (`activity_history_bars`, default 200). ClickHouse `activity_snapshots`: **MISSING** (planned).

## Strategy integration

Optional keys: `min_activity_score`, `require_activity_acceleration`, `require_activity_breakout`. Custom fields: `HIGH_ACTIVITY`, `ACTIVITY_ACCELERATING`. Absent keys → unchanged behavior.

## Out of MVP

Full-universe 1m, liquidation feed, AI commentary of activity, replacing opportunity, session EWMA until enough bars.

## Changelog

- **2026-09-03** — **Values breaking change** (API shape unchanged): `relativeVolume` / `volumeZscore` (and the shared `compute_features()` volume family: `relative_volume`, `volume_ratio`, `volume_zscore`, `volume_percentile`, `volume_class`, SMA/EMA/change) now measure **USDT notional** (`kl.amount`) instead of contract count (`kl.vol`). Self-inclusive 20-bar SMA and `<21`-bar vol-expansion fail-closed are unchanged; missing/zero `amount` is UNAVAILABLE (no silent `kl.vol` fallback). Threshold constants (1.5 / 2.0 / 3.0, funnel `min_relative_volume`) were **not** recalibrated in this change. No field renamed or removed.
- **2026-08-31** — **Values breaking change** (API shape unchanged): `relativeVolume`/`volumeZscore` now source from `app/trading/features.py::compute_features()` — the same `relative_volume`/`volume_zscore` fields strategy gates, replay/backtest, and the funnel already use — instead of a separate local `prior-20-bar` SMA/z computation. Numbers may shift slightly (self-inclusive 20-bar SMA baseline vs the old prior-20-excluding-current baseline); `activity_history`/`activity_session_rvol` rolling buffers self-refresh with the new values over their existing FIFO windows, no reset performed. No field renamed or removed.
