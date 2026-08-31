# Trading sessions

**Status:** IMPLEMENTED.

**Code:** `app/trading/sessions.py`. UI clocks are UTC+3:30; **session math is UTC + IANA zones**.

| Name | Zone | Local window |
|------|------|----------------|
| ASIA | Asia/Tokyo | 09:00–18:00 |
| LONDON | Europe/London | 08:00–16:30 |
| NEW_YORK | America/New_York | 09:30–16:00 |
| ASIA_LONDON | overlap | derived |
| LONDON_NEW_YORK | overlap | derived |

DST handled by `zoneinfo`.

## Product behavior

- `active_sessions(now)` on each snapshot
- Strategies: `allowed_sessions` / `preferred_sessions` / `use_session_filter`
- Activity: session_activity vs per-session RVOL cache (UNAVAILABLE until ≥8 samples)
- Analytics: `/sessions`, heatmap from backtest `by_session`
- Backtest segments `by_session`

**Not a hard gate by default (since v1.3/v1.2/continuation:v1.1).** The three cash-session
windows union to 00:00–20:00 UTC, leaving a 20:00–24:00 UTC gap with no active session on a
market that trades 24/7 — every strategy that named a non-empty `allowed_sessions` was
silently blocked in that window daily, regardless of setup quality, with no documented
liquidity/spread rationale (each strategy already gates liquidity/spread/volatility directly).
All four strategies now default to no session gate (`allowed_sessions: []` /
`use_session_filter: False`); `session` is still computed and still tagged on every signal/trade
for analytics (`by_session` segments, `/sessions`) and remains available as an opt-in filter via
a replay's `config` override — see `LEGACY_V1_2_ALLOWED_SESSIONS` in
`app/trading/strategies.py` for the exact prior values.

## Baselines

Volume/volatility **session baselines as first-class published series:** PARTIAL (activity cache only). No stored “London median ATR” table.

## Missing

User-defined custom sessions. Crypto 24h “weekend session” productization.
