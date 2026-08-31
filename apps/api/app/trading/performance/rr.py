"""Risk/reward and MAE/MFE analytics."""

from __future__ import annotations

from typing import Any

from app.trading.performance.metrics import _avg, _med, core_metrics


RR_BUCKETS = (
    ("<1", 0.0, 1.0),
    ("1-1.5", 1.0, 1.5),
    ("1.5-2", 1.5, 2.0),
    ("2-3", 2.0, 3.0),
    (">3", 3.0, 1e9),
)


def _bucket(rr: float | None) -> str | None:
    if rr is None:
        return None
    for name, lo, hi in RR_BUCKETS:
        if lo <= rr < hi or (name == ">3" and rr >= 3.0):
            return name
    return None


def rr_analytics(trades: list[dict[str, Any]], min_sample: int = 5) -> dict[str, Any]:
    planned = [float(t["plannedRr"]) for t in trades if t.get("plannedRr") is not None]
    realized = [float(t["realizedR"]) for t in trades if t.get("realizedR") is not None]
    mfe = [float(t["maxFavorableR"]) for t in trades if t.get("maxFavorableR") is not None]
    mae = [float(t["maxAdverseR"]) for t in trades if t.get("maxAdverseR") is not None]
    capture = [float(t["exitEfficiency"]) for t in trades if t.get("exitEfficiency") is not None]

    by_bucket: list[dict[str, Any]] = []
    for name, lo, hi in RR_BUCKETS:
        xs = [t for t in trades if t.get("plannedRr") is not None and lo <= float(t["plannedRr"]) < hi]
        if name == ">3":
            xs = [t for t in trades if t.get("plannedRr") is not None and float(t["plannedRr"]) >= 3.0]
        m = core_metrics(xs)
        by_bucket.append(
            {
                "bucket": name,
                "sampleSize": m["sampleSize"],
                "winRate": m["winRate"],
                "expectancy": m["expectancy"],
                "expectancyR": m["expectancyR"],
                "profitFactor": m["profitFactor"],
                "insufficientSample": m["sampleSize"] < min_sample,
            }
        )

    cut_winners = [
        t
        for t in trades
        if t.get("win")
        and t.get("maxFavorableR") is not None
        and t.get("realizedR") is not None
        and float(t["maxFavorableR"]) >= 1.5
        and float(t["realizedR"]) < 0.5 * float(t["maxFavorableR"])
    ]
    hold_losers = [
        t
        for t in trades
        if t.get("win") is False
        and t.get("maxAdverseR") is not None
        and float(t["maxAdverseR"]) >= 1.2
    ]

    return {
        "sampleSize": len(trades),
        "averagePlannedRr": _avg(planned),
        "medianPlannedRr": _med(planned),
        "averageRealizedR": _avg(realized),
        "medianRealizedR": _med(realized),
        "averageMfeR": _avg(mfe),
        "averageMaeR": _avg(mae),
        "averageCaptureEfficiency": _avg(capture),
        "byPlannedRrBucket": by_bucket,
        "cutWinnersEarlyCount": len(cut_winners),
        "holdLosersBeyondRiskCount": len(hold_losers),
        "scatterMaePnl": [
            {"maeR": t.get("maxAdverseR"), "netPnl": t.get("netPnl"), "id": t.get("id"), "symbol": t.get("symbol")}
            for t in trades
            if t.get("maxAdverseR") is not None
        ][:500],
        "scatterMfePnl": [
            {"mfeR": t.get("maxFavorableR"), "realizedR": t.get("realizedR"), "id": t.get("id"), "symbol": t.get("symbol")}
            for t in trades
            if t.get("maxFavorableR") is not None
        ][:500],
        "formulas": {
            "plannedRr": "|takeProfit - entry| / |entry - stop|",
            "realizedR": "signed price move / stop distance",
            "captureEfficiency": "realizedR / maxFavorableR  (winners with MFE>0)",
            "cutWinnersEarly": "win AND MFE≥1.5R AND realizedR < 50% of MFE",
            "holdLosers": "loss AND MAE≥1.2R",
        },
    }


def enrich_quality(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach analytical tradeQualityScore 0–100 (not predictive)."""
    out = []
    for t in trades:
        score = 50.0
        parts: dict[str, float] = {}
        rr = t.get("plannedRr")
        if rr is not None:
            parts["rr"] = 15 if float(rr) >= 1.5 else (8 if float(rr) >= 1.0 else 0)
        else:
            parts["rr"] = 5
        risk = t.get("riskPct")
        if risk is not None:
            parts["risk"] = 15 if float(risk) <= 0.01 else (8 if float(risk) <= 0.02 else 0)
        else:
            parts["risk"] = 5
        lev = float(t.get("leverage") or 1)
        parts["leverage"] = 10 if lev <= 5 else (5 if lev <= 10 else 0)
        cap = t.get("exitEfficiency")
        if cap is not None and t.get("win"):
            parts["exit"] = 20 if float(cap) >= 0.5 else (10 if float(cap) >= 0.25 else 0)
        elif t.get("win") is False:
            mae = t.get("maxAdverseR")
            parts["exit"] = 10 if mae is not None and float(mae) <= 1.0 else 0
        else:
            parts["exit"] = 5
        mfe = t.get("maxFavorableR")
        if mfe is not None and float(mfe) >= 1:
            parts["mfe"] = 10
        else:
            parts["mfe"] = 5
        if t.get("stopLoss") is not None:
            parts["stop"] = 10
        else:
            parts["stop"] = 0
        score = min(100.0, sum(parts.values()) + 20)
        row = {**t, "tradeQualityScore": round(score, 1), "tradeQualityParts": parts}
        out.append(row)
    return out
