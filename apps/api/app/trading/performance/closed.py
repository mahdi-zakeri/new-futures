"""Exchange-agnostic closed-trade normalization from paper book + signal outcomes."""

from __future__ import annotations

from typing import Any


def _f(x: Any, default: float | None = None) -> float | None:
    if x is None:
        return default
    try:
        v = float(x)
        return v if v == v else default  # NaN check
    except (TypeError, ValueError):
        return default


def normalize_closed_from_paper(book: dict[str, Any] | None, signals: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Build ClosedTrade-shaped dicts from STORE.paper.closed (+ optional signal enrichment).

    Does not invent fills. Missing fields → null with status notes.
    """
    book = book or {}
    closed = list(book.get("closed") or [])
    by_sig = {str(s.get("id")): s for s in (signals or []) if s.get("id")}
    out: list[dict[str, Any]] = []
    for i, raw in enumerate(closed):
        if not isinstance(raw, dict):
            continue
        sid = str(raw.get("signalId") or "")
        sig = by_sig.get(sid) or {}
        outc = sig.get("outcome") or {}
        entry = _f(raw.get("entry"))
        exit_px = _f(raw.get("exit") or raw.get("exitPrice") or raw.get("closePrice"))
        stop = _f(raw.get("stopLoss") or raw.get("initialStop") or sig.get("stopLoss"))
        tp = _f(raw.get("takeProfit") or sig.get("takeProfitFinal") or sig.get("takeProfit"))
        qty = _f(raw.get("qty") or raw.get("qtyInitial"), 0.0) or 0.0
        direction = str(raw.get("direction") or sig.get("direction") or "LONG").upper()
        opened = _f(raw.get("openedAt") or raw.get("opened_at"))
        closed_at = _f(raw.get("closedAt") or raw.get("closed_at") or raw.get("updatedAt"))
        fees = _f(raw.get("feesPaid") or raw.get("fees"), 0.0) or 0.0
        funding = _f(raw.get("funding"), 0.0) or 0.0
        gross = _f(raw.get("realizedPnl") or raw.get("pnl") or raw.get("grossPnl"))
        if gross is None and entry is not None and exit_px is not None and qty:
            if direction == "LONG":
                gross = (exit_px - entry) * qty
            else:
                gross = (entry - exit_px) * qty
        net = _f(raw.get("netPnl"))
        if net is None and gross is not None:
            net = gross - fees - funding

        risk_dist = None
        if entry is not None and stop is not None:
            risk_dist = abs(entry - stop)
        planned_rr = _f(raw.get("plannedRr") or raw.get("riskReward") or sig.get("riskReward"))
        if planned_rr is None and risk_dist and tp is not None and entry is not None:
            reward = abs(tp - entry)
            planned_rr = reward / risk_dist if risk_dist > 0 else None

        realized_r = _f(raw.get("finalR") or raw.get("realizedR") or outc.get("finalR"))
        if realized_r is None and risk_dist and risk_dist > 0 and entry is not None and exit_px is not None:
            if direction == "LONG":
                realized_r = (exit_px - entry) / risk_dist
            else:
                realized_r = (entry - exit_px) / risk_dist

        mfe_r = _f(raw.get("maxFavorableR") or outc.get("maxFavorableR"))
        mae_r = _f(raw.get("maxAdverseR") or outc.get("maxAdverseR"))
        mfe = _f(raw.get("mfe"))
        mae = _f(raw.get("mae"))
        capture = None
        if mfe_r is not None and mfe_r > 1e-9 and realized_r is not None and realized_r > 0:
            capture = realized_r / mfe_r

        duration_s = None
        if opened is not None and closed_at is not None and closed_at >= opened:
            # openedAt may be epoch seconds
            duration_s = closed_at - opened
            if duration_s > 1e11:  # ms mistaken
                duration_s = duration_s / 1000.0

        initial_capital = _f(book.get("initialCapital"), 10_000.0) or 10_000.0
        risk_cash = (risk_dist * qty) if risk_dist is not None else None
        risk_pct = (risk_cash / initial_capital) if risk_cash is not None and initial_capital > 0 else None

        win = None
        if net is not None:
            win = net > 0
        elif realized_r is not None:
            win = realized_r > 0
        label = outc.get("label") or ("WIN" if win else "LOSS" if win is False else "FLAT")

        out.append(
            {
                "id": str(raw.get("id") or f"closed_{i}"),
                "exchange": "paper",
                "account": "paper",
                "signalId": sid or None,
                "symbol": str(raw.get("symbol") or sig.get("symbol") or "?"),
                "direction": direction,
                "strategy": raw.get("strategy") or sig.get("strategy"),
                "setup": raw.get("setup") or sig.get("setup"),
                "sessions": list(sig.get("sessions") or raw.get("sessions") or []),
                "entryTime": opened,
                "exitTime": closed_at,
                "entryPrice": entry,
                "exitPrice": exit_px,
                "quantity": qty,
                "leverage": _f(raw.get("leverage"), 1.0) or 1.0,
                "margin": _f(raw.get("margin")),
                "stopLoss": stop,
                "takeProfit": tp,
                "stopDistance": risk_dist,
                "plannedRr": planned_rr,
                "grossPnl": gross,
                "fees": fees,
                "funding": funding,
                "netPnl": net,
                "realizedR": realized_r,
                "maxFavorableR": mfe_r,
                "maxAdverseR": mae_r,
                "mfe": mfe,
                "mae": mae,
                "givebackR": _f(raw.get("givebackR") or outc.get("givebackR")),
                "exitEfficiency": capture if capture is not None else _f(raw.get("exitEfficiency")),
                "durationSec": duration_s,
                "riskCash": risk_cash,
                "riskPct": risk_pct,
                "exitReason": raw.get("exitReason") or outc.get("exitReason"),
                "label": label,
                "win": win,
                "notional": _f(raw.get("notional")),
            }
        )
    # chronological
    out.sort(key=lambda t: float(t.get("exitTime") or t.get("entryTime") or 0))
    return out


def data_quality(trades: list[dict[str, Any]], book: dict[str, Any] | None) -> dict[str, Any]:
    n = len(trades)
    missing_exit = sum(1 for t in trades if t.get("exitPrice") is None)
    missing_stop = sum(1 for t in trades if t.get("stopLoss") is None)
    missing_r = sum(1 for t in trades if t.get("realizedR") is None)
    missing_pnl = sum(1 for t in trades if t.get("netPnl") is None)
    complete = n - max(missing_exit, missing_pnl)
    conf = "HIGH" if n >= 30 and missing_pnl == 0 else "MEDIUM" if n >= 10 else "LOW" if n > 0 else "NONE"
    return {
        "source": "paper",
        "closedCount": n,
        "openCount": (book or {}).get("openCount"),
        "missingExitPrice": missing_exit,
        "missingStop": missing_stop,
        "missingRealizedR": missing_r,
        "missingNetPnl": missing_pnl,
        "completeness": (complete / n) if n else 0.0,
        "confidence": conf,
        "lastBookUpdate": (book or {}).get("updatedAt"),
        "note": "Metrics use simulated paper fills only. Live Ourbit execution is denied; exchange PnL is not reconstructed here.",
    }
