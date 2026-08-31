"""Risk alert engine — deduped, severity-ranked, configurable thresholds."""

from __future__ import annotations

import time
from typing import Any

from app.trading.risk import RiskConfig


def build_alerts(
    *,
    metrics: dict[str, Any],
    behavior: dict[str, Any],
    book: dict[str, Any] | None,
    cfg: RiskConfig,
    extras: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """Return ACTIVE alerts. One per kind (dedupe)."""
    extras = extras or {}
    min_sample = int(extras.get("min_sample", 10))
    now = time.time()
    alerts: dict[str, dict[str, Any]] = {}
    n = int(metrics.get("sampleSize") or 0)
    dd = (metrics.get("drawdown") or {}).get("currentDrawdown")
    max_dd = (metrics.get("drawdown") or {}).get("maxDrawdown")
    book_dd = float((book or {}).get("drawdown") or 0)

    def put(kind: str, severity: str, title: str, explanation: str, value: Any, threshold: Any, action: str) -> None:
        alerts[kind] = {
            "kind": kind,
            "severity": severity,
            "title": title,
            "explanation": explanation,
            "value": value,
            "threshold": threshold,
            "sampleSize": n,
            "recommendedAction": action,
            "status": "ACTIVE",
            "timestamp": now,
        }

    if book_dd >= cfg.max_drawdown:
        put(
            "drawdown_limit",
            "CRITICAL",
            "Paper drawdown at or above configured max",
            f"Current book drawdown {book_dd:.1%} ≥ max_drawdown {cfg.max_drawdown:.1%}.",
            book_dd,
            cfg.max_drawdown,
            "Consider pausing new paper entries until drawdown recovers or reviewing risk limits.",
        )
    elif dd is not None and float(dd) >= cfg.max_drawdown * 0.8:
        put(
            "drawdown_elevated",
            "HIGH",
            "Drawdown approaching configured limit",
            f"Equity-curve drawdown {float(dd):.1%} (limit {cfg.max_drawdown:.1%}).",
            dd,
            cfg.max_drawdown,
            "Review open risk and recent losing streaks.",
        )

    exp_r = metrics.get("expectancyR")
    if n >= min_sample and exp_r is not None and float(exp_r) < 0:
        put(
            "negative_expectancy_r",
            "HIGH",
            "Negative expectancy in R over closed sample",
            f"Expectancy_R = {float(exp_r):.3f}R across {n} trades.",
            exp_r,
            0,
            "Historical data suggests reviewing setups before increasing size.",
        )

    wr = metrics.get("winRate")
    avg_w = metrics.get("averageWin")
    avg_l = metrics.get("averageLoss")
    if n >= min_sample and avg_w is not None and avg_l is not None and abs(float(avg_l)) > float(avg_w) * 1.5:
        put(
            "asymmetric_loss",
            "WARNING",
            "Average loss larger than average win",
            f"|avgLoss|={abs(float(avg_l)):.2f} vs avgWin={float(avg_w):.2f} (winRate={wr}).",
            {"avgWin": avg_w, "avgLoss": avg_l},
            "avgWin",
            "Consider focusing on loss control; it may matter more than raising win rate.",
        )

    streaks = metrics.get("streaks") or {}
    max_loss_streak = int(streaks.get("maxLosingStreak") or 0)
    max_allowed = int(extras.get("max_consecutive_losses", 6))
    if max_loss_streak >= max_allowed:
        put(
            "losing_streak",
            "WARNING",
            "Long losing streak in sample",
            f"Max losing streak = {max_loss_streak} (threshold {max_allowed}).",
            max_loss_streak,
            max_allowed,
            "Review whether recent conditions differ from your edge assumptions.",
        )

    for p in behavior.get("patterns") or []:
        if p.get("insufficientSample"):
            continue
        kind = f"behavior_{p.get('kind')}"
        put(
            kind,
            str(p.get("severity") or "WARNING"),
            str(p.get("title")),
            str(p.get("explanation")),
            {"count": p.get("count"), "rate": p.get("rate")},
            None,
            "Treat as a review cue, not a diagnosis.",
        )

    order = {"CRITICAL": 0, "HIGH": 1, "WARNING": 2, "INFO": 3}
    return sorted(alerts.values(), key=lambda a: order.get(str(a["severity"]), 9))
