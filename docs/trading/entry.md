# Entry logic

**Status:** IMPLEMENTED (simulated).

| Mode | Code |
|------|------|
| Stop / breakout | continuation `entry_mode` stop vs limit pullback |
| Limit | pullback setup |
| Market | paper fill at signal price ± slip when TRIGGERED |
| Retest | PARTIAL (pullback setup, not a dedicated retest engine) |
| Confirmation | MTF + breakout_up before CREATED |

Gates: spread, liquidity, stale data, chase ATR (`entry_chase_atr`), session.

`hit_mode`: `CANDLE_MODE` (high/low of bar) vs `TICK_MODE` (last only). Replay/live overlay use candle OHLC from the event.
