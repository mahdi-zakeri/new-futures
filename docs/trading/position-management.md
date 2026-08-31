# Position management

**Status:** IMPLEMENTED for **paper** (`paper.py`, `apply_position`).

- Open/close, mark-to-market, leverage as margin only
- Partial TP fractions (tp1/tp2/final)
- Break-even after R
- ATR trail
- Linked lifecycle events on `/api/v1/trading/positions/{pid}`

Exchange positions `/api/v1/positions` are **read-only Ourbit account** views, not this engine.

No hedging/netting model beyond one paper book.
