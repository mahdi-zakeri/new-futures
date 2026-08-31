# Risk management

**Status:** IMPLEMENTED, deterministic. **Code:** `app/trading/risk.py`. Version `risk:v1.0`.

Never skipped by AI. Never sends orders.

## RiskConfig

max_risk_per_trade, max_open_positions, max_symbol_exposure, max_total_exposure, max_daily_loss, max_drawdown, atr_stop_mult, atr_target_mult, min_risk_reward, min_liquidity_score, max_spread_percentage, stale_seconds, cooldown_seconds, initial_capital.

## Size

`geometry` + notional from risk fraction and stop distance. `invalid size` fails validate.

## Missing

Correlation risk, liquidation-distance check, portfolio optimizer, per-strategy risk overlay UI.

See also [trading/risk-engine.md](risk-engine.md) for narrative detail.
