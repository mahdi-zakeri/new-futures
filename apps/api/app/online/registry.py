"""Registered features. New fetchers must add a row here; unlisted ids are denied in production."""

from __future__ import annotations

from typing import Any

# online_required: feature is unusable without a live fetch (API on-demand).
# Calculation-only features (activity, flow) use cache and are not fetchers.
FEATURES: dict[str, dict[str, Any]] = {
    "ingest_tickers": {
        "name": "Ticker ingest",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["ticker"],
        "refresh": "interval",
        "default_online": True,
    },
    "ingest_klines": {
        "name": "Candle ingest",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["candles"],
        "refresh": "interval",
        "default_online": True,
    },
    "ingest_orderbook": {
        "name": "Order book ingest",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["orderbook"],
        "refresh": "interval",
        "default_online": True,
    },
    "ingest_trades": {
        "name": "Tape ingest",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["trades"],
        "refresh": "interval",
        "default_online": True,
    },
    "ingest_news": {
        "name": "RSS news ingest",
        "online_required": False,
        "sources": ["rss"],
        "data_types": ["news"],
        "refresh": "interval",
        "default_online": True,
    },
    "api_candles": {
        "name": "Chart candles",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["candles"],
        "refresh": "on_demand",
        "default_online": True,
    },
    "api_orderbook": {
        "name": "Chart order book",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["orderbook"],
        "refresh": "on_demand",
        "default_online": True,
    },
    "api_funding": {
        "name": "Funding REST",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["funding"],
        "refresh": "on_demand",
        "default_online": True,
    },
    "ingest_contracts": {
        "name": "Contract leverage ingest",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["contracts"],
        "refresh": "interval",
        "default_online": True,
        "note": "Background refresh of minLeverage/maxLeverage into STORE.contracts; not admission.",
    },
    "ingest_funding": {
        "name": "Funding history ingest",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["funding"],
        "refresh": "interval",
        "default_online": True,
        "note": "Caches Ourbit funding_rate/history into STORE.funding_history for backtests.",
    },
    "api_contracts": {
        "name": "Contract metadata",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["contracts"],
        "refresh": "on_demand",
        "default_online": True,
    },
    "api_account": {
        "name": "Account REST",
        "online_required": True,
        "sources": ["ourbit"],
        "data_types": ["account"],
        "refresh": "on_demand",
        "default_online": True,
    },
    "market_ws": {
        "name": "Ourbit contract WebSocket",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["ticker"],
        "refresh": "websocket",
        "default_online": False,
    },
    "ai_openrouter": {
        "name": "OpenRouter AI",
        "online_required": True,
        "sources": ["openrouter"],
        "data_types": ["ai"],
        "refresh": "on_demand",
        "default_online": True,
    },
    "activity": {
        "name": "Market activity (تحرک)",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["candles"],
        "refresh": "interval",
        "default_online": False,
        "note": "Computes from cached klines; does not fetch.",
    },
    "capital_flow": {
        "name": "Capital flow",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["candles"],
        "refresh": "interval",
        "default_online": False,
        "note": "Computes from cached klines/OI; does not fetch.",
    },
    "vol_expansion": {
        "name": "Volatility Expansion monitoring",
        "online_required": False,
        "sources": ["ourbit"],
        "data_types": ["candles"],
        "refresh": "interval",
        "default_online": False,
        "note": "Computes from cached klines; does not fetch.",
    },
    "research_klines": {
        "name": "Offline research kline pull",
        "online_required": True,
        "sources": ["ourbit"],
        "data_types": ["candles"],
        "refresh": "on_demand",
        "default_online": True,
        "note": "scripts/continuation_research.py",
    },
}


def known_feature(feature_id: str) -> bool:
    return feature_id in FEATURES
