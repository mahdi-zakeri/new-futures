# Risk engine

Version `risk:v1.0`.

- ATR stop / target multipliers
- min R:R
- position size = (capital × risk_per_trade) / stop_distance
- caps: open positions, symbol exposure, total exposure, daily loss, drawdown
- liquidity + spread gates
- duplicate + cooldown

No leverage is sent to the exchange in this phase.
