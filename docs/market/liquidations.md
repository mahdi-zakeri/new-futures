# Liquidations

**Status:** MISSING as a data feed. Strategy docs and activity schema already treat this as unavailable.

- Activity component `liquidation_activity`: always `NOT_SUPPORTED`. Weight redistributes. Board is empty.
- No Ourbit liquidation ingest in `workers/ingest.py`.
- No liquidation spike alert.

**Do not** simulate liquidations from price and leverage as if they were exchange prints.

**Future:** only if a documented Ourbit endpoint is confirmed; then flip status from NOT_SUPPORTED to AVAILABLE with quality flags.
