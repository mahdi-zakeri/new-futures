"""News intelligence types. Rule-based MVP; LLM analyzer is a later implementation of NewsAnalyzer."""

from __future__ import annotations

from typing import Literal

SOURCE_CATEGORIES = (
    "CRYPTO_NEWS",
    "EXCHANGE",
    "REGULATION",
    "MACRO",
    "MARKET",
    "TECHNOLOGY",
    "BLOCKCHAIN",
    "PROJECT",
    "SECURITY",
    "DEFI",
    "NFT",
    "ETF",
    "GENERAL_FINANCE",
)

EVENT_TYPES = (
    "LISTING",
    "DELISTING",
    "PARTNERSHIP",
    "PRODUCT_LAUNCH",
    "UPGRADE",
    "NETWORK_UPGRADE",
    "MAINNET",
    "TESTNET",
    "TOKEN_UNLOCK",
    "TOKEN_BURN",
    "TOKEN_MINT",
    "AIRDROP",
    "HACK",
    "EXPLOIT",
    "SECURITY_INCIDENT",
    "REGULATION",
    "LEGAL",
    "LAWSUIT",
    "ETF",
    "ETF_FLOW",
    "FUNDING",
    "INVESTMENT",
    "ACQUISITION",
    "MERGER",
    "EXCHANGE_INCIDENT",
    "EXCHANGE_OUTAGE",
    "WHALE_ACTIVITY",
    "LIQUIDATION",
    "PRICE_MOVE",
    "VOLUME_SPIKE",
    "MARKET_EVENT",
    "MACRO_EVENT",
    "SECURITY_BREACH",
    "PROTOCOL_EVENT",
    "EXCHANGE_EVENT",
    "OTHER",
)

ENTITY_TYPES = (
    "COIN",
    "TOKEN",
    "CHAIN",
    "EXCHANGE",
    "PROTOCOL",
    "COMPANY",
    "PERSON",
    "REGULATOR",
    "COUNTRY",
    "ETF",
    "PRODUCT",
)

SENTIMENTS = ("BULLISH", "BEARISH", "NEUTRAL", "MIXED", "UNKNOWN")
NEWS_SIGNAL_STATES = (
    "NO_SIGNAL",
    "WATCH",
    "BULLISH",
    "BEARISH",
    "HIGH_IMPACT",
    "RISK_WARNING",
    "MARKET_WIDE",
)
TRUST_TIERS = (
    "official_project",
    "official_exchange",
    "major_news",
    "specialized_crypto_media",
    "unknown_source",
)

SourceCategory = str
EventType = str
NewsDirection = Literal["BULLISH", "BEARISH", "NEUTRAL", "MIXED", "UNKNOWN"]
NewsSignalState = str

# 0-1 event severity used by the impact engine. Unknown types fall back to OTHER.
EVENT_WEIGHT: dict[str, float] = {
    "HACK": 0.95,
    "EXPLOIT": 0.95,
    "SECURITY_INCIDENT": 0.92,
    "SECURITY_BREACH": 0.92,
    "EXCHANGE_INCIDENT": 0.88,
    "EXCHANGE_OUTAGE": 0.70,
    "DELISTING": 0.85,
    "LAWSUIT": 0.78,
    "LEGAL": 0.72,
    "REGULATION": 0.80,
    "ETF": 0.90,
    "ETF_FLOW": 0.75,
    "LISTING": 0.72,
    "TOKEN_UNLOCK": 0.70,
    "TOKEN_BURN": 0.45,
    "TOKEN_MINT": 0.50,
    "AIRDROP": 0.40,
    "FUNDING": 0.55,
    "INVESTMENT": 0.55,
    "ACQUISITION": 0.65,
    "MERGER": 0.65,
    "PARTNERSHIP": 0.40,
    "PRODUCT_LAUNCH": 0.45,
    "UPGRADE": 0.50,
    "NETWORK_UPGRADE": 0.55,
    "MAINNET": 0.60,
    "TESTNET": 0.25,
    "WHALE_ACTIVITY": 0.45,
    "LIQUIDATION": 0.55,
    "PRICE_MOVE": 0.30,
    "VOLUME_SPIKE": 0.35,
    "MARKET_EVENT": 0.40,
    "MACRO_EVENT": 0.70,
    "EXCHANGE_EVENT": 0.50,
    "PROTOCOL_EVENT": 0.45,
    "OTHER": 0.20,
}

HALF_LIFE_S: dict[str, float] = {
    "HACK": 6 * 3600,
    "EXPLOIT": 6 * 3600,
    "SECURITY_INCIDENT": 6 * 3600,
    "SECURITY_BREACH": 6 * 3600,
    "EXCHANGE_INCIDENT": 8 * 3600,
    "EXCHANGE_OUTAGE": 4 * 3600,
    "LISTING": 12 * 3600,
    "DELISTING": 12 * 3600,
    "REGULATION": 24 * 3600,
    "ETF": 24 * 3600,
    "ETF_FLOW": 12 * 3600,
    "LEGAL": 24 * 3600,
    "LAWSUIT": 24 * 3600,
    "TOKEN_UNLOCK": 18 * 3600,
    "FUNDING": 12 * 3600,
    "MACRO_EVENT": 48 * 3600,
    "MACRO": 48 * 3600,
    "MARKET_EVENT": 8 * 3600,
    "WHALE_ACTIVITY": 4 * 3600,
    "LIQUIDATION": 3 * 3600,
    "PARTNERSHIP": 8 * 3600,
    "OTHER": 12 * 3600,
}

MAX_FEED_BYTES = 2_000_000
FETCH_TIMEOUT_S = 15.0
MAX_ITEMS_PER_FEED = 80
TITLE_SIMILARITY = 0.82
STORY_SIMILARITY = 0.55
STORY_WINDOW_S = 12 * 3600
CLUSTER_WINDOW_S = 6 * 3600
