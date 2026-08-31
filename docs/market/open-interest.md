# Open interest

**Status:** PARTIALLY_IMPLEMENTED.

- Ticker field `holdVol` mapped to `openInterest` on intel rows.
- Activity `oi_activity`: percent change vs `STORE.activity_oi_prev` when both exist; else UNAVAILABLE.
- No OI candles, no exchange OI histogram.

**Boards:** `oi_activity` ranks AVAILABLE scores only.

**Alerts:** OI spike **MISSING** until velocity is stable.

**Futures split:** `futuresActivityScore` blends OI + trade/tape when AVAILABLE; headline activity ignores futures weight if all futures components UNAVAILABLE/NOT_SUPPORTED.
