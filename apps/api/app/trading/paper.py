"""Simulated fills only. Never calls Ourbit private order endpoints."""

from __future__ import annotations

import time
from typing import Any

from app.trading.risk import RiskConfig


def empty_book(capital: float | None = None) -> dict[str, Any]:
    cap = capital or 10_000.0
    return {
        "balance": cap,
        "equity": cap,
        "peak": cap,
        "drawdown": 0.0,
        "dailyPnlFrac": 0.0,
        "exposure": 0.0,
        "openCount": 0,
        "bySymbol": {},
        "positions": [],
        "closed": [],
        "fees": 0.0,
        "funding": 0.0,
        "updatedAt": time.time(),
    }


def _mark(pos: dict[str, Any], last: float) -> float:
    if pos["direction"] == "LONG":
        return (last - pos["entry"]) * pos["qty"]
    return (pos["entry"] - last) * pos["qty"]


def _has_position(book: dict[str, Any], signal: dict[str, Any]) -> bool:
    sid = signal.get("id")
    pid = signal.get("positionId")
    for p in book.get("positions") or []:
        if p.get("signalId") == sid or p.get("id") in (sid, pid):
            return True
    return False


def on_signal(
    book: dict[str, Any],
    signal: dict[str, Any],
    last: float,
    cfg: RiskConfig,
    fee: float = 0.0004,
    slip: float = 0.0002,
    now: float | None = None,
    leverage: float = 1.0,
) -> dict[str, Any]:
    """`now` is epoch seconds (replay passes the virtual clock).

    `leverage` only decides how much of the notional has to be affordable as margin; PnL is
    marked to market from cash and position value, so it is never multiplied by leverage.
    """
    st = signal.get("status")
    if st not in ("TRIGGERED", "ACTIVE"):
        return book
    if _has_position(book, signal):
        return book
    ts = time.time() if now is None else float(now)
    try:
        from app.ai.gate import should_block_entry

        if should_block_entry(signal):
            return book
    except Exception:
        pass
    fill = last * (1 + slip) if signal["direction"] == "LONG" else last * (1 - slip)
    qty = float(signal.get("positionSize") or 0)
    notional = qty * fill
    fee_paid = abs(notional) * fee
    lev = max(float(leverage or 1.0), 1.0)
    margin = notional / lev
    if notional <= 0 or margin + fee_paid > book["balance"] * 0.95:
        return book
    book["balance"] -= fee_paid
    if signal["direction"] == "LONG":
        book["balance"] -= notional
    book["fees"] += fee_paid
    pos_id = f"pos_{signal['id']}"
    pos = {
        "id": pos_id,
        "signalId": signal["id"],
        "symbol": signal["symbol"],
        "direction": signal["direction"],
        "qty": qty,
        "qtyInitial": qty,
        "entry": fill,
        "stopLoss": signal["stopLoss"],
        "initialStop": signal.get("stopLoss"),
        "takeProfit": signal.get("takeProfitFinal") or signal["takeProfit"],
        "strategy": signal.get("strategy"),
        "openedAt": ts,
        "notional": notional,
        "margin": margin,
        "leverage": lev,
        "entryFee": fee_paid,
        "feesPaid": fee_paid,
        "tp1Done": False,
        "tp2Done": False,
        "tpFinalDone": False,
        "closed": False,
        "events": [],
        "stopHistory": [],
        "executions": [],
        "maxFavorableR": 0.0,
        "maxAdverseR": 0.0,
        "mfe": 0.0,
        "mae": 0.0,
    }
    book["positions"].append(pos)
    signal["positionId"] = pos_id
    signal["triggerPrice"] = signal.get("triggerPrice") or fill
    if st == "TRIGGERED":
        from app.trading.lifecycle import market_event, transition

        transition(
            signal,
            "ACTIVE",
            reason="position_opened",
            event=market_event(kind="tick", last=fill, ts=ts, event_id=f"fill:{signal['id']}"),
            etype="PositionOpened",
        )
    else:
        signal["status"] = "ACTIVE"
    _refresh(book, {signal["symbol"]: last}, now=ts)
    return book


def mark_book(book: dict[str, Any], marks: dict[str, float], now: float | None = None) -> dict[str, Any]:
    """Mark to market only: no fills, no exits, no lifecycle events."""
    _refresh(book, marks, now=now)
    return book


def on_price(book: dict[str, Any], marks: dict[str, float], fee: float = 0.0004, signals: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    by_sig = {s.get("id"): s for s in (signals or [])}
    if signals:
        from app.trading.lifecycle import apply_position, market_event

        for pos in list(book.get("positions") or []):
            last = marks.get(pos["symbol"])
            if last is None or pos.get("closed"):
                continue
            sig = by_sig.get(pos.get("signalId"))
            if not sig:
                continue
            ev = market_event(kind="tick", last=float(last), event_id=f"px:{pos.get('id')}:{last}")
            apply_position(sig, pos, ev, None, book=book, fee=fee)
        _refresh(book, marks)
        return book
    still: list[dict[str, Any]] = []
    for pos in book["positions"]:
        last = marks.get(pos["symbol"])
        if last is None:
            still.append(pos)
            continue
        hit_sl = last <= pos["stopLoss"] if pos["direction"] == "LONG" else last >= pos["stopLoss"]
        hit_tp = last >= pos["takeProfit"] if pos["direction"] == "LONG" else last <= pos["takeProfit"]
        if hit_sl or hit_tp:
            px = pos["stopLoss"] if hit_sl else pos["takeProfit"]
            pnl = _mark({**pos, "entry": pos["entry"]}, px)
            fee_paid = abs(px * pos["qty"]) * fee
            if pos["direction"] == "LONG":
                book["balance"] += px * pos["qty"] - fee_paid
            else:
                book["balance"] += pnl - fee_paid
            book["fees"] += fee_paid
            book["closed"].append({**pos, "exit": px, "pnl": pnl - fee_paid, "reason": "stop_loss" if hit_sl else "take_profit"})
        else:
            still.append(pos)
    book["positions"] = still
    _refresh(book, marks)
    return book


def _refresh(book: dict[str, Any], marks: dict[str, float], now: float | None = None) -> None:
    exp = 0.0
    by: dict[str, float] = {}
    long_mtm = 0.0
    short_mtm = 0.0
    for pos in book["positions"]:
        last = marks.get(pos["symbol"], pos["entry"])
        if pos["direction"] == "LONG":
            long_mtm += pos["qty"] * last
        else:
            short_mtm += _mark(pos, last)
        notion = abs(pos["qty"] * last)
        exp += notion
        by[pos["symbol"]] = by.get(pos["symbol"], 0) + notion
    book["equity"] = book["balance"] + long_mtm + short_mtm
    book["peak"] = max(float(book.get("peak") or book["equity"]), book["equity"])
    book["drawdown"] = (book["peak"] - book["equity"]) / book["peak"] if book["peak"] else 0
    book["exposure"] = exp / book["equity"] if book["equity"] else 0
    book["openCount"] = len(book["positions"])
    book["bySymbol"] = {k: v / book["equity"] if book["equity"] else 0 for k, v in by.items()}
    book["usedMargin"] = sum(float(p.get("margin") or abs(p["qty"] * p["entry"])) for p in book["positions"])
    book["updatedAt"] = time.time() if now is None else float(now)
