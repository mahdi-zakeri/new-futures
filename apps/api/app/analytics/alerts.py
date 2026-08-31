from __future__ import annotations

import uuid
from typing import Any


def emit_alerts(rows: list[dict[str, Any]], now_ms: int) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for row in rows:
        flags = row.get("flags") or {}
        scores = row.get("scores") or {}
        reasons = row.get("reasons") or {}
        if flags.get("unusualVol") or scores.get("volatility", 0) >= 90:
            alerts.append(_alert("VOLATILITY_SPIKE", "high", row, now_ms, reasons))
        if scores.get("volume", 0) >= 80 or flags.get("volumeIncreasing"):
            alerts.append(_alert("VOLUME_ANOMALY", "medium", row, now_ms, reasons))
        if "BREAKOUT" in (row.get("tags") or []):
            alerts.append(_alert("BREAKOUT", "high", row, now_ms, reasons))
        if "BREAKDOWN" in (row.get("tags") or []):
            alerts.append(_alert("BREAKDOWN", "high", row, now_ms, reasons))
        if flags.get("priceAccelerating") and scores.get("momentum", 0) >= 70:
            alerts.append(_alert("MOMENTUM_ACCELERATION", "medium", row, now_ms, reasons))
        if flags.get("fundingExtreme"):
            alerts.append(_alert("FUNDING_EXTREME", "medium", row, now_ms, reasons))
        if flags.get("trendPersistent") and scores.get("trend", 0) >= 70:
            alerts.append(_alert("TREND_START", "low", row, now_ms, reasons))
    return alerts[:120]


def _alert(rule: str, severity: str, row: dict[str, Any], now_ms: int, reasons: dict[str, Any]) -> dict[str, Any]:
    scores = row.get("scores") or {}
    return {
        "id": str(uuid.uuid4()),
        "type": rule,
        "rule": rule,
        "symbol": row.get("symbol"),
        "severity": severity,
        "score": scores.get("overall") or scores.get("opportunity"),
        "message": f"{row.get('symbol')} {rule}",
        "explanation": "; ".join((reasons.get("positive") or [])[:3]),
        "metadata": {"tags": row.get("tags"), "regime": row.get("marketRegime")},
        "status": "open",
        "acknowledged": False,
        "ts": now_ms,
        "timestamp": now_ms,
    }
