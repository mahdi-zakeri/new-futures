"""Actionable insights — evidence + sample size; no guarantees."""

from __future__ import annotations

from typing import Any

from app.trading.performance.metrics import group_metrics


def build_insights(
    trades: list[dict[str, Any]],
    metrics: dict[str, Any],
    rr: dict[str, Any],
    behavior: dict[str, Any],
    min_sample: int = 10,
) -> list[dict[str, Any]]:
    insights: list[dict[str, Any]] = []
    n = len(trades)

    def add(
        title: str,
        evidence: str,
        action: str,
        strength: str,
        sample: int,
        metric: str,
        value: Any = None,
    ) -> None:
        if sample < min_sample and strength != "LOW":
            strength = "LOW"
        insights.append(
            {
                "title": title,
                "evidence": evidence,
                "suggestedAction": action,
                "strength": strength,
                "sampleSize": sample,
                "metric": metric,
                "value": value,
                "disclaimer": "Historical observation only — not a guarantee of future results.",
            }
        )

    if n < 3:
        return [
            {
                "title": "Insufficient closed trades",
                "evidence": f"Only {n} closed paper trades available.",
                "suggestedAction": "Continue paper trading or run replay/backtests to build a sample.",
                "strength": "LOW",
                "sampleSize": n,
                "metric": "sampleSize",
                "value": n,
                "disclaimer": "Historical observation only — not a guarantee of future results.",
            }
        ]

    avg_w = metrics.get("averageWin")
    avg_l = metrics.get("averageLoss")
    if avg_w is not None and avg_l is not None and abs(float(avg_l)) > float(avg_w) * 1.3:
        add(
            "Loss size may dominate expectancy",
            f"Average win {float(avg_w):.2f} vs average loss {float(avg_l):.2f} across {n} trades.",
            "Consider reducing... risk per trade or tightening stop discipline before chasing higher win rate.",
            "HIGH" if n >= min_sample else "MEDIUM",
            n,
            "averageWin/averageLoss",
            {"averageWin": avg_w, "averageLoss": avg_l},
        )

    cap = rr.get("averageCaptureEfficiency")
    if cap is not None and float(cap) < 0.4 and (rr.get("cutWinnersEarlyCount") or 0) >= 3:
        add(
            "Profit capture efficiency is low vs MFE",
            f"Average capture {float(cap):.0%} with {rr.get('cutWinnersEarlyCount')} early-cut winners.",
            "Potential improvement area: review scale-out / trailing rules so exits capture more of available MFE.",
            "MEDIUM",
            n,
            "exitEfficiency",
            cap,
        )

    by_dir = group_metrics(trades, lambda t: t.get("direction"), min_sample=min_sample)
    for row in by_dir:
        if row["insufficientSample"]:
            continue
        if row.get("expectancy") is not None and float(row["expectancy"]) < 0:
            add(
                f"{row['key']} side shows negative expectancy",
                f"{row['key']}: expectancy={row['expectancy']:.4f}, n={row['sampleSize']}, winRate={row.get('winRate')}.",
                f"Historical data suggests reviewing {row['key']} setups before increasing exposure.",
                "HIGH",
                int(row["sampleSize"]),
                "expectancy_by_direction",
                row,
            )

    by_sym = group_metrics(trades, lambda t: t.get("symbol"), min_sample=min_sample)
    for row in by_sym[:5]:
        if row["insufficientSample"]:
            continue
        if row.get("expectancy") is not None and float(row["expectancy"]) < 0 and float(row.get("netPnl") or 0) < 0:
            add(
                f"{row['key']} underperformed in sample",
                f"Net PnL {row['netPnl']:.2f}, expectancy {row['expectancy']:.4f}, n={row['sampleSize']}.",
                "Consider reducing... allocation to this symbol until expectancy improves.",
                "MEDIUM",
                int(row["sampleSize"]),
                "expectancy_by_symbol",
                row,
            )

    for p in behavior.get("patterns") or []:
        if p.get("count", 0) >= 3:
            add(
                p["title"],
                p["explanation"] + f" (count={p['count']}, n={p['sampleSize']}).",
                "Review recent trades matching this pattern before the next entry.",
                "MEDIUM" if p.get("severity") == "WARNING" else "HIGH",
                int(p["sampleSize"]),
                p["kind"],
                p.get("count"),
            )

    # hour-of-day if timestamps look like epoch seconds
    def hour_key(t: dict[str, Any]) -> str | None:
        ts = t.get("exitTime") or t.get("entryTime")
        if ts is None:
            return None
        x = float(ts)
        if x > 1e12:
            x /= 1000.0
        if x < 1e9:
            return None
        import datetime as dt

        h = dt.datetime.utcfromtimestamp(x).hour
        return f"{h:02d}:00 UTC"

    by_hour = group_metrics(trades, hour_key, min_sample=max(5, min_sample // 2))
    good = [r for r in by_hour if not r["insufficientSample"] and (r.get("expectancy") or 0) > 0]
    bad = [r for r in by_hour if not r["insufficientSample"] and (r.get("expectancy") or 0) < 0]
    if good:
        best = max(good, key=lambda r: float(r.get("expectancy") or 0))
        add(
            "Best hour bucket in sample",
            f"{best['key']} expectancy={best['expectancy']:.4f}, n={best['sampleSize']}.",
            "INFO only — verify with more samples before changing schedule.",
            "LOW",
            int(best["sampleSize"]),
            "expectancy_by_hour",
            best,
        )
    if bad:
        worst = min(bad, key=lambda r: float(r.get("expectancy") or 0))
        add(
            "Weak hour bucket in sample",
            f"{worst['key']} expectancy={worst['expectancy']:.4f}, n={worst['sampleSize']}.",
            "Historical data suggests extra caution during this UTC hour.",
            "LOW",
            int(worst["sampleSize"]),
            "expectancy_by_hour",
            worst,
        )

    return insights[:20]


def scorecard(metrics: dict[str, Any], rr: dict[str, Any], behavior: dict[str, Any]) -> dict[str, Any]:
    """Explainable category scores 0–100."""
    n = int(metrics.get("sampleSize") or 0)

    def clamp(x: float) -> float:
        return max(0.0, min(100.0, x))

    # Risk management: drawdown + risk. `or 0` would silently turn "no real capital basis"
    # (maxDrawdown is None — see engine.py's capitalBasis chain) into a fake perfect score, so
    # None is checked explicitly and propagated instead.
    raw_max_dd = (metrics.get("drawdown") or {}).get("maxDrawdown")
    risk = None if raw_max_dd is None else clamp(100 - float(raw_max_dd) * 400)  # 25% DD → 0

    # RR
    avg_rr = rr.get("averagePlannedRr")
    rr_score = clamp(40 + (float(avg_rr) - 1.0) * 30) if avg_rr is not None else 50.0

    # Discipline: fewer behavior patterns
    pats = len(behavior.get("patterns") or [])
    discipline = clamp(100 - pats * 12)

    # Consistency: profit factor + win rate
    pf = metrics.get("profitFactor")
    wr = metrics.get("winRate")
    consistency = 50.0
    if pf is not None:
        consistency = clamp(40 + float(pf) * 20)
    if wr is not None:
        consistency = clamp((consistency + float(wr) * 100) / 2)

    # Exit quality
    cap = rr.get("averageCaptureEfficiency")
    exit_q = clamp(float(cap) * 100) if cap is not None else 50.0

    # Profitability
    exp = metrics.get("expectancy")
    profit = 50.0
    if exp is not None:
        profit = clamp(50 + float(exp) / max(1.0, abs(float(metrics.get("averageWin") or 1))) * 40)

    # Drawdown control
    dd_ctrl = risk

    no_basis_note = "No real capital basis available for this account (see capitalBasis) — drawdown % cannot be computed."
    cats = {
        "riskManagement": {"score": None, "note": no_basis_note} if risk is None else {"score": round(risk, 1), "note": "From max drawdown on equity curve"},
        "positionSizing": {"score": 55.0, "note": "Proxy until fuller size-vs-equity series; see behavior revenge sizing"},
        "discipline": {"score": round(discipline, 1), "note": "Fewer active behavioral flags → higher"},
        "consistency": {"score": round(consistency, 1), "note": "Blend of profit factor and win rate"},
        "entryQuality": {"score": 50.0, "note": "Requires richer entry-vs-MFE series; placeholder mid"},
        "exitQuality": {"score": round(exit_q, 1), "note": "Average MFE capture efficiency"},
        "riskReward": {"score": round(rr_score, 1), "note": "From average planned R:R"},
        "profitability": {"score": round(profit, 1), "note": "From expectancy vs avg win scale"},
        "drawdownControl": {"score": None, "note": no_basis_note} if dd_ctrl is None else {"score": round(dd_ctrl, 1), "note": "Same basis as riskManagement for now"},
    }
    scored = [(k, v) for k, v in cats.items() if v["score"] is not None]
    scores = [v["score"] for _, v in scored]
    overall = sum(scores) / len(scores) if scores else 0
    strongest = max(scored, key=lambda kv: kv[1]["score"]) if scored else (None, None)
    weakest = min(scored, key=lambda kv: kv[1]["score"]) if scored else (None, None)
    return {
        "overall": round(overall, 1),
        "categories": cats,
        "strongest": strongest[0],
        "weakest": weakest[0],
        "sampleSize": n,
        "note": "Analytical scorecard — not a predictive rating. Opaque AI scores are not used.",
    }
