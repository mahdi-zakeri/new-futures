"""Hard/soft revalidation. RULE_VALIDATION_SCORE is satisfied-rule strength, not P(profit)."""

from __future__ import annotations

from typing import Any

from app.trading.lifecycle_policy import LifecyclePolicy
from app.trading.sessions import active_sessions


HARD_RULES = (
    ("htf_trend", "Higher-timeframe trend must not reverse against the position", "critical"),
    ("liquidity", "Liquidity score must stay above the configured floor", "critical"),
    ("spread", "Spread must stay below the configured ceiling", "critical"),
    ("max_age", "Signal age must be below signal_max_age", "critical"),
    ("entry_chase", "Price must not run beyond entry_chase_atr from entry", "critical"),
    ("session", "Optional: originating session still relevant", "critical"),
)

SOFT_RULES = (
    ("rel_volume", "Relative volume should remain above the soft threshold", "warning"),
    ("funding", "Absolute funding should stay below the soft cap", "warning"),
)


def _mtf_against(direction: str, snap: dict[str, Any] | None) -> bool:
    if not snap:
        return False
    mtf = snap.get("mtf") or {}
    per = mtf.get("perTimeframe") or {}
    tag = per.get("1h") or per.get("Min60") or snap.get("primaryRegime")
    if direction == "LONG" and tag == "TREND_DOWN":
        return True
    if direction == "SHORT" and tag == "TREND_UP":
        return True
    return False


def _age_s(signal: dict[str, Any], now: float) -> float:
    return max(0.0, float(now) - float(signal.get("createdAt") or now))


def decay_score(initial: float, age_s: float, policy: LifecyclePolicy) -> float:
    if policy.decay_kind == "none" or policy.signal_max_age_s <= 0:
        return initial
    age = min(age_s, policy.signal_max_age_s)
    if policy.decay_kind == "threshold_age" and age_s < policy.decay_warn_age_s:
        return initial
    return max(0.0, initial - (age / policy.signal_max_age_s) * policy.decay_factor)


def evaluate_rules(
    signal: dict[str, Any],
    snap: dict[str, Any] | None,
    last: float | None,
    now: float,
    policy: LifecyclePolicy,
    data_age_s: float | None,
) -> dict[str, Any]:
    """Return hard/soft results. Stale data → skip (result DATA_STALE), do not invent a new verdict."""
    v = (snap or {}).get("values") or {}
    scores = (snap or {}).get("scores") or {}
    hard: list[dict[str, Any]] = []
    soft: list[dict[str, Any]] = []
    direction = signal.get("direction") or "LONG"
    age = _age_s(signal, now)
    atr = float(v.get("ATR") or (signal.get("featuresAtSignal") or {}).get("ATR") or 0)
    entry = float(signal.get("entry") or 0)

    if data_age_s is not None and data_age_s > policy.max_data_age_s:
        return {
            "result": "DATA_STALE",
            "hard": [],
            "soft": [],
            "ruleScore": signal.get("currentRuleScore"),
            "stale": True,
        }

    def add_hard(rid: str, ok: bool, detail: str) -> None:
        desc = next(d for i, d, _ in HARD_RULES if i == rid)
        hard.append({"id": rid, "ok": ok, "severity": "critical", "description": desc, "detail": detail, "action": "INVALIDATED" if not ok else "KEEP"})

    def add_soft(rid: str, ok: bool, detail: str) -> None:
        desc = next(d for i, d, _ in SOFT_RULES if i == rid)
        soft.append({"id": rid, "ok": ok, "severity": "warning", "description": desc, "detail": detail, "action": "WARNING" if not ok else "KEEP"})

    if policy.hard_htf_trend:
        against = _mtf_against(direction, snap)
        add_hard("htf_trend", not against, "against" if against else "aligned_or_unknown")
    liq = float((snap or {}).get("liquidityScore") or scores.get("liquidity") or 50)
    add_hard("liquidity", liq >= policy.hard_min_liquidity, f"liquidity={liq}")
    spread = float(v.get("spread_percentage") or 0)
    add_hard("spread", spread <= policy.hard_max_spread_pct, f"spread_pct={spread}")
    add_hard("max_age", age < policy.signal_max_age_s, f"age_s={age:.1f}")
    chase_ok = True
    if last is not None and entry and atr > 0:
        dist = abs(float(last) - entry)
        chase_ok = dist <= policy.entry_chase_atr * atr
    add_hard("entry_chase", chase_ok, "within_atr" if chase_ok else "chased")
    sess_ok = True
    if policy.expire_on_session_change and signal.get("session"):
        now_s = (snap or {}).get("sessions") or active_sessions()
        sess_ok = signal.get("session") in now_s
    add_hard("session", sess_ok, "session_ok" if sess_ok else "session_changed")

    rel_vol = float(v.get("relative_volume") or 0)
    add_soft("rel_volume", rel_vol >= policy.soft_min_relative_volume or rel_vol == 0, f"rel_vol={rel_vol}")
    funding = abs(float(v.get("current_funding") or ((snap or {}).get("intel") or {}).get("fundingRate") or 0))
    add_soft("funding", funding <= policy.soft_max_abs_funding, f"funding={funding}")

    hw, sw = policy.weight_hard, policy.weight_soft
    total = hw * len(hard) + sw * len(soft)
    got = hw * sum(1 for r in hard if r["ok"]) + sw * sum(1 for r in soft if r["ok"])
    raw = 100.0 * got / total if total else 0.0
    initial = float(signal.get("initialRuleScore") or signal.get("confidenceScore") or raw)
    current = decay_score(raw if raw else initial, age, policy)

    hard_fail = [r for r in hard if not r["ok"]]
    soft_fail = [r for r in soft if not r["ok"]]
    if age >= policy.signal_max_age_s or any(r["id"] == "max_age" and not r["ok"] for r in hard):
        result = "EXPIRED"
    elif hard_fail or current < policy.invalidation_threshold:
        result = "INVALIDATED"
    elif current < policy.minimum_rule_score or soft_fail:
        result = "VALID_WITH_WARNING"
    else:
        result = "VALID"

    snap_row = {
        "signalId": signal.get("id"),
        "ts": now,
        "price": last,
        "trend": (snap or {}).get("primaryRegime"),
        "momentum": scores.get("momentum"),
        "volume": scores.get("volume"),
        "volatility": scores.get("volatility"),
        "oi": ((snap or {}).get("intel") or {}).get("openInterest") or ((snap or {}).get("intel") or {}).get("holdVol"),
        "funding": ((snap or {}).get("intel") or {}).get("fundingRate"),
        "orderflow": scores.get("orderflow") or scores.get("orderFlow"),
        "regime": (snap or {}).get("primaryRegime"),
        "session": ((snap or {}).get("sessions") or [None])[0],
        "liquidity": liq,
        "ruleScore": round(current, 3),
        "scoreKind": "RULE_VALIDATION_SCORE",
        "result": result,
        "hard": hard,
        "soft": soft,
        "signalAge": age,
        "timeToExpiration": max(0.0, policy.signal_max_age_s - age),
        "decayKind": policy.decay_kind,
    }
    return {
        "result": result,
        "hard": hard,
        "soft": soft,
        "ruleScore": round(current, 3),
        "stale": False,
        "snapshot": snap_row,
        "warnings": [r["id"] for r in soft_fail],
        "hardFailed": [r["id"] for r in hard_fail],
    }
