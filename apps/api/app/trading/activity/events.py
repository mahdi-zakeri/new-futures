"""Activity events. Distinct from price BREAKOUT tags."""

from __future__ import annotations

import uuid
from typing import Any

from app.analytics.alerts import _alert


def events_from_rows(rows: list[dict[str, Any]], now_ms: int) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for row in rows:
        score = row.get("activityScore")
        payload = {
            "symbol": row.get("symbol"),
            "scores": {"overall": score},
            "tags": [row.get("state"), row.get("category")],
            "marketRegime": row.get("state"),
            "reasons": {"positive": _why(row)},
            "flags": {},
            "timeframe": row.get("timeframe"),
        }
        if score is not None and score >= 75:
            a = _alert("ACTIVITY_ABOVE_THRESHOLD", "medium", payload, now_ms, payload["reasons"])
            a["message"] = f"{row.get('symbol')} activity {score} on {row.get('timeframe')}"
            a["timeframe"] = row.get("timeframe")
            a["kind"] = "ACTIVITY_ABOVE_THRESHOLD"
            alerts.append(a)
        if row.get("activityAcceleration"):
            a = _alert("ACTIVITY_ACCELERATION", "high", payload, now_ms, payload["reasons"])
            a["message"] = f"{row.get('symbol')} activity accelerating on {row.get('timeframe')} (score {score})"
            a["timeframe"] = row.get("timeframe")
            a["kind"] = "ACTIVITY_ACCELERATION"
            alerts.append(a)
        if row.get("activityBreakout"):
            a = _alert("ACTIVITY_BREAKOUT", "high", payload, now_ms, payload["reasons"])
            a["message"] = f"{row.get('symbol')} activity breakout on {row.get('timeframe')} (p{row.get('relativePercentile')})"
            a["timeframe"] = row.get("timeframe")
            a["kind"] = "ACTIVITY_BREAKOUT"
            alerts.append(a)
        vr = row.get("volatilityRatio")
        if vr is not None and float(vr) >= 1.5:
            a = _alert("VOLATILITY_EXPANSION", "medium", payload, now_ms, payload["reasons"])
            a["message"] = f"{row.get('symbol')} ATR expansion {float(vr):.2f}x on {row.get('timeframe')}"
            a["timeframe"] = row.get("timeframe")
            a["kind"] = "VOLATILITY_EXPANSION"
            alerts.append(a)
        rvol = row.get("relativeVolume")
        if rvol is not None and float(rvol) >= 3.0:
            a = _alert("VOLUME_ANOMALY", "medium", payload, now_ms, payload["reasons"])
            a["message"] = f"{row.get('symbol')} RVOL {float(rvol):.2f}x on {row.get('timeframe')}"
            a["timeframe"] = row.get("timeframe")
            a["kind"] = "VOLUME_ANOMALY"
            alerts.append(a)
        if row.get("pattern") in ("SUSTAINED", "FULL_EXPANSION"):
            a = _alert("MULTI_TIMEFRAME_ACTIVITY_ALIGNMENT", "medium", payload, now_ms, payload["reasons"])
            a["message"] = f"{row.get('symbol')} {row.get('pattern')}"
            a["kind"] = "MULTI_TIMEFRAME_ACTIVITY_ALIGNMENT"
            alerts.append(a)
    # de-dupe symbol+kind+tf
    seen: set[str] = set()
    uniq = []
    for a in alerts:
        k = f"{a.get('symbol')}:{a.get('kind')}:{a.get('timeframe')}"
        if k in seen:
            continue
        seen.add(k)
        a["id"] = a.get("id") or str(uuid.uuid4())
        uniq.append(a)
    return uniq[:80]


def _why(row: dict[str, Any]) -> list[str]:
    bits = []
    if row.get("activityScore") is not None:
        bits.append(f"score {row['activityScore']}")
    if row.get("relativeVolume") is not None:
        bits.append(f"RVOL {row['relativeVolume']:.2f}")
    if row.get("direction"):
        bits.append(str(row["direction"]))
    if row.get("state"):
        bits.append(str(row["state"]))
    return bits


def store_events(store: Any, events: list[dict[str, Any]]) -> None:
    if not events:
        return
    buf = store.activity_events
    buf[0:0] = events
    del buf[200:]
