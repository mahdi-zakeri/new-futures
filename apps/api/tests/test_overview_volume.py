"""Dashboard overview exchange-wide 24h USDT notional is a sum of ticker amount24."""

from __future__ import annotations

from app.storage.memory import STORE
from app.trading.pipeline import overview


def test_overview_sums_ticker_amount24():
    prev_tickers = dict(STORE.tickers)
    prev_intel = list(STORE.intel)
    try:
        STORE.tickers.clear()
        STORE.intel = []
        STORE.put_tickers(
            [
                {"symbol": "A_USDT", "amount24": 100.0},
                {"symbol": "B_USDT", "amount24": 250.5},
                {"symbol": "C_USDT"},
            ]
        )
        ov = overview(STORE)
        assert ov["totalVolume24hUsdt"] == 350.5
        assert ov["tickerCount"] == 3
    finally:
        STORE.tickers.clear()
        STORE.tickers.update(prev_tickers)
        STORE.intel = prev_intel


def test_overview_uses_intel_amount24h_when_ticker_stubs_lack_amount24():
    """Compose API hydrates intel, not full tickers — stubs have no amount24."""
    prev_tickers = dict(STORE.tickers)
    prev_intel = list(STORE.intel)
    try:
        STORE.tickers.clear()
        STORE.put_tickers(
            [
                {"symbol": "A_USDT"},
                {"symbol": "B_USDT"},
            ]
        )
        STORE.intel = [
            {"symbol": "A_USDT", "amount24h": 10.0},
            {"symbol": "B_USDT", "amount24h": 15.5},
        ]
        ov = overview(STORE)
        assert ov["totalVolume24hUsdt"] == 25.5
        assert ov["tickerCount"] == 2
    finally:
        STORE.tickers.clear()
        STORE.tickers.update(prev_tickers)
        STORE.intel = prev_intel
