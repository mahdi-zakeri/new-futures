# Execution model

Fill = **next bar open** × (1 ± slippage), adverse direction. Stop/target checked against that bar’s high/low (conservative: stop can fill inside the bar). Take-profit modeled as maker; other exits taker.

No lookahead: features at index `i` use `klines[:i]` only (bars that had already closed). `mtf.slice_completed` applied to extra timeframes.

`assumptionsVersion` 1 used same-bar close for both decision and fill — do not mix those result rows with v2.
