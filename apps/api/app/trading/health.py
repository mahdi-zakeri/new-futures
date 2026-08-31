"""Deterministic strategy health. No ML."""

from __future__ import annotations

from typing import Any

from app.trading.lifecycle import LIVE_UI


def health(trades: list[dict[str, Any]], signals: list[dict[str, Any]], data_age_s: float | None, drawdown: float) -> dict[str, Any]:
    recent = trades[-20:]
    pnls = [float(t.get("net_pnl") or t.get("pnl") or 0) for t in recent]
    wr = (sum(1 for p in pnls if p > 0) / len(pnls)) if pnls else None
    exp = (sum(pnls) / len(pnls)) if pnls else 0.0
    freq = len([s for s in signals if s.get("status") in LIVE_UI and s.get("status") != "CANDIDATE"])
    stale = data_age_s is not None and data_age_s > 60
    status = "HEALTHY"
    reasons = []
    if stale:
        status = "DEGRADED"
        reasons.append("stale market data")
    if drawdown >= 0.1:
        status = "WARNING" if status == "HEALTHY" else status
        reasons.append(f"drawdown {drawdown:.1%}")
    if wr is not None and wr < 0.35 and len(pnls) >= 8:
        status = "WARNING"
        reasons.append(f"recent win rate {wr:.0%}")
    if exp < 0 and len(pnls) >= 8:
        status = "DEGRADED" if drawdown >= 0.12 else status
        reasons.append("negative expectancy")
    if freq == 0 and not stale:
        reasons.append("no recent signals")
    if drawdown >= 0.2:
        status = "DISABLED"
        reasons.append("drawdown halt")
    return {
        "status": status,
        "recentWinRate": wr,
        "recentExpectancy": exp,
        "drawdown": drawdown,
        "signalFrequency": freq,
        "dataAgeSeconds": data_age_s,
        "reasons": reasons,
    }
