"""Drive lifecycle on the in-memory store. Same function for live and paper."""

from __future__ import annotations

import time
from typing import Any

from app.trading.lifecycle import (
    ACTIVE,
    CREATED,
    IN_TRADE,
    INVALIDATED,
    TRIGGERED,
    apply_position,
    apply_signal,
    attach_lifecycle,
    mark_counterfactual,
    market_event,
)
from app.trading.lifecycle_policy import LifecyclePolicy
from app.trading.paper import on_signal
from app.trading.risk import RiskConfig


def _notify(store: Any, typ: str, message: str, extra: dict[str, Any] | None = None) -> None:
    row = {"ts": time.time(), "type": typ, "message": message, **(extra or {})}
    notes = store.notifications
    notes.insert(0, row)
    del notes[100:]


def advance_store(
    store: Any,
    marks: dict[str, float],
    data_age_s: float | None,
    policy: LifecyclePolicy | None = None,
    risk: RiskConfig | None = None,
    sequence: int | None = None,
    fee: float = 0.0004,
) -> list[str]:
    policy = policy or LifecyclePolicy()
    risk = risk or RiskConfig()
    emitted: list[str] = []
    now = time.time()
    snaps: dict[str, Any] = {}
    try:
        from app.trading.pipeline import build_snapshot, klines_map

        wanted = {s.get("symbol") for s in store.signals if s.get("status") not in ("CLOSED", "EXPIRED", "CANCELLED")}
        for sym in wanted:
            if not sym:
                continue
            intel = next((r for r in store.intel if r.get("symbol") == sym), None)
            intel = next((r for r in store.intel if r.get("symbol") == sym), None)
            snap = build_snapshot(
                sym,
                klines_map(store.klines.get(sym) or {}),
                intel,
                store.depths.get(sym),
                int(now * 1000),
                deals=store.deals.get(sym),
                oi_prev=store.flow_oi_prev.get(sym),
            )
            if snap:
                snaps[sym] = snap
    except Exception:
        snaps = {}

    by_pos = {p.get("signalId") or p.get("id"): p for p in store.paper.get("positions") or []}
    for sig in list(store.signals):
        attach_lifecycle(sig, policy)
        last = marks.get(str(sig.get("symbol") or ""))
        if last is None:
            last = sig.get("triggerPrice") or sig.get("entry")
        if last is None:
            continue
        last_f = float(last)
        hi = last_f
        lo = last_f
        snap = snaps.get(sig.get("symbol"))
        if snap:
            v = snap.get("values") or {}
            hi = float(v.get("high") or last_f)
            lo = float(v.get("low") or last_f)
        ev = market_event(
            kind="tick",
            last=last_f,
            high=hi,
            low=lo,
            ts=now,
            sequence=sequence,
            data_age_s=data_age_s,
            event_id=f"tick:{sig.get('symbol')}:{sequence or int(now * 1000)}",
        )
        kinds = apply_signal(sig, ev, snap, policy)
        emitted.extend(kinds)
        invalidated = "SignalInvalidated" in kinds
        expired = "SignalExpired" in kinds
        if sig.get("status") == TRIGGERED and (sig.get("id") not in by_pos) and not any(
            p.get("signalId") == sig.get("id") for p in store.paper.get("positions") or []
        ):
            on_signal(store.paper, sig, last_f, risk, fee=fee)
            if sig.get("status") == ACTIVE:
                _notify(store, "SIGNAL_TRIGGERED", f"{sig.get('symbol')} {sig.get('direction')}", {"id": sig.get("id")})
        pos = next((p for p in store.paper.get("positions") or [] if p.get("signalId") == sig.get("id") or p.get("id") == sig.get("positionId")), None)
        pos_kinds: list[str] = []
        if pos:
            pos_kinds = apply_position(sig, pos, ev, snap, policy, book=store.paper, fee=fee)
            emitted.extend(pos_kinds)
        if sig.get("status") == INVALIDATED:
            mark_counterfactual(sig, hi, lo)
        if invalidated:
            _notify(store, "SIGNAL_INVALIDATED", f"{sig.get('symbol')} {sig.get('statusReason')}", {"id": sig.get("id")})
        if sig.get("dataStale") and not sig.get("staleAlerted"):
            sig["staleAlerted"] = True
            _notify(store, "DATA_STALE", f"{sig.get('symbol')} stale market data", {"id": sig.get("id")})
        if expired:
            _notify(store, "SIGNAL_EXPIRED", f"{sig.get('symbol')} expired", {"id": sig.get("id")})
        if "SLReached" in pos_kinds:
            _notify(store, "POSITION_EXIT", f"{sig.get('symbol')} SL", {"id": sig.get("id")})
        if "TPReached" in pos_kinds:
            label = "TP1_HIT" if sig.get("status") == "TP1_HIT" else "TP2_HIT" if sig.get("status") == "TP2_HIT" else "POSITION_EXIT"
            _notify(store, label, f"{sig.get('symbol')} TP", {"id": sig.get("id")})
        if pos and not pos.get("closed"):
            stop = float(pos.get("stopLoss") or 0)
            tp = float(sig.get("takeProfit1") or sig.get("takeProfit") or 0)
            if stop and last_f and abs(last_f - stop) / last_f < 0.0015 and not pos.get("slApproachAlerted"):
                pos["slApproachAlerted"] = True
                _notify(store, "SL_APPROACHING", f"{sig.get('symbol')} near SL", {"id": sig.get("id")})
            if tp and last_f and abs(last_f - tp) / last_f < 0.0015 and not pos.get("tpApproachAlerted"):
                pos["tpApproachAlerted"] = True
                _notify(store, "TP_APPROACHING", f"{sig.get('symbol')} near TP", {"id": sig.get("id")})

    from app.trading.paper import _refresh

    _refresh(store.paper, marks)
    return emitted


def arm_signal(sig: dict[str, Any], snap: dict[str, Any], policy: LifecyclePolicy | None = None) -> dict[str, Any]:
    if sig.get("status") != CREATED:
        return sig
    v = snap.get("values") or {}
    last = float(v.get("close") or sig.get("entry") or 0)
    ev = market_event(
        kind="candle",
        last=last,
        high=float(v.get("high") or last),
        low=float(v.get("low") or last),
        ts=float(sig.get("createdAt") or time.time()),
        data_age_s=None,
        event_id=f"create:{sig.get('id')}",
    )
    apply_signal(sig, ev, snap, policy or LifecyclePolicy())
    return sig
