"""Keyword groups + negative patterns. Not naive single-keyword matching."""

from __future__ import annotations

import re
from typing import Any

# (event, weight 0-1, positive phrases, negative phrases)
_RULES: list[tuple[str, float, tuple[str, ...], tuple[str, ...]]] = [
    ("DELISTING", 0.95, ("delist", "delisting", "will delist", "removed from listing"), ("not delist",)),
    ("LISTING", 0.9, ("will list", "to list", "lists ", "listing on", "listed on", "new listing"), ("delist", "not listing", "unlisted")),
    ("HACK", 0.95, ("hack", "hacked", "hot wallet drained", "stolen"), ("not a hack", "no hack", "hackathon")),
    ("EXPLOIT", 0.95, ("exploit", "exploited", "zero-day"), ("not an exploit",)),
    ("SECURITY_INCIDENT", 0.9, ("security incident", "security breach", "breach", "drained"), ("no breach",)),
    ("ETF_FLOW", 0.85, ("etf inflow", "etf inflows", "etf outflow", "etf outflows", "etf flow"), ()),
    ("ETF", 0.9, ("etf approval", "spot etf", "bitcoin etf", "ether etf", "etf approved", "etf rejected"), ()),
    ("TOKEN_UNLOCK", 0.85, ("token unlock", "unlocks ", "cliff unlock", "vesting unlock"), ()),
    ("TOKEN_BURN", 0.7, ("token burn", "burned tokens", "burn event"), ()),
    ("TOKEN_MINT", 0.7, ("token mint", "minted", "new tokens minted"), ("spearmint",)),
    ("AIRDROP", 0.7, ("airdrop", "air drop"), ("no airdrop",)),
    ("LAWSUIT", 0.85, ("lawsuit", "sues ", "sued ", "class action"), ()),
    ("LEGAL", 0.75, ("court", "settlement", "indictment", "charges"), ()),
    ("REGULATION", 0.8, ("regulation", "regulatory", "sec files", "cftc", "ban on", "approves crypto"), ()),
    ("EXCHANGE_OUTAGE", 0.8, ("outage", "downtime", "withdrawals paused", "trading halted"), ()),
    ("EXCHANGE_INCIDENT", 0.85, ("insolvency", "halted withdrawals", "proof of reserves failed"), ()),
    ("PARTNERSHIP", 0.6, ("partnership", "partners with", "integrates with"), ("no partnership",)),
    ("ACQUISITION", 0.75, ("acquires", "acquired", "acquisition"), ()),
    ("MERGER", 0.75, ("merger", "merge with"), ()),
    ("FUNDING", 0.65, ("raises $", "funding round", "series a", "series b", "venture round"), ()),
    ("INVESTMENT", 0.6, ("invests in", "investment in", "strategic investment"), ()),
    ("MAINNET", 0.7, ("mainnet launch", "mainnet live", "mainnet is live"), ()),
    ("TESTNET", 0.4, ("testnet",), ()),
    ("NETWORK_UPGRADE", 0.65, ("network upgrade", "hard fork", "soft fork"), ()),
    ("UPGRADE", 0.55, ("protocol upgrade", "upgrades to"), ()),
    ("PRODUCT_LAUNCH", 0.55, ("launches ", "unveils ", "product launch"), ()),
    ("WHALE_ACTIVITY", 0.5, ("whale", "large transfer", "moved $"), ()),
    ("LIQUIDATION", 0.6, ("liquidation cascade", "liquidated", "longs liquidated", "shorts liquidated"), ()),
    ("VOLUME_SPIKE", 0.4, ("volume spike", "record volume"), ()),
    ("PRICE_MOVE", 0.35, ("surges", "plunges", "dumps", "pumps", "all-time high", "crashes"), ()),
    ("MACRO_EVENT", 0.7, ("federal reserve", "interest rate", "cpi ", "fomc", "payrolls"), ()),
]


def classify_event(title: str, body: str = "") -> dict[str, Any]:
    text = f"{title} {body}".lower()
    best: tuple[str, float, str] | None = None
    for event, weight, pos, neg in _RULES:
        if any(n in text for n in neg):
            continue
        hit = next((p for p in pos if p in text), None)
        if not hit:
            continue
        # whole-word-ish for very short tokens
        if len(hit) <= 4 and not re.search(rf"(?<![a-z]){re.escape(hit)}(?![a-z])", text):
            continue
        score = weight
        if hit in title.lower():
            score += 0.05
        if best is None or score > best[1]:
            best = (event, min(1.0, score), hit)
    if best is None:
        return {"eventType": "OTHER", "severity": 0.15, "matched": None}
    return {"eventType": best[0], "severity": best[1], "matched": best[2]}
