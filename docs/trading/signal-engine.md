# Signal engine

Generator statuses: `CANDIDATE` (rules not fully passed), `CREATED` (pass + risk ok), `INVALIDATED` (risk/hard fail at creation).

`CREATED` is handed to the **Signal Validation & Lifecycle Engine** (`lifecycle:v1.0`). That engine — not the generator — decides VALID / WAITING_ENTRY / TRIGGERED / ACTIVE / TP / SL / EXPIRED.

See `docs/signals-lifecycle/`.

Stale data (`market_data_age > threshold`) → generator `NO_SIGNAL_DATA_STALE`, or lifecycle `DATA_STALE` (skip new validation; do not invent a verdict).

Signals record `strategyVersion`, `featureVersion`, `riskVersion`, `lifecycleVersion`.

`confidenceScore` / `currentRuleScore` are **RULE_*_SCORE** (satisfied-rule strength), never P(profit).

Paper fills on `TRIGGERED` and moves the signal to `ACTIVE`. Real Ourbit order routes remain denied.
