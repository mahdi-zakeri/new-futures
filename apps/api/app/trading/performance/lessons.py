"""Deterministic per-trade lesson tags — CUT_WINNER_EARLY, HELD_LOSER, REVENGE_SIZE,
POOR_PLANNED_RR, CLEAN. Every predicate here is the SINGLE source of truth for its pattern:
rr.py's cutWinnersEarlyCount/holdLosersBeyondRiskCount and behavior.py's revenge/cut_early/
hold_long counters call these same functions rather than re-encoding the thresholds, so the
aggregate counts and the per-trade tags can never drift apart.

Templated sentences only — no AI-generated text. Tags describing a pattern (not CLEAN) end in
the same cautionary framing already used for the aggregate alert ("Treat as a review cue, not
a diagnosis." — see alerts.py) since these are descriptive observations, not verdicts.
"""

from __future__ import annotations

from typing import Any

REVIEW_CUE = "Treat as a review cue, not a diagnosis."

CUT_WINNER_MFE_R = 1.5
CUT_WINNER_CAPTURE_FRAC = 0.5
HOLD_LOSER_MAE_R = 1.2
REVENGE_SIZE_MULT = 1.25
POOR_PLANNED_RR_MAX = 1.0


def cut_winner_early(t: dict[str, Any]) -> dict[str, Any] | None:
    """Same predicate as rr.py's cut_winners comprehension / behavior.py's cut_early check:
    win AND MFE>=1.5R AND realizedR < 50% of MFE."""
    if not t.get("win"):
        return None
    mfe = t.get("maxFavorableR")
    r = t.get("realizedR")
    if mfe is None or r is None:
        return None
    mfe_f = float(mfe)
    r_f = float(r)
    if mfe_f < CUT_WINNER_MFE_R or r_f >= CUT_WINNER_CAPTURE_FRAC * mfe_f:
        return None
    capture = (r_f / mfe_f) if mfe_f else 0.0
    return {"maxFavorableR": round(mfe_f, 4), "realizedR": round(r_f, 4), "captureFraction": round(capture, 4)}


def held_loser(t: dict[str, Any]) -> dict[str, Any] | None:
    """Same predicate as rr.py's hold_losers comprehension / behavior.py's hold_long check:
    loss AND MAE>=1.2R."""
    if t.get("win") is not False:
        return None
    mae = t.get("maxAdverseR")
    if mae is None:
        return None
    mae_f = float(mae)
    if mae_f < HOLD_LOSER_MAE_R:
        return None
    return {"maxAdverseR": round(mae_f, 4)}


def revenge_size_reasons(prev: dict[str, Any], cur: dict[str, Any]) -> list[dict[str, Any]]:
    """Same predicate as behavior.py's revenge-sizing check: after a losing trade, size and/or
    leverage increased >=25%. Returns one entry per dimension that triggered (0, 1, or 2) so
    callers can either count per-dimension (behavior.py's existing aggregate semantics) or
    per-trade (a REVENGE_SIZE tag fires if this list is non-empty)."""
    if prev.get("win") is not False:
        return []
    reasons: list[dict[str, Any]] = []
    pq = float(prev.get("quantity") or 0) or 1e-9
    cq = float(cur.get("quantity") or 0)
    if cq > pq * REVENGE_SIZE_MULT:
        reasons.append({"dimension": "quantity", "prev": pq, "cur": cq, "changePct": round((cq / pq - 1) * 100, 2)})
    pl = float(prev.get("leverage") or 1)
    cl = float(cur.get("leverage") or 1)
    if cl > pl * REVENGE_SIZE_MULT:
        reasons.append({"dimension": "leverage", "prev": pl, "cur": cl, "changePct": round((cl / pl - 1) * 100, 2)})
    return reasons


def poor_planned_rr(t: dict[str, Any]) -> dict[str, Any] | None:
    """No pre-existing aggregate formula for this one — reuses the same 1.0 boundary rr.py's
    own RR_BUCKETS already uses for its lowest ("<1") planned-R:R bucket, rather than inventing
    a new threshold."""
    rr = t.get("plannedRr")
    if rr is None:
        return None
    rr_f = float(rr)
    if rr_f >= POOR_PLANNED_RR_MAX:
        return None
    return {"plannedRr": round(rr_f, 4)}


def _sentence(tag: str, values: dict[str, Any]) -> str:
    if tag == "CUT_WINNER_EARLY":
        pct = round(values["captureFraction"] * 100)
        return (
            f"Captured {pct}% of favorable move (MFE {values['maxFavorableR']:.2f}R, "
            f"realized {values['realizedR']:.2f}R). {REVIEW_CUE}"
        )
    if tag == "HELD_LOSER":
        return f"Loss held past {values['maxAdverseR']:.2f}R of adverse excursion. {REVIEW_CUE}"
    if tag == "REVENGE_SIZE":
        dims = [r["dimension"] for r in values["reasons"]]
        parts = []
        for r in values["reasons"]:
            parts.append(f"{r['dimension']} +{r['changePct']:.0f}%")
        label = " and ".join(dims).capitalize() if len(dims) > 1 else dims[0].capitalize()
        return f"{label} increased vs the previous losing trade ({', '.join(parts)}). {REVIEW_CUE}"
    if tag == "POOR_PLANNED_RR":
        return f"Planned R:R was {values['plannedRr']:.2f}, below the 1:1 threshold used for this app's R:R buckets. {REVIEW_CUE}"
    return "No deterministic lesson pattern triggered for this trade."


def tag_lessons(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach a `lessons` array to every trade. Relies on `trades` already being chronologically
    sorted (both normalize_closed_from_paper and normalize_ourbit_history already sort by
    exitTime/entryTime before this is called) so trades[i-1] is the genuinely-previous trade for
    the revenge-sizing check — same ordering assumption behavior.py's own aggregate loop makes."""
    out: list[dict[str, Any]] = []
    for i, t in enumerate(trades):
        lessons: list[dict[str, Any]] = []

        cw = cut_winner_early(t)
        if cw is not None:
            lessons.append({"tag": "CUT_WINNER_EARLY", "sentence": _sentence("CUT_WINNER_EARLY", cw), "values": cw})

        hl = held_loser(t)
        if hl is not None:
            lessons.append({"tag": "HELD_LOSER", "sentence": _sentence("HELD_LOSER", hl), "values": hl})

        if i > 0:
            reasons = revenge_size_reasons(trades[i - 1], t)
            if reasons:
                values = {"reasons": reasons}
                lessons.append({"tag": "REVENGE_SIZE", "sentence": _sentence("REVENGE_SIZE", values), "values": values})

        pr = poor_planned_rr(t)
        if pr is not None:
            lessons.append({"tag": "POOR_PLANNED_RR", "sentence": _sentence("POOR_PLANNED_RR", pr), "values": pr})

        if not lessons:
            lessons.append({"tag": "CLEAN", "sentence": _sentence("CLEAN", {}), "values": {}})

        out.append({**t, "lessons": lessons})
    return out
