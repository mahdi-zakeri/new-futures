"""Deterministic validation / lifecycle analytics. Not predictive."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.trading.lifecycle import IN_TRADE, PRE_FILL, TERMINAL


def _bucket_age(age_s: float) -> str:
    if age_s < 300:
        return "0-5m"
    if age_s < 900:
        return "5-15m"
    if age_s < 1800:
        return "15-30m"
    if age_s < 3600:
        return "30-60m"
    return ">60m"


def summarize_signals(signals: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = defaultdict(int)
    r_vals: list[float] = []
    mfe: list[float] = []
    mae: list[float] = []
    give: list[float] = []
    times_entry: list[float] = []
    decay: list[float] = []
    false_inv = 0
    missed_inv = 0
    ambiguous = 0
    by_age: dict[str, dict[str, float]] = defaultdict(lambda: {"n": 0, "wins": 0, "r": 0.0})
    rule_stats: dict[str, dict[str, float]] = defaultdict(lambda: {"times_triggered": 0, "times_invalidated": 0})
    r_touch = {k: 0 for k in ("0.5", "1", "1.5", "2", "3", "5")}
    for s in signals:
        st = str(s.get("status") or "")
        counts[st] += 1
        if s.get("falseInvalidation"):
            false_inv += 1
        if s.get("missedInvalidation"):
            missed_inv += 1
        if st == "AMBIGUOUS_EXIT":
            ambiguous += 1
        if s.get("triggerTime") and s.get("createdAt"):
            times_entry.append(float(s["triggerTime"]) - float(s["createdAt"]))
        if s.get("initialRuleScore") is not None and s.get("currentRuleScore") is not None:
            decay.append(float(s["initialRuleScore"]) - float(s["currentRuleScore"]))
        out = s.get("outcome") or {}
        if out.get("finalR") is not None:
            r_vals.append(float(out["finalR"]))
        if out.get("maxFavorableR") is not None:
            mfe.append(float(out["maxFavorableR"]))
            for thr, key in ((0.5, "0.5"), (1, "1"), (1.5, "1.5"), (2, "2"), (3, "3"), (5, "5")):
                if float(out["maxFavorableR"]) >= thr:
                    r_touch[key] += 1
        if out.get("maxAdverseR") is not None:
            mae.append(float(out["maxAdverseR"]))
        if out.get("givebackR") is not None:
            give.append(float(out["givebackR"]))
        age = float(s.get("statusAt") or s.get("createdAt") or 0) - float(s.get("createdAt") or 0)
        b = _bucket_age(max(0.0, age) if age else 0)
        by_age[b]["n"] += 1
        if (out.get("label") or "") == "WIN":
            by_age[b]["wins"] += 1
        by_age[b]["r"] += float(out.get("finalR") or 0)
        for snap in s.get("validations") or []:
            for rule in (snap.get("hard") or []) + (snap.get("soft") or []):
                rid = str(rule.get("id") or "?")
                rule_stats[rid]["times_triggered"] += 1
                if not rule.get("ok"):
                    rule_stats[rid]["times_invalidated"] += 1
    n = len(signals) or 1
    closed = [s for s in signals if s.get("status") in TERMINAL and (s.get("outcome") or {}).get("finalR") is not None]
    wins = [s for s in closed if (s.get("outcome") or {}).get("label") == "WIN"]

    def avg(xs: list[float]) -> float | None:
        return (sum(xs) / len(xs)) if xs else None

    def med(xs: list[float]) -> float | None:
        if not xs:
            return None
        ys = sorted(xs)
        return ys[len(ys) // 2]

    return {
        "signals_created": len(signals),
        "signals_validated": counts["VALID"] + counts["VALID_WITH_WARNING"] + counts["WAITING_ENTRY"] + counts["TRIGGERED"] + counts["ACTIVE"] + sum(counts[s] for s in TERMINAL),
        "signals_invalidated": counts["INVALIDATED"],
        "signals_expired": counts["EXPIRED"],
        "signals_triggered": sum(1 for s in signals if s.get("triggerTime")),
        "signals_failed": counts["FAILED"] + counts["SL_HIT"],
        "tp1_hit_rate": sum(1 for s in signals if s.get("tp1Done")) / n,
        "tp2_hit_rate": sum(1 for s in signals if s.get("tp2Done")) / n,
        "final_tp_hit_rate": counts["TP_FINAL_HIT"] / n,
        "sl_hit_rate": counts["SL_HIT"] / n,
        "average_time_to_entry": avg(times_entry),
        "average_R": avg(r_vals),
        "median_R": med(r_vals),
        "average_MFE_R": avg(mfe),
        "average_MAE_R": avg(mae),
        "average_giveback_R": avg(give),
        "average_score_decay": avg(decay),
        "false_invalidation": false_inv,
        "missed_invalidation": missed_inv,
        "ambiguous_exits": ambiguous,
        "r_touch_before_sl": r_touch,
        "lifetime": {k: {**v, "win_rate": (v["wins"] / v["n"] if v["n"] else 0), "avg_R": (v["r"] / v["n"] if v["n"] else 0)} for k, v in by_age.items()},
        "by_status": dict(counts),
        "open": sum(1 for s in signals if s.get("status") in PRE_FILL or s.get("status") in IN_TRADE),
        "win_rate_closed": (len(wins) / len(closed)) if closed else None,
        "rule_stats": dict(rule_stats),
        "note": "RULE_VALIDATION_SCORE is satisfied-rule strength. These rates do not claim a rule predicts future profit.",
    }


def validation_performance(signals: list[dict[str, Any]]) -> dict[str, Any]:
    with_v = [s for s in signals if s.get("validations")]
    high = [s for s in with_v if float(s.get("initialRuleScore") or 0) >= 80]
    low = [s for s in with_v if float(s.get("initialRuleScore") or 0) < 60]
    ab_on = [s for s in signals if s.get("status") != "CANDIDATE"]
    return {
        "with_validation": summarize_signals(with_v),
        "high_initial_score": summarize_signals(high),
        "low_initial_score": summarize_signals(low),
        "all": summarize_signals(ab_on),
        "ab_note": "Compare a run with LifecyclePolicy.validation_enabled=false vs true on the same bars. Score buckets are descriptive, not a forecast.",
    }


def position_performance(pos: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": pos.get("id"),
        "signalId": pos.get("signalId"),
        "pnl": pos.get("realizedPnl") or pos.get("pnl"),
        "R": pos.get("finalR") or pos.get("realizedR"),
        "mfe": pos.get("mfe"),
        "mae": pos.get("mae"),
        "maxFavorableR": pos.get("maxFavorableR"),
        "maxAdverseR": pos.get("maxAdverseR"),
        "givebackR": pos.get("givebackR"),
        "exitEfficiency": pos.get("exitEfficiency"),
        "stop": pos.get("stopLoss"),
        "qty": pos.get("qty"),
        "closed": pos.get("closed"),
        "exitReason": pos.get("exitReason"),
        "stopHistory": pos.get("stopHistory") or [],
        "executions": pos.get("executions") or [],
    }
