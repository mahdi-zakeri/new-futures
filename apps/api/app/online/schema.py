"""Online data consumption contracts. Feature enabled ≠ online allowed."""

from __future__ import annotations

from typing import Any, Literal

Mode = Literal["offline", "cached", "selective", "full"]
SymbolMode = Literal["all", "whitelist", "blacklist"]
RefreshMode = Literal["on_demand", "interval", "websocket", "scheduled", "manual"]
Source = Literal["ourbit", "rss", "openrouter", "unknown"]
DataType = Literal[
    "ticker",
    "trades",
    "candles",
    "orderbook",
    "funding",
    "open_interest",
    "liquidations",
    "account",
    "news",
    "ai",
    "meta",
    "contracts",
]

MODES: tuple[str, ...] = ("offline", "cached", "selective", "full")
DATA_TYPES: tuple[str, ...] = (
    "ticker",
    "trades",
    "candles",
    "orderbook",
    "funding",
    "open_interest",
    "liquidations",
    "account",
    "news",
    "ai",
    "meta",
    "contracts",
)
SOURCES: tuple[str, ...] = ("ourbit", "rss", "openrouter")

# Ourbit REST path fragments → data type
PATH_TYPES: tuple[tuple[str, str], ...] = (
    ("/contract/ticker", "ticker"),
    ("/contract/kline/", "candles"),
    ("/contract/depth/", "orderbook"),
    ("/contract/deals/", "trades"),
    ("/contract/funding_rate", "funding"),
    ("/contract/index_price", "ticker"),
    ("/contract/fair_price", "ticker"),
    ("/contract/detail", "contracts"),
    ("/contract/support_currencies", "contracts"),
    ("/contract/ping", "meta"),
    ("/private/account", "account"),
    ("/private/position", "account"),
    ("/private/order", "account"),
)


def data_type_for_path(path: str) -> str:
    p = path.split("?")[0]
    for frag, kind in PATH_TYPES:
        if frag in p:
            return kind
    return "meta"
