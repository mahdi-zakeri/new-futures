# Paper trading

**Status:** IMPLEMENTED `app/trading/paper.py`, UI `/portfolio`.

`STORE.paper` is the **standing paper-trading simulation** driven by ingest ticks and paper fills. It is not live Ourbit PnL and it is not a historical backtest (`STORE.backtests` / `/backtests`) or a replay session.

Same strategy and risk engines as live overlay. Simulated fills only. Fee + slippage. Optional AI conflict block.

Not live trading. Exchange positions page (`/positions`) is a different read-only product surface (real account only).
