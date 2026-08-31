"""Coin/entity extraction from a known dictionary. No blind ticker matching."""

from __future__ import annotations

import re
from typing import Any

# Longest aliases first. Short ambiguous tickers (IN, ONE, NEAR as a word) are omitted.
_ALIASES: list[tuple[str, str, str]] = [
    ("bitcoin", "BTC_USDT", "COIN"),
    ("btc", "BTC_USDT", "COIN"),
    ("$btc", "BTC_USDT", "COIN"),
    ("ethereum", "ETH_USDT", "COIN"),
    ("ether", "ETH_USDT", "COIN"),
    ("eth", "ETH_USDT", "COIN"),
    ("$eth", "ETH_USDT", "COIN"),
    ("solana", "SOL_USDT", "COIN"),
    ("sol", "SOL_USDT", "COIN"),
    ("$sol", "SOL_USDT", "COIN"),
    ("ripple", "XRP_USDT", "COIN"),
    ("xrp", "XRP_USDT", "COIN"),
    ("dogecoin", "DOGE_USDT", "COIN"),
    ("doge", "DOGE_USDT", "COIN"),
    ("cardano", "ADA_USDT", "COIN"),
    ("ada", "ADA_USDT", "COIN"),
    ("avalanche", "AVAX_USDT", "COIN"),
    ("avax", "AVAX_USDT", "COIN"),
    ("chainlink", "LINK_USDT", "COIN"),
    ("link", "LINK_USDT", "COIN"),
    ("polkadot", "DOT_USDT", "COIN"),
    ("binance coin", "BNB_USDT", "COIN"),
    ("bnb", "BNB_USDT", "COIN"),
    ("ourbit", "OURBIT", "EXCHANGE"),
    ("binance", "BINANCE", "EXCHANGE"),
    ("coinbase", "COINBASE", "EXCHANGE"),
    ("okx", "OKX", "EXCHANGE"),
    ("bybit", "BYBIT", "EXCHANGE"),
    ("securities and exchange commission", "SEC", "REGULATOR"),
    ("sec", "SEC", "REGULATOR"),
    ("cftc", "CFTC", "REGULATOR"),
    ("spot bitcoin etf", "BTC_ETF", "ETF"),
    ("bitcoin etf", "BTC_ETF", "ETF"),
    ("ether etf", "ETH_ETF", "ETF"),
    ("ethereum etf", "ETH_ETF", "ETF"),
    ("etf", "ETF", "ETF"),
    ("federal reserve", "FED", "REGULATOR"),
    ("united states", "US", "COUNTRY"),
    ("tether", "USDT", "TOKEN"),
    ("usdt", "USDT", "TOKEN"),
]

# Word-boundary aliases that are too short without $ or all-caps context.
_SHORT_OK = frozenset({"btc", "eth", "sol", "xrp", "bnb", "ada", "sec", "etf", "fed", "doge", "link", "avax"})


def extract_entities(text: str, known_symbols: list[str] | None = None) -> list[dict[str, Any]]:
    blob = f" {text or ''} "
    low = blob.lower()
    found: dict[str, dict[str, Any]] = {}
    for alias, canonical, kind in _ALIASES:
        if alias.startswith("$"):
            if alias not in low:
                continue
        elif len(alias) <= 4 and alias in _SHORT_OK:
            if not re.search(rf"(?<![A-Za-z]){re.escape(alias)}(?![A-Za-z])", low):
                continue
        else:
            if alias not in low:
                continue
        found[canonical] = {"id": canonical, "type": kind, "alias": alias, "symbol": canonical if kind == "COIN" else None}
    for sym in known_symbols or []:
        base = str(sym).upper()
        ticker = base.split("_")[0]
        if len(ticker) < 3 or ticker in ("THE", "AND", "FOR", "USD", "USDT"):
            continue
        if re.search(rf"(?<![A-Za-z]){re.escape(ticker.lower())}(?![A-Za-z])", low):
            found.setdefault(base, {"id": base, "type": "COIN", "alias": ticker, "symbol": base})
    return list(found.values())


def coin_assets(entities: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for e in entities:
        if e.get("type") == "COIN" and e.get("symbol"):
            s = str(e["symbol"]).upper()
            if s not in out:
                out.append(s)
    return out


def market_wide(entities: list[dict[str, Any]]) -> bool:
    kinds = {e.get("type") for e in entities}
    coins = coin_assets(entities)
    if "ETF" in kinds or "REGULATOR" in kinds:
        return len(coins) != 1
    return not coins
