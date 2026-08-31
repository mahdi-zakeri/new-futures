"""Plain-language signal description: when it was born, why it existed, why it died.

Deterministic. Not a forecast. RULE_SCORE is satisfied-rule strength, not P(profit).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

_REASON_HINTS = {
    "DATA_STALE": "market data older than the allowed age — new validation skipped/failed",
    "NO_SIGNAL_DATA_STALE": "market data was stale at generation; risk blocked a live signal",
    "TIME_EXPIRATION": "signal aged out before price hit entry (EXPIRED, not a trade failure)",
    "score_threshold": "RULE_SCORE fell below the invalidation threshold on re-check",
    "session blocked": "current cash session is not in the strategy allowlist",
    "duplicate": "same symbol+strategy already has a live or recently filled signal",
    "in_cooldown": "cooldown after the last signal on this symbol+strategy",
    "entry_chase": "price ran too far from the setup reference (chased entry)",
    "HTF": "higher-timeframe trend no longer aligned",
}


def _iso(ts: float | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _uniq(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in items:
        s = str(x).strip()
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(s)
    return out


def _hint(raw: str) -> str:
    for key, text in _REASON_HINTS.items():
        if key.lower() in raw.lower():
            return f"{raw} — {text}"
    return raw


def describe_signal(sig: dict[str, Any]) -> dict[str, Any]:
    reasons = sig.get("reasons") or {}
    passed = [str(x) for x in (reasons.get("passed") or [])]
    failed = [str(x) for x in (reasons.get("failed") or [])]
    warnings = [str(x) for x in (reasons.get("warnings") or sig.get("warnings") or [])]
    status = str(sig.get("status") or "")
    created = float(sig.get("createdAt") or 0)
    status_at = float(sig.get("statusAt") or 0) or None
    events = list(sig.get("events") or [])
    inv = next((e for e in reversed(events) if e.get("type") == "SignalInvalidated"), None)
    exp = next((e for e in reversed(events) if e.get("type") == "SignalExpired"), None)
    closed_ev = inv or exp
    closed_at = float((closed_ev or {}).get("ts") or status_at or 0) or None
    status_reason = str(sig.get("statusReason") or "") or None

    why_closed: list[str] = []
    if status == "INVALIDATED":
        if status_reason:
            why_closed.append(_hint(status_reason))
        if inv and inv.get("reason") and str(inv["reason"]) != status_reason:
            why_closed.append(_hint(str(inv["reason"])))
        why_closed.extend(_hint(x) for x in failed)
        if not why_closed:
            why_closed = ["invalidated; no rule text stored — open signal detail for the event log"]
    elif status == "EXPIRED":
        why_closed.append(_hint(status_reason or "TIME_EXPIRATION"))
    elif status == "CANDIDATE":
        why_closed.extend(_hint(x) for x in failed)
        if not why_closed:
            why_closed = ["candidate: some strategy rules did not pass, so it is not a trade signal"]
    elif failed:
        why_closed.extend(_hint(x) for x in failed)

    why_closed = _uniq(why_closed)

    direction = str(sig.get("direction") or "?")
    strategy = str(sig.get("strategy") or sig.get("strategyId") or "?")
    setup = sig.get("setup")
    score = sig.get("ruleScore") if sig.get("ruleScore") is not None else sig.get("confidenceScore")
    when = _iso(created) or "unknown time"
    summary = f"{direction} {strategy}"
    if setup:
        summary += f" ({setup})"
    summary += f" generated {when}, status {status}"
    if status in ("INVALIDATED", "EXPIRED") and closed_at and abs(float(closed_at) - created) > 1:
        summary += f", closed {_iso(closed_at)}"
    if score is not None:
        summary += f". RULE_SCORE {score}/100 is satisfied-rule strength, not P(profit)."

    return {
        "generatedAt": created or None,
        "generatedAtIso": _iso(created),
        "closedAt": closed_at,
        "closedAtIso": _iso(closed_at) if closed_at else None,
        "status": status,
        "statusReason": status_reason,
        "summary": summary.strip(),
        "whyGenerated": passed[:12],
        "whyClosed": why_closed[:12],
        "warnings": warnings[:8],
        "session": sig.get("session"),
        "regime": sig.get("marketRegime"),
        "timeframe": sig.get("timeframe"),
        "quality": sig.get("quality"),
        "confidenceScore": sig.get("confidenceScore"),
        "ruleScore": sig.get("ruleScore"),
    }
