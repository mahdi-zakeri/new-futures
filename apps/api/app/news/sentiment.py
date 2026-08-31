"""Deterministic lexicon sentiment. Not a trading direction."""

from __future__ import annotations

BULL = (
    "approval",
    "approved",
    "inflow",
    "inflows",
    "partnership",
    "lists",
    "listing",
    "launch",
    "upgrade",
    "ath",
    "all-time high",
    "surge",
    "rally",
    "bullish",
    "record",
    "adoption",
)
BEAR = (
    "hack",
    "hacked",
    "exploit",
    "stolen",
    "breach",
    "lawsuit",
    "ban",
    "rejected",
    "outflow",
    "outflows",
    "delist",
    "crash",
    "plunge",
    "insolvency",
    "outage",
    "bearish",
    "investigation",
    "charges",
    "unlock",
)


def sentiment_of(title: str, body: str = "") -> dict[str, object]:
    text = f"{title} {body}".lower()
    b = sum(1 for w in BULL if w in text)
    r = sum(1 for w in BEAR if w in text)
    if b == 0 and r == 0:
        return {"direction": "UNKNOWN", "bullHits": 0, "bearHits": 0}
    if b > 0 and r > 0:
        if abs(b - r) <= 1:
            return {"direction": "MIXED", "bullHits": b, "bearHits": r}
        return {"direction": "BULLISH" if b > r else "BEARISH", "bullHits": b, "bearHits": r}
    if b > 0:
        return {"direction": "BULLISH", "bullHits": b, "bearHits": 0}
    return {"direction": "BEARISH", "bullHits": 0, "bearHits": r}
