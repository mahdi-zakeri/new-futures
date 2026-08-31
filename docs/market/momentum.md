# Momentum

**Status:** IMPLEMENTED.

## Features

RSI, RSI_slope, ROC, momentum, EMA9/21/50/200, EMA_slope, price_acceleration, MACD histogram (analytics engine), `adx_like`.

## Universe

Momentum score (weight 0.15), flags `priceAccelerating` / `momentumIncreasing`, alert `MOMENTUM_ACCELERATION`.

## Activity

Unsigned `|ROC| + |EMA_slope| + |price_acceleration|`. Direction is not taken from this score.

## Missing

Stochastic as a named feature (not in `compute_features` add list). VWAP **MISSING**.
