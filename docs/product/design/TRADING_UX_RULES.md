# Trading UX rules

This is an **intelligence** product. The UI must not impersonate an execution terminal.

## Hard product rules (also AGENTS.md)

- No order entry, cancel, or leverage change in the UI.
- Activity (تحرک) is a **market metric**, not a signal.
- Volatility expansion is **not** BUY/SELL.
- Paper vs live performance must be labeled. Live PnL is closed history (read-only), not “the exchange UI.”
- AI copy is commentary. Never a fill.

## Copy

Use domain words: LONG/SHORT, R, drawdown, session names. No emoji. No “guaranteed,” “smart money,” or fabricated liquidity.

## Navigation

Positions/orders/account = **read-only** Ourbit. Paper = `/portfolio`. Analytics = `/performance`. Do not merge live and paper numbers in one unlabeled KPI.
