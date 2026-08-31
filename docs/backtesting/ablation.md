# Ablation

**Status:** IMPLEMENTED `POST /api/v1/trading/backtests/ablation`.

Switches (continuation): `use_volume`, `use_momentum`, `use_microstructure`, `use_btc_context`, `use_session_filter`, `use_extension_filter`. Unknown keys skipped.

`use_session_filter` defaults to `False` (continuation:v1.1+, see `docs/market/sessions.md`) — pass `true` to opt back into the FX-cash-session hard gate.

**MISSING:** first-class ablation of Activity / News / AI (those are not `evaluate_all` switches). Activity can be ablated only by omitting `min_activity_score`.
