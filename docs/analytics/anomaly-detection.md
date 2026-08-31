# Anomaly detection

Rules in `emit_alerts`:

- VOLATILITY_SPIKE: unusualVol or vol score ≥ 90
- VOLUME_ANOMALY: volume score ≥ 80 or volumeIncreasing
- BREAKOUT / BREAKDOWN tags
- MOMENTUM_ACCELERATION
- FUNDING_EXTREME
- TREND_START

Each alert: id, severity, rule, score, explanation, metadata, status, ack flag.
