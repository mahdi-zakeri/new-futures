# Signal analysis

**Status:** PARTIALLY_IMPLEMENTED.

- Per-signal: `/signals/{id}`, outcome, events, validation
- Per-strategy: `signal-performance`, `validation-performance`
- Replay report: trades, segments
- Backtest: win rate, PF, expectancy, by_session / by_regime / dow / hour
- Compare: `GET /api/v1/trading/compare` recent backtests vs paper

**MISSING:** Previous/Next trade jump as a first-class browser; MAE/MFE on backtest trades if not copied from lifecycle (replay/paper have excursion helpers). Activity-bucket performance table.
