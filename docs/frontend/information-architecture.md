# Frontend information architecture

**Status:** IMPLEMENTED (grouped nav: Markets / Trader / Signals / Tape / Ops). Mobile: Menu toggle.

Current nav (`lib/ui/AppHeader.tsx`): grouped links; below 900px a Menu button reveals groups. Light/Dark via `data-theme`.

Extra routes: `/`, `/account`, `/symbol/[symbol]`, `/signals/[id]`, `/strategies/[id]`, `/backtests/[id]`, `/discovery`, `/research/events`, `/research/analogues`, `/vol-expansion/[symbol]`, `/leverage`.

Trader decision cockpit is `/performance` (not `/dashboard`). `/dashboard` remains market universe overview.

Activity and Vol expansion stay first-class under Tape.

## Pages vs engines

| Page | Backend |
|------|---------|
| /activity | trading/activity |
| /vol-expansion | trading/vol_expansion |
| /leverage | STORE.contracts (max-leverage category directory) |
| /scanner | opportunity rankings + signals |
| /replay | replay sessions |
| /backtests | run_backtest + extras |
| /discovery | pattern_discovery.py subprocess jobs |
| /discovery | pattern_discovery_jobs → scripts/pattern_discovery.py subprocess |
| /ai | app/ai |
| /chart | candles + signal/AI/activity markers |
| /portfolio | paper book |
| /positions /orders | **exchange** read-only |

Web Docker image does not bind-mount source; **rebuild** after UI changes.
