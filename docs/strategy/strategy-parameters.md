# Strategy parameters

**Status:** IMPLEMENTED as Python dict defaults. No uniform `{min,max,step}` schema in API.

## Momentum (defaults, long)

| Key | Default | Type | Role |
|-----|---------|------|------|
| timeframe | 15m | enum TF | entry |
| confirmation_timeframe | 1h | enum TF | MTF |
| min_relative_volume | 1.5 | float | volume gate |
| rsi_min / rsi_max | 50 / 80 (long) | float | oscillator |
| min_liquidity_score | 40 | float | 0–100 intel |
| max_spread_percentage | 0.15 | float | book |
| allowed_sessions | list | strings | session |
| block_funding_against | true | bool | warning |

Short: RSI 25–45. Exact dict: `DEFAULT_MOMENTUM_LONG` in `strategies.py`.

## Continuation extras

`tp1_r`, `tp2_r`, `tp_final_r`, `be_at_r`, `trail_*`, `valid_score`, `max_extension_atr`, `use_volume` / `use_momentum` / `use_microstructure` / `use_btc_context` / `use_session_filter` / `use_extension_filter`, group_caps.

## Optional activity (all strategies via evaluate_all)

| Key | Default | Effect if absent |
|-----|---------|------------------|
| min_activity_score | unset | no-op |
| require_activity_acceleration | unset | no-op |
| require_activity_breakout | unset | no-op |

## Risk (global, not per-row in custom UI)

See [risk-management](../trading/risk-management.md). Sweep/sensitivity APIs vary `atr_stop_mult` and `min_relative_volume`.

**MISSING:** published min/max/step metadata for a visual optimizer.
