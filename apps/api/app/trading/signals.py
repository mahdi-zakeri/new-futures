"""Signal lifecycle. Statuses are explicit; confidence is RULE_CONFIDENCE_SCORE."""

from __future__ import annotations

import time
import uuid
from typing import Any

from app.trading.lifecycle import DUP_BLOCK, PROTECTED_MERGE, attach_lifecycle
from app.trading.lifecycle_policy import LifecyclePolicy, policy_from_dict
from app.trading.risk import RiskConfig, geometry, geometry_from_stop, validate
from app.trading.sessions import active_sessions
from app.trading.versions import FEATURE_VERSION, LIFECYCLE_VERSION, RISK_VERSION

# Strategy-supplied explainability fields carried onto the signal as-is.
STRATEGY_EXTRAS = (
    "setup",
    "setupReference",
    "ruleScore",
    "ruleScoreKind",
    "quality",
    "signalTier",
    "groupScores",
    "conditions",
)


def _id() -> str:
    return uuid.uuid4().hex[:16]


def build_signal(
    *,
    snap: dict[str, Any],
    eval_row: dict[str, Any],
    cfg: RiskConfig,
    portfolio: dict[str, Any],
    existing: list[dict[str, Any]],
    data_age_s: float | None,
    now: float | None = None,
) -> dict[str, Any]:
    """`now` is epoch seconds. Historical replay passes the virtual clock, never wall time."""
    v = snap["values"]
    entry = float(v.get("close") or 0)
    atr = float(v.get("ATR") or 0)
    direction = eval_row["direction"]
    hint = eval_row.get("geometry") or {}
    if hint.get("stopLoss"):
        geo = geometry_from_stop(direction, entry, float(hint["stopLoss"]), cfg, tp_r=hint.get("tpFinalR"))
    else:
        geo = geometry(direction, entry, atr, cfg, rr=None)
    now = time.time() if now is None else float(now)
    symbol = snap["symbol"]
    sid = eval_row["strategyId"]
    dup = any(
        s.get("symbol") == symbol
        and s.get("strategyId") == sid
        and s.get("status") in DUP_BLOCK
        for s in existing
    )
    last_same = max(
        (s.get("createdAt") or 0 for s in existing if s.get("symbol") == symbol and s.get("strategyId") == sid),
        default=0,
    )
    cool = (now - last_same) < cfg.cooldown_seconds if last_same else False
    ok, fail = validate(
        cfg=cfg,
        direction=direction,
        geo=geo,
        liquidity_score=float(snap.get("liquidityScore") or 0),
        spread_pct=float(v.get("spread_percentage") or 0),
        data_age_s=data_age_s,
        open_positions=int(portfolio.get("openCount") or 0),
        symbol_exposure=float(portfolio.get("bySymbol", {}).get(symbol, 0)),
        total_exposure=float(portfolio.get("exposure") or 0),
        daily_pnl_frac=float(portfolio.get("dailyPnlFrac") or 0),
        drawdown=float(portfolio.get("drawdown") or 0),
        duplicate=dup,
        in_cooldown=cool,
        session_ok=True if "session blocked" not in (eval_row.get("reasons") or {}).get("failed", []) else False,
    )
    reasons = dict(eval_row.get("reasons") or {"passed": [], "failed": [], "warnings": []})
    reasons["failed"] = list(reasons.get("failed") or []) + fail
    if eval_row.get("pass") and ok:
        status = "CREATED"
    elif eval_row.get("pass") or fail:
        status = "INVALIDATED"
    else:
        status = "CANDIDATE"
    sessions = snap.get("sessions") or active_sessions()
    row = {
        "id": _id(),
        "symbol": symbol,
        "timestamp": snap.get("timestamp"),
        "createdAt": now,
        "strategyId": sid,
        "strategy": eval_row.get("strategyName"),
        "strategyVersion": eval_row.get("strategyVersion"),
        "featureVersion": FEATURE_VERSION,
        "riskVersion": RISK_VERSION,
        "lifecycleVersion": LIFECYCLE_VERSION,
        "direction": direction,
        "timeframe": snap.get("timeframe"),
        "entry": geo["entry"],
        "stopLoss": geo["stopLoss"],
        "takeProfit": geo["takeProfit"],
        "riskReward": geo["riskReward"],
        "positionSize": geo["positionSize"],
        "confidenceScore": eval_row.get("confidence"),
        "confidenceKind": "RULE_CONFIDENCE_SCORE",
        "marketRegime": snap.get("primaryRegime"),
        "regimeTags": snap.get("regimeTags"),
        "session": sessions[0] if sessions else None,
        "sessions": sessions,
        "reasons": reasons,
        "status": status,
        "mtf": snap.get("mtf"),
        "featuresAtSignal": {
            k: v.get(k)
            for k in ("RSI", "RSI_slope", "relative_volume", "volume_rel_prev", "ATR", "EMA9", "EMA21", "close")
        },
        "warnings": reasons.get("warnings") or [],
        "validationScoreKind": "RULE_VALIDATION_SCORE",
    }
    for key in STRATEGY_EXTRAS:
        if eval_row.get(key) is not None:
            row[key] = eval_row[key]
    overrides = eval_row.get("lifecyclePolicy")
    if overrides:
        row["lifecyclePolicy"] = dict(overrides)
    attach_lifecycle(row, policy_from_dict(overrides, LifecyclePolicy()))
    return row


def merge_signals(existing: list[dict[str, Any]], incoming: list[dict[str, Any]], limit: int = 500) -> list[dict[str, Any]]:
    """Keep paper-filled rows; replace the latest eval per symbol+strategy (including CANDIDATE)."""
    protected_status = set(PROTECTED_MERGE)
    protected = [s for s in existing if s.get("status") in protected_status]
    protected_keys = {(s.get("symbol"), s.get("strategyId")) for s in protected}
    incoming_kept = [s for s in incoming if (s.get("symbol"), s.get("strategyId")) not in protected_keys]
    incoming_keys = {(s.get("symbol"), s.get("strategyId")) for s in incoming_kept}
    rest = [
        s
        for s in existing
        if s.get("status") not in protected_status and (s.get("symbol"), s.get("strategyId")) not in incoming_keys
    ]
    incoming_kept.sort(key=lambda s: 0 if s.get("status") in ("ACTIVE", "TRIGGERED") else 1)
    return (incoming_kept + protected + rest)[:limit]
