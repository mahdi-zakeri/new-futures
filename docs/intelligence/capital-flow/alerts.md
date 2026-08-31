# Alerts

Kinds (see `flow/events.py`): CAPITAL_INFLOW, CAPITAL_OUTFLOW, SHORT_COVERING_HYPOTHESIS, LONG_CLOSING_HYPOTHESIS, FLOW_DIVERGENCE, LEVERAGE_BUILDUP, LEVERAGE_RESET, VOLUME_EXPANSION, OI_EXPANSION, OI_COLLAPSE, EXTREME_FUNDING, CAPITAL_FLOW_REVERSAL, HIGH_CHASE_RISK.

Deduped per symbol+kind+timeframe. Prefixed onto `STORE.alerts` like activity. Configurable later via alert prefs; today they share the intel alert stream.
