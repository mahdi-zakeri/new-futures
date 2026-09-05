"""Orchestrate trader performance snapshot from paper or live Ourbit history."""

from __future__ import annotations

from typing import Any

from app.trading.performance.alerts import build_alerts
from app.trading.performance.behavior import behavior_analytics
from app.trading.performance.closed import data_quality, normalize_closed_from_paper
from app.trading.performance.insights import build_insights, scorecard
from app.trading.performance.lessons import tag_lessons
from app.trading.performance.metrics import core_metrics, group_metrics
from app.trading.performance.rr import enrich_quality, rr_analytics
from app.trading.risk import RiskConfig


def build_performance_snapshot(
    store: Any,
    *,
    cfg: RiskConfig | None = None,
    min_sample: int = 10,
    period: str | None = None,
    source: str = "paper",
    live_trades: list[dict[str, Any]] | None = None,
    live_meta: dict[str, Any] | None = None,
    live_capital_override: float | None = None,
) -> dict[str, Any]:
    """source: paper | live. live_trades from Ourbit history_positions (read-only)."""
    _ = period
    cfg = cfg or RiskConfig()
    src = (source or "paper").lower().strip()
    if src not in ("paper", "live"):
        src = "paper"

    book = getattr(store, "paper", None) or {}
    signals = list(getattr(store, "signals", None) or [])

    if src == "live":
        trades = tag_lessons(enrich_quality(list(live_trades or getattr(store, "live_closed_trades", None) or [])))
        trades = [t for t in trades if t.get("account") != "paper"]
        meta = live_meta or getattr(store, "live_account_meta", None) or {}
        from app.trading.performance.ourbit_live import live_data_quality

        dq = live_data_quality(trades, meta)

        # Honest capital-basis chain — NEVER cfg.initial_capital (the paper default) as a
        # silent fallback for live. Every consumer must know exactly which of these resolved.
        initial_est = meta.get("initialCapitalEstimate")
        deposit_total = meta.get("depositTotal")
        if initial_est is not None and initial_est > 0:
            initial, capital_basis = float(initial_est), "backsolved_equity"
        elif deposit_total is not None and deposit_total > 0:
            initial, capital_basis = float(deposit_total), "deposit_total"
        elif live_capital_override is not None and live_capital_override > 0:
            initial, capital_basis = float(live_capital_override), "user_provided"
        else:
            initial, capital_basis = None, "unavailable"

        open_book = {
            "equity": meta.get("equityNow"),
            "balance": meta.get("equityNow"),
            "drawdown": None,
            "openCount": None,
            "exposure": None,
            "fees": sum(float(t.get("fees") or 0) for t in trades),
            "funding": sum(float(t.get("funding") or 0) for t in trades),
        }
        label = "Live Ourbit account (history_positions, read-only)"
        alert_book = {"drawdown": 0.0, "equity": open_book.get("equity")}
    else:
        trades = tag_lessons(enrich_quality(normalize_closed_from_paper(book, signals)))
        trades = [t for t in trades if t.get("account") != "live"]
        dq = data_quality(trades, book)
        initial = float(cfg.initial_capital)
        capital_basis = "paper_default"
        open_book = {
            "equity": book.get("equity"),
            "balance": book.get("balance"),
            "drawdown": book.get("drawdown"),
            "openCount": book.get("openCount"),
            "exposure": book.get("exposure"),
            "fees": book.get("fees"),
            "funding": book.get("funding"),
        }
        label = "Paper / simulated fills — not live Ourbit PnL"
        alert_book = book

    overview = core_metrics(trades, initial)
    overview["capitalBasis"] = capital_basis
    rr = rr_analytics(trades, min_sample=min_sample)
    behavior = behavior_analytics(trades, min_sample=min_sample)
    alerts = build_alerts(
        metrics=overview,
        behavior=behavior,
        book=alert_book,
        cfg=cfg,
        extras={"min_sample": float(min_sample)},
    )
    insights = build_insights(trades, overview, rr, behavior, min_sample=min_sample)
    card = scorecard(overview, rr, behavior)

    by_symbol = group_metrics(trades, lambda t: t.get("symbol"), initial, min_sample)
    by_direction = group_metrics(trades, lambda t: t.get("direction"), initial, min_sample)
    by_strategy = group_metrics(trades, lambda t: t.get("strategy") or "UNTAGGED", initial, min_sample)

    return {
        "source": src,
        "label": label,
        "dataQuality": dq,
        "overview": overview,
        "riskReward": rr,
        "behavior": behavior,
        "alerts": alerts,
        "insights": insights,
        "scorecard": card,
        "bySymbol": by_symbol,
        "byDirection": by_direction,
        "byStrategy": by_strategy,
        "openBook": open_book,
        "trades": trades,
        "minSample": min_sample,
        "config": {
            "maxRiskPerTrade": cfg.max_risk_per_trade,
            "maxDrawdown": cfg.max_drawdown,
            "maxDailyLoss": cfg.max_daily_loss,
            "maxLeverageHint": None,
            "initialCapital": initial,
            "capitalBasis": capital_basis,
            "minRiskReward": cfg.min_risk_reward,
        },
    }
