"""Capital-flow alerts. Evidence-based; never claims whales or smart money."""

from __future__ import annotations

import uuid
from typing import Any

from app.analytics.alerts import _alert

KINDS = (
    "CAPITAL_INFLOW",
    "CAPITAL_OUTFLOW",
    "SHORT_COVERING_HYPOTHESIS",
    "LONG_CLOSING_HYPOTHESIS",
    "FLOW_DIVERGENCE",
    "LEVERAGE_BUILDUP",
    "LEVERAGE_RESET",
    "VOLUME_EXPANSION",
    "OI_EXPANSION",
    "OI_COLLAPSE",
    "EXTREME_FUNDING",
    "CAPITAL_FLOW_REVERSAL",
    "HIGH_CHASE_RISK",
)


def events_from_rows(rows: list[dict[str, Any]], now_ms: int) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for row in rows:
        st = row.get("flowState")
        payload = {
            "symbol": row.get("symbol"),
            "scores": {"overall": row.get("capitalFlowScore")},
            "tags": [st, row.get("flowBias")],
            "reasons": {"positive": row.get("positiveEvidence") or [], "negative": row.get("negativeEvidence") or []},
            "timeframe": row.get("timeframe"),
            "confidence": row.get("confidence"),
            "dataQuality": row.get("dataQuality"),
        }
        kind = None
        if st in ("INFLOW", "BULLISH_EXPANSION", "ACCUMULATION"):
            kind = "CAPITAL_INFLOW"
        elif st in ("OUTFLOW", "BEARISH_EXPANSION", "DISTRIBUTION", "CAPITULATION"):
            kind = "CAPITAL_OUTFLOW"
        elif st == "SHORT_COVERING_HYPOTHESIS":
            kind = "SHORT_COVERING_HYPOTHESIS"
        elif st == "LONG_CLOSING_HYPOTHESIS":
            kind = "LONG_CLOSING_HYPOTHESIS"
        elif st == "FLOW_DIVERGENCE":
            kind = "FLOW_DIVERGENCE"
        elif st == "LEVERAGE_BUILDUP":
            kind = "LEVERAGE_BUILDUP"
        elif st == "LEVERAGE_RESET":
            kind = "LEVERAGE_RESET"
        elif st == "EXTENDED_MOVE":
            kind = "HIGH_CHASE_RISK"
        if kind:
            a = _alert(kind, "medium", payload, now_ms, payload["reasons"])
            a["message"] = f"{row.get('symbol')} {kind} ({st}) score={row.get('capitalFlowScore')} conf={row.get('confidence')}"
            a["timeframe"] = row.get("timeframe")
            a["kind"] = kind
            a["flowState"] = st
            alerts.append(a)
        rvol = row.get("relativeVolume")
        if rvol is not None and float(rvol) >= 2.0:
            a = _alert("VOLUME_EXPANSION", "low", payload, now_ms, payload["reasons"])
            a["kind"] = "VOLUME_EXPANSION"
            a["timeframe"] = row.get("timeframe")
            a["message"] = f"{row.get('symbol')} RVOL {float(rvol):.2f}x"
            alerts.append(a)
        oi = row.get("oiChange")
        if oi is not None and abs(float(oi)) >= 0.04:
            k = "OI_EXPANSION" if oi > 0 else "OI_COLLAPSE"
            a = _alert(k, "medium", payload, now_ms, payload["reasons"])
            a["kind"] = k
            a["timeframe"] = row.get("timeframe")
            a["message"] = f"{row.get('symbol')} OI {float(oi)*100:+.1f}%"
            alerts.append(a)
        fund = row.get("funding")
        if fund is not None and abs(float(fund)) >= 0.0015:
            a = _alert("EXTREME_FUNDING", "high", payload, now_ms, payload["reasons"])
            a["kind"] = "EXTREME_FUNDING"
            a["timeframe"] = row.get("timeframe")
            a["message"] = f"{row.get('symbol')} funding {float(fund):.5f} (crowding risk, not direction)"
            alerts.append(a)
        prev = row.get("flowAcceleration")
        if prev is not None and abs(float(prev)) >= 18 and row.get("flowBias") in ("INFLOW", "OUTFLOW"):
            a = _alert("CAPITAL_FLOW_REVERSAL", "medium", payload, now_ms, payload["reasons"])
            a["kind"] = "CAPITAL_FLOW_REVERSAL"
            a["timeframe"] = row.get("timeframe")
            a["message"] = f"{row.get('symbol')} flow score Δ {float(prev):+.1f}"
            alerts.append(a)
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


def store_events(store: Any, events: list[dict[str, Any]]) -> None:
    if not events:
        return
    buf = store.flow_events
    buf[0:0] = events
    del buf[200:]
