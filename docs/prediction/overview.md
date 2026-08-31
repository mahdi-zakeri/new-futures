# Prediction / forecasting

**Status:** MISSING as a product. Explicitly unused.

- `IntelligenceProvider.predict()` returns `None`.
- Event studies compute **historical forward returns after a predicate** (`research.event_study`). That is not a forecast and must not be labeled prediction.
- No trend-continuation probability model, no breakout probability, no horizon + calibration report.

If added later: must be a separate object from Signal, with horizon, inputs, and OOS accuracy — never a substitute for `risk.validate`.
