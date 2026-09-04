"""Behavioral pattern detection — neutral language, evidence + sample size."""

from __future__ import annotations

from typing import Any

from app.trading.performance.lessons import cut_winner_early, held_loser, revenge_size_reasons


def behavior_analytics(trades: list[dict[str, Any]], min_sample: int = 8) -> dict[str, Any]:
    n = len(trades)
    patterns: list[dict[str, Any]] = []
    if n < 2:
        return {"sampleSize": n, "patterns": [], "note": "Need ≥2 closed trades."}

    revenge = 0
    size_after_loss: list[float] = []
    lev_after_loss: list[float] = []
    rapid_reentry = 0
    cut_early = 0
    hold_long = 0
    overconf = 0

    for i in range(1, n):
        prev, cur = trades[i - 1], trades[i]
        if prev.get("win") is False:
            # Reuses lessons.py's shared revenge_size_reasons — same 25% threshold, same
            # per-dimension counting (a trade whose size AND leverage both jump still adds 2
            # here, matching this aggregate's historical semantics).
            for reason in revenge_size_reasons(prev, cur):
                revenge += 1
                ratio = reason["cur"] / reason["prev"] - 1
                if reason["dimension"] == "quantity":
                    size_after_loss.append(ratio)
                else:
                    lev_after_loss.append(ratio)
            pt = prev.get("exitTime")
            ct = cur.get("entryTime")
            if pt is not None and ct is not None:
                gap = float(ct) - float(pt)
                if 0 <= gap < 300:
                    rapid_reentry += 1

        # Reuses lessons.py's shared cut_winner_early / held_loser predicates.
        if cut_winner_early(cur) is not None:
            cut_early += 1
        if held_loser(cur) is not None:
            hold_long += 1

    # overconfidence: after 3 wins, size/leverage up
    streak = 0
    for i, t in enumerate(trades):
        if t.get("win"):
            streak += 1
        else:
            streak = 0
        if streak >= 3 and i + 1 < n:
            nxt = trades[i + 1]
            if float(nxt.get("quantity") or 0) > float(t.get("quantity") or 0) * 1.2:
                overconf += 1
            if float(nxt.get("leverage") or 1) > float(t.get("leverage") or 1) * 1.2:
                overconf += 1

    def add(kind: str, title: str, count: int, explanation: str, severity: str = "WARNING") -> None:
        if count <= 0:
            return
        patterns.append(
            {
                "kind": kind,
                "title": title,
                "count": count,
                "rate": count / max(1, n - 1),
                "sampleSize": n,
                "severity": severity if count >= 3 else "INFO",
                "explanation": explanation,
                "insufficientSample": n < min_sample,
            }
        )

    add(
        "revenge_sizing",
        "Potential revenge-trading pattern detected",
        revenge,
        "After a losing trade, subsequent size and/or leverage increased by ≥25% in some cases.",
        "HIGH",
    )
    add(
        "rapid_reentry",
        "Rapid re-entry after losses",
        rapid_reentry,
        "New entry within 5 minutes of a losing exit.",
    )
    add(
        "cut_winners",
        "Winners may be cut early vs available MFE",
        cut_early,
        "Winning trades where realized R < 50% of maximum favorable R (MFE ≥ 1.5R).",
    )
    add(
        "hold_losers",
        "Losers held beyond planned risk (MAE)",
        hold_long,
        "Losing trades with max adverse excursion ≥ 1.2R.",
        "HIGH",
    )
    add(
        "overconfidence_size",
        "Size/leverage increase after winning streak",
        overconf,
        "After ≥3 consecutive wins, next trade used larger size or leverage.",
    )

    # duration: losers vs winners
    win_d = [float(t["durationSec"]) for t in trades if t.get("win") and t.get("durationSec") is not None]
    loss_d = [float(t["durationSec"]) for t in trades if t.get("win") is False and t.get("durationSec") is not None]
    avg_wd = sum(win_d) / len(win_d) if win_d else None
    avg_ld = sum(loss_d) / len(loss_d) if loss_d else None
    if avg_wd and avg_ld and avg_ld > avg_wd * 1.5 and len(loss_d) >= 5:
        patterns.append(
            {
                "kind": "loss_hold_duration",
                "title": "Losing trades held longer than winners",
                "count": len(loss_d),
                "rate": None,
                "sampleSize": n,
                "severity": "WARNING",
                "explanation": f"Avg loss duration {avg_ld:.0f}s vs avg win {avg_wd:.0f}s.",
                "insufficientSample": n < min_sample,
            }
        )

    return {
        "sampleSize": n,
        "patterns": patterns,
        "sizeIncreaseAfterLossAvg": (sum(size_after_loss) / len(size_after_loss)) if size_after_loss else None,
        "leverageIncreaseAfterLossAvg": (sum(lev_after_loss) / len(lev_after_loss)) if lev_after_loss else None,
        "avgWinDurationSec": avg_wd,
        "avgLossDurationSec": avg_ld,
        "note": "Behavioral labels are analytical heuristics, not psychological diagnoses.",
    }
