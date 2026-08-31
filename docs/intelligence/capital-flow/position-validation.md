# Position validation

Flow `decision` object (does not place orders):

- `action`: OPEN | WAIT | REJECT
- `direction`: LONG | SHORT | NONE
- `long` / `short`: PASS | WAIT | FAIL
- `required`: e.g. pullback, funding normalization

`EXTENDED_MOVE` / extreme leverage → WAIT (HIGH_CHASE_RISK). LOW data quality → REJECT.

Strategy gates (optional, same pattern as activity/news):

- `min_flow_score`, `min_flow_confidence`, `flow_state`, `flow_bias`
- `require_flow`, `block_extreme_leverage`, `block_chase_risk`

Risk geometry (`risk.validate`) is unchanged and still required before paper.
