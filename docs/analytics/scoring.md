# Scoring

Weights default (renormalized if user edits):

volatility 0.20, volume 0.20, momentum 0.15, trend 0.15, orderflow 0.10, liquidity 0.10, funding 0.05, anomaly 0.05.

`overall_score` == `opportunity_score`. Stored in `STORE.scoring_weights` and `/api/v1/settings/scoring`.

Every row includes `reasons.positive` / `reasons.negative`. Never return a score object without them on `/scores`.
