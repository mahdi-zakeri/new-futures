# Entity extraction

Dictionary + aliases: Bitcoin/BTC/$BTC → `BTC_USDT`. Exchanges, SEC, ETF products.

Short tokens (`IN`, `ONE`) are not matched. Known futures tickers from `STORE.tickers` only if length ≥ 3 and not USD/USDT.

Language tokenizer is pluggable (`set_language_detector`). Default: script heuristics (en/fa/ar/ru/zh).
