"""News alerts reuse STORE.alerts. They never submit orders."""

from __future__ import annotations

import time
import uuid
from typing import Any

ALERT_EVENTS = {
    "HACK": "SECURITY_INCIDENT",
    "EXPLOIT": "SECURITY_INCIDENT",
    "SECURITY_INCIDENT": "SECURITY_INCIDENT",
    "SECURITY_BREACH": "SECURITY_INCIDENT",
    "LISTING": "LISTING",
    "DELISTING": "DELISTING",
    "REGULATION": "REGULATION",
    "ETF": "ETF",
    "ETF_FLOW": "ETF",
    "TOKEN_UNLOCK": "TOKEN_UNLOCK",
}

MIN_IMPACT_FOR_ALERT = 55.0


def alerts_from_signals(signals: list[dict[str, Any]], *, now: float | None = None) -> list[dict[str, Any]]:
    now = now if now is not None else time.time()
    now_ms = int(now * 1000)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for s in signals:
        state = str(s.get("signal") or "")
        et = str(s.get("eventType") or "")
        impact = float(s.get("impactScoreNow") or s.get("impactScore") or 0)
        kind = None
        if impact >= 80 or state in ("HIGH_IMPACT", "MARKET_WIDE"):
            kind = "HIGH_IMPACT_NEWS" if state != "MARKET_WIDE" else "MARKET_WIDE_EVENT"
        elif state == "RISK_WARNING":
            kind = "SECURITY_INCIDENT"
        elif et in ALERT_EVENTS and impact >= MIN_IMPACT_FOR_ALERT:
            kind = ALERT_EVENTS[et]
        elif int(s.get("sourceCount") or 1) >= 2 and impact >= 50:
            kind = "NEWS_CONFIRMATION"
        if not kind:
            continue
        key = f"{s.get('eventId')}:{kind}"
        if key in seen:
            continue
        seen.add(key)
        assets = s.get("assets") or []
        out.append(
            {
                "id": str(uuid.uuid4()),
                "type": kind,
                "rule": kind,
                "symbol": s.get("symbol") or (assets[0] if assets else "MARKET"),
                "severity": "high" if impact >= 80 else "medium",
                "score": impact,
                "message": f"{kind}: {s.get('summary') or s.get('title') or et}",
                "explanation": f"event={et} impact={impact} conf={s.get('confidenceScore')} sources={s.get('sourceCount')}",
                "metadata": {
                    "newsId": s.get("id"),
                    "eventId": s.get("eventId"),
                    "eventType": et,
                    "direction": s.get("direction"),
                    "assets": assets,
                    "executesTrade": False,
                },
                "status": "open",
                "acknowledged": False,
                "ts": now_ms,
                "timestamp": now_ms,
            }
        )
    return out
