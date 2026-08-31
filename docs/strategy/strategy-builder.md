# Strategy builder

**Status:** PARTIALLY_IMPLEMENTED. Editing catalog JSON-ish config in UI + custom AND rules. Not a full graph of entry/exit/risk blocks.

A complete strategy **object** in code is `{id, name, version, kind, config, evaluate}`.

## Config pockets (continuation is the richest)

Entry filters, MTF TFs, volume/momentum/micro switches (`use_volume`, …), session lists, TP fractions, trail, `signal_max_age_s`, `invalidation_threshold`, `minimum_rule_score`, `entry_chase_atr`, optional `min_activity_score`.

Exit geometry comes from `risk.geometry` + lifecycle policy (TP1/TP2/final, BE, trail), not from a separate builder canvas.

News rules / AI rules as strategy keys: **MISSING** (AI is sidecar policy after the signal exists).

Cooldown: `RiskConfig.cooldown_seconds` + duplicate checks — not a per-strategy builder field in the custom UI.
