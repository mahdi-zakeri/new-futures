# Backtest engine

See [overview](overview.md) and [architecture](architecture.md).

Purpose: fast historical PnL of `evaluate_all` + `geometry` on a prefix of klines.

Failure modes: insufficient bars; strategy always fail; look-ahead avoided via `head(i)`.

Performance: in-process Python; not distributed.

Testing: `apps/api/tests/test_trading.py` backtest/walk-forward cases.
