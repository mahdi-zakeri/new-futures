"""Signal lifecycle state machine. Does not generate signals. No AI/ML."""

from __future__ import annotations

import time
from typing import Any

from app.trading.lifecycle_hits import (
    entry_hit,
    only_risk_reducing_stop,
    r_multiple,
    resolve_bar_exit,
    trailing_stop,
)
from app.trading.lifecycle_outcomes import finalize_outcome, update_excursions
from app.trading.lifecycle_policy import LifecyclePolicy, policy_from_dict
from app.trading.lifecycle_validate import evaluate_rules
from app.trading.versions import LIFECYCLE_VERSION

CREATED = "CREATED"
VALIDATING = "VALIDATING"
VALID = "VALID"
VALID_WITH_WARNING = "VALID_WITH_WARNING"
WAITING_ENTRY = "WAITING_ENTRY"
TRIGGERED = "TRIGGERED"
ACTIVE = "ACTIVE"
TP1_HIT = "TP1_HIT"
TP2_HIT = "TP2_HIT"
TP_FINAL_HIT = "TP_FINAL_HIT"
SL_HIT = "SL_HIT"
AMBIGUOUS_EXIT = "AMBIGUOUS_EXIT"
EXPIRED = "EXPIRED"
INVALIDATED = "INVALIDATED"
CANCELLED = "CANCELLED"
FAILED = "FAILED"
CLOSED = "CLOSED"
CANDIDATE = "CANDIDATE"

TERMINAL = frozenset(
    {
        TP_FINAL_HIT,
        SL_HIT,
        AMBIGUOUS_EXIT,
        EXPIRED,
        INVALIDATED,
        CANCELLED,
        FAILED,
        CLOSED,
    }
)
PRE_FILL = frozenset({CREATED, VALIDATING, VALID, VALID_WITH_WARNING, WAITING_ENTRY, CANDIDATE})
IN_TRADE = frozenset({TRIGGERED, ACTIVE, TP1_HIT, TP2_HIT})
LIVE_UI = frozenset(PRE_FILL | IN_TRADE)
PROTECTED_MERGE = frozenset(IN_TRADE | {WAITING_ENTRY, VALID, VALID_WITH_WARNING, CLOSED, FAILED, SL_HIT, TP_FINAL_HIT, AMBIGUOUS_EXIT})
DUP_BLOCK = frozenset(LIVE_UI)

ALLOWED: dict[str, frozenset[str]] = {
    CREATED: frozenset({VALIDATING, EXPIRED, INVALIDATED, CANCELLED}),
    VALIDATING: frozenset({VALID, VALID_WITH_WARNING, INVALIDATED, EXPIRED, CANCELLED}),
    VALID: frozenset({WAITING_ENTRY, VALID_WITH_WARNING, INVALIDATED, EXPIRED, CANCELLED}),
    VALID_WITH_WARNING: frozenset({WAITING_ENTRY, VALID, INVALIDATED, EXPIRED, CANCELLED}),
    WAITING_ENTRY: frozenset({TRIGGERED, INVALIDATED, EXPIRED, CANCELLED}),
    TRIGGERED: frozenset({ACTIVE, FAILED, SL_HIT, CANCELLED, TP1_HIT, TP2_HIT, TP_FINAL_HIT, AMBIGUOUS_EXIT}),
    ACTIVE: frozenset({TP1_HIT, TP2_HIT, TP_FINAL_HIT, SL_HIT, CLOSED, FAILED, AMBIGUOUS_EXIT}),
    TP1_HIT: frozenset({TP2_HIT, TP_FINAL_HIT, SL_HIT, CLOSED, FAILED, AMBIGUOUS_EXIT}),
    TP2_HIT: frozenset({TP_FINAL_HIT, SL_HIT, CLOSED, FAILED, AMBIGUOUS_EXIT}),
    AMBIGUOUS_EXIT: frozenset({CLOSED, FAILED}),
}


def is_live(status: str | None) -> bool:
    return status in LIVE_UI


def market_event(
    *,
    kind: str,
    last: float,
    ts: float | None = None,
    high: float | None = None,
    low: float | None = None,
    sequence: int | None = None,
    data_age_s: float | None = None,
    event_id: str | None = None,
    bid: float | None = None,
    ask: float | None = None,
    lower_bars: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    now = ts if ts is not None else time.time()
    px = float(last)
    eid = event_id or f"{kind}:{int(now * 1000)}:{px}"
    return {
        "kind": kind,
        "ts": now,
        "tsMs": int(now * 1000),
        "sequence": sequence,
        "last": px,
        "high": float(high if high is not None else px),
        "low": float(low if low is not None else px),
        "eventId": eid,
        "dataAgeS": data_age_s,
        "bid": bid,
        "ask": ask,
        "processedAt": time.time(),
        "lowerBars": lower_bars,
    }


def attach_lifecycle(signal: dict[str, Any], policy: LifecyclePolicy | None = None, now: float | None = None) -> dict[str, Any]:
    policy = policy or LifecyclePolicy()
    now = now if now is not None else float(signal.get("createdAt") or time.time())
    entry = float(signal.get("entry") or 0)
    tp = float(signal.get("takeProfit") or entry)
    direction = signal.get("direction") or "LONG"
    sign = 1.0 if direction == "LONG" else -1.0
    dist = abs(tp - entry)
    signal.setdefault("takeProfit1", entry + sign * dist * policy.tp1_fraction)
    signal.setdefault("takeProfit2", entry + sign * dist * policy.tp2_fraction)
    signal.setdefault("takeProfitFinal", tp)
    signal.setdefault("entryMode", policy.entry_mode)
    signal.setdefault("expiresAt", float(signal.get("createdAt") or now) + policy.signal_max_age_s)
    signal.setdefault("lifecycleVersion", policy.version or LIFECYCLE_VERSION)
    signal.setdefault("events", [])
    signal.setdefault("validations", [])
    signal.setdefault("seenEventIds", [])
    signal.setdefault("initialRuleScore", signal.get("confidenceScore"))
    signal.setdefault("currentRuleScore", signal.get("confidenceScore"))
    signal.setdefault("validationScoreKind", "RULE_VALIDATION_SCORE")
    signal.setdefault("warnings", list(signal.get("warnings") or []))
    signal.setdefault("tp1Done", False)
    signal.setdefault("tp2Done", False)
    signal.setdefault("tpFinalDone", False)
    signal.setdefault("dataStale", False)
    return signal


def _eid(signal_id: str, etype: str, ts: float, extra: str = "") -> str:
    return f"{signal_id}:{etype}:{int(ts * 1000)}:{extra}"


def _remember(signal: dict[str, Any], event_id: str) -> bool:
    seen = signal.setdefault("seenEventIds", [])
    if event_id in seen:
        return False
    seen.append(event_id)
    if len(seen) > 400:
        del seen[:200]
    return True


def append_event(signal: dict[str, Any], row: dict[str, Any]) -> None:
    evs = signal.setdefault("events", [])
    evs.append(row)
    if len(evs) > 250:
        del evs[:50]


def transition(
    signal: dict[str, Any],
    to_state: str,
    *,
    reason: str,
    event: dict[str, Any],
    etype: str,
    extra: str = "",
) -> bool:
    cur = str(signal.get("status") or CREATED)
    if cur == to_state:
        return False
    allowed = ALLOWED.get(cur)
    if allowed is not None and to_state not in allowed:
        append_event(
            signal,
            {
                "eventId": _eid(str(signal.get("id")), "IgnoredIllegalTransition", event.get("ts") or time.time(), f"{cur}-{to_state}"),
                "type": "IgnoredIllegalTransition",
                "ts": event.get("ts"),
                "fromState": cur,
                "toState": to_state,
                "reason": reason,
                "lifecycleVersion": signal.get("lifecycleVersion"),
            },
        )
        return False
    eid = _eid(str(signal.get("id")), etype, float(event.get("ts") or time.time()), extra or to_state)
    if not _remember(signal, eid):
        return False
    row = {
        "eventId": eid,
        "type": etype,
        "ts": event.get("ts"),
        "tsMs": event.get("tsMs"),
        "sequence": event.get("sequence"),
        "processedAt": event.get("processedAt") or time.time(),
        "signalId": signal.get("id"),
        "positionId": signal.get("positionId"),
        "fromState": cur,
        "toState": to_state,
        "reason": reason,
        "price": event.get("last"),
        "lifecycleVersion": signal.get("lifecycleVersion"),
    }
    signal["status"] = to_state
    signal["statusReason"] = reason
    signal["statusAt"] = event.get("ts")
    append_event(signal, row)
    return True


def _ohlc(event: dict[str, Any], policy: LifecyclePolicy) -> tuple[float, float, float]:
    last = float(event["last"])
    if policy.hit_mode == "TICK_MODE":
        return last, last, last
    return float(event.get("high") or last), float(event.get("low") or last), last


def _tp_pairs(signal: dict[str, Any], position: dict[str, Any] | None) -> list[tuple[str, float]]:
    pos = position or signal
    pairs: list[tuple[str, float]] = []
    if not pos.get("tp1Done") and signal.get("takeProfit1") is not None:
        pairs.append(("tp1", float(signal["takeProfit1"])))
    if not pos.get("tp2Done") and signal.get("takeProfit2") is not None:
        pairs.append(("tp2", float(signal["takeProfit2"])))
    final = signal.get("takeProfitFinal", signal.get("takeProfit"))
    if final is not None and not pos.get("tpFinalDone"):
        pairs.append(("tp_final", float(final)))
    return pairs


def apply_signal(
    signal: dict[str, Any],
    event: dict[str, Any],
    snap: dict[str, Any] | None = None,
    policy: LifecyclePolicy | None = None,
    position: dict[str, Any] | None = None,
) -> list[str]:
    """Advance a signal on one market event. Returns event types emitted."""
    policy = policy_from_dict(signal.get("lifecyclePolicy"), policy or LifecyclePolicy())
    attach_lifecycle(signal, policy, event.get("ts"))
    emitted: list[str] = []
    mid = str(event.get("eventId") or "")
    if mid and not _remember(signal, f"mkt:{mid}"):
        return emitted
    status = str(signal.get("status") or CREATED)
    if status in TERMINAL:
        return emitted
    last_ts = signal.get("lastMarketTs")
    ts = float(event.get("ts") or time.time())
    if last_ts is not None and ts < float(last_ts) - policy.event_skew_s:
        append_event(
            signal,
            {
                "eventId": _eid(str(signal.get("id")), "OutOfOrderIgnored", ts, mid),
                "type": "OutOfOrderIgnored",
                "ts": ts,
                "reason": "event_ts_before_last_market",
                "fromState": status,
                "toState": status,
            },
        )
        return emitted
    signal["lastMarketTs"] = ts if last_ts is None else max(float(last_ts), ts)
    high, low, last = _ohlc(event, policy)
    now = ts

    if status in PRE_FILL and now >= float(signal.get("expiresAt") or now + 1):
        if transition(signal, EXPIRED, reason="TIME_EXPIRATION", event=event, etype="SignalExpired"):
            emitted.append("SignalExpired")
            finalize_outcome(signal, None, None, "TIME_EXPIRATION")
        return emitted

    if status == CREATED:
        if transition(signal, VALIDATING, reason="validation_cycle", event=event, etype="SignalCreated"):
            emitted.append("SignalCreated")
        status = str(signal.get("status"))

    due = status == VALIDATING or event.get("kind") == "candle" or (
        now - float(signal.get("lastValidationTs") or 0) >= policy.validation_interval_s
    )
    if status in PRE_FILL and due:
        if not policy.validation_enabled and status == VALIDATING:
            if transition(signal, VALID, reason="validation_disabled", event=event, etype="SignalValidated"):
                emitted.append("SignalValidated")
            status = str(signal.get("status"))
        elif policy.validation_enabled:
            vr = evaluate_rules(signal, snap, last, now, policy, event.get("dataAgeS"))
            if vr.get("stale"):
                signal["dataStale"] = True
            else:
                signal["dataStale"] = False
                signal["lastValidationTs"] = now
                signal["currentRuleScore"] = vr.get("ruleScore")
                signal["warnings"] = vr.get("warnings") or []
                if vr.get("snapshot"):
                    vals = signal.setdefault("validations", [])
                    vals.append(vr["snapshot"])
                    if len(vals) > 80:
                        del vals[:20]
                res = vr.get("result")
                if res == EXPIRED:
                    if transition(signal, EXPIRED, reason="TIME_EXPIRATION", event=event, etype="SignalExpired"):
                        emitted.append("SignalExpired")
                        finalize_outcome(signal, None, None, "TIME_EXPIRATION")
                    return emitted
                if res == INVALIDATED:
                    why = ",".join(vr.get("hardFailed") or ["score_threshold"])
                    if transition(signal, INVALIDATED, reason=why, event=event, etype="SignalInvalidated", extra=why):
                        emitted.append("SignalInvalidated")
                        finalize_outcome(signal, None, None, why)
                    return emitted
                target = VALID_WITH_WARNING if res == VALID_WITH_WARNING else VALID
                if status == VALIDATING:
                    if transition(signal, target, reason=res, event=event, etype="SignalValidated"):
                        emitted.append("SignalValidated")
                elif status in (VALID, VALID_WITH_WARNING) and target != status:
                    transition(signal, target, reason=res, event=event, etype="SignalValidated")
                status = str(signal.get("status"))

    if status in (VALID, VALID_WITH_WARNING):
        if transition(signal, WAITING_ENTRY, reason="armed", event=event, etype="SignalValidated", extra="arm"):
            emitted.append("WAITING_ENTRY")
        status = str(signal.get("status"))

    if status == WAITING_ENTRY:
        hit = entry_hit(
            str(signal.get("direction") or "LONG"),
            mode=str(signal.get("entryMode") or policy.entry_mode),
            high=high,
            low=low,
            last=last,
            entry=float(signal.get("entry") or 0),
            entry_low=signal.get("entryLow"),
            entry_high=signal.get("entryHigh"),
            tolerance=policy.entry_tolerance,
        )
        if hit:
            try:
                from app.ai.gate import should_block_entry

                if should_block_entry(signal):
                    append_event(
                        signal,
                        {
                            "eventId": _eid(str(signal.get("id")), "AiConflictHold", now, mid),
                            "type": "AiConflictHold",
                            "ts": now,
                            "reason": "ai_conflict_blocks_new_entries",
                            "fromState": WAITING_ENTRY,
                            "toState": WAITING_ENTRY,
                        },
                    )
                    return emitted
            except Exception:
                pass
            expected = float(signal.get("entry") or last)
            signal["expectedEntry"] = expected
            signal["triggerPrice"] = last
            signal["triggerTime"] = now
            signal["entrySlippagePct"] = ((last - expected) / expected) if expected else 0.0
            if signal.get("direction") == "SHORT":
                signal["entrySlippagePct"] = ((expected - last) / expected) if expected else 0.0
            created = float(signal.get("createdAt") or now)
            signal["latencyMs"] = (now - created) * 1000.0
            slip = abs(float(signal.get("entrySlippagePct") or 0))
            signal["entryQualityScore"] = max(0.0, 100.0 - slip * 20_000)
            signal["poorEntry"] = signal["entryQualityScore"] < 50
            if transition(signal, TRIGGERED, reason="entry_hit", event=event, etype="EntryTriggered"):
                emitted.append("EntryTriggered")
    return emitted


def _tp_rung_lock_px(signal: dict[str, Any], position: dict[str, Any], name: str) -> float:
    """Stop lock after a TP: TP1 → entry, TP2 → TP1, TP final → TP2."""
    entry = float(position.get("entry") or signal.get("entry") or 0)
    if name == "tp1":
        return entry
    if name == "tp2":
        return float(signal.get("takeProfit1") or entry)
    return float(signal.get("takeProfit2") or signal.get("takeProfit1") or entry)


def _lock_stop_on_tp(
    signal: dict[str, Any],
    position: dict[str, Any],
    name: str,
    event: dict[str, Any],
) -> None:
    direction = str(position.get("direction") or signal.get("direction") or "LONG")
    cand = only_risk_reducing_stop(direction, float(position["stopLoss"]), _tp_rung_lock_px(signal, position, name))
    _move_stop(position, signal, cand, f"LOCK_{name.upper()}", event)


def _move_stop(position: dict[str, Any], signal: dict[str, Any], new_stop: float, reason: str, event: dict[str, Any]) -> None:
    cur = float(position["stopLoss"])
    direction = str(position.get("direction") or signal.get("direction"))
    if direction == "LONG" and new_stop <= cur:
        return
    if direction == "SHORT" and new_stop >= cur:
        return
    hist = position.setdefault("stopHistory", [])
    hist.append({"ts": event.get("ts"), "from": cur, "to": new_stop, "reason": reason, "price": event.get("last")})
    position["stopLoss"] = new_stop
    signal["stopLoss"] = new_stop
    append_event(
        signal,
        {
            "eventId": _eid(str(signal.get("id")), "StopMoved", float(event.get("ts") or 0), reason),
            "type": "StopMoved",
            "ts": event.get("ts"),
            "reason": reason,
            "price": new_stop,
            "fromState": signal.get("status"),
            "toState": signal.get("status"),
        },
    )


def _trail_tf_key(tf: str) -> str:
    """Map display / Ourbit interval names onto analyze_timeframes() keys (OURBIT_TO_TF)."""
    aliases = {
        "24h": "1d",
        "1d": "1d",
        "Day1": "1d",
        "4h": "4h",
        "Hour4": "4h",
        "1h": "1h",
        "Min60": "1h",
        "15m": "15m",
        "Min15": "15m",
        "5m": "5m",
        "Min5": "5m",
        "30m": "30m",
        "Min30": "30m",
        "1m": "1m",
        "Min1": "1m",
    }
    return aliases.get(tf, tf)


def _atr_from_timeframe(snap: dict[str, Any] | None, tf: str) -> float:
    """ATR already computed on this tick by analyze_timeframes → perTimeframeValues. No fetch."""
    pack = (((snap or {}).get("mtf") or {}).get("perTimeframeValues") or {}).get(_trail_tf_key(tf)) or {}
    raw = pack.get("ATR")
    try:
        v = float(raw) if raw is not None else 0.0
    except (TypeError, ValueError):
        return 0.0
    return v if v > 0 else 0.0


def apply_position(
    signal: dict[str, Any],
    position: dict[str, Any],
    event: dict[str, Any],
    snap: dict[str, Any] | None = None,
    policy: LifecyclePolicy | None = None,
    book: dict[str, Any] | None = None,
    fee: float = 0.0004,
) -> list[str]:
    policy = policy_from_dict(signal.get("lifecyclePolicy"), policy or LifecyclePolicy())
    emitted: list[str] = []
    if not position or position.get("closed"):
        return emitted
    if str(signal.get("status")) not in IN_TRADE:
        return emitted
    ts = float(event.get("ts") or time.time())
    high, low, last = _ohlc(event, policy)
    direction = str(position.get("direction") or signal.get("direction") or "LONG")
    update_excursions(position, direction=direction, high=high, low=low, ts=ts)
    mae_r = float(position.get("maxAdverseR") or 0)
    if policy.max_mae_R is not None and mae_r <= -abs(policy.max_mae_R):
        _close(signal, position, last, FAILED, "MAE_LIMIT", event, book, fee)
        emitted.append("PositionClosed")
        return emitted
    opened = float(position.get("openedAt") or ts)
    if policy.maximum_time_in_trade_s and (ts - opened) >= policy.maximum_time_in_trade_s:
        _close(signal, position, last, CLOSED, "TIME_EXPIRATION", event, book, fee)
        emitted.append("PositionClosed")
        return emitted

    resolved = resolve_bar_exit(
        direction,
        high,
        low,
        last,
        stop=float(position["stopLoss"]),
        tps=_tp_pairs(signal, position),
        sl_tol=policy.sl_tolerance,
        tp_tol=policy.tp_tolerance,
        ambiguity_policy=policy.ambiguity_policy,
        lower_bars=event.get("lowerBars"),
        gap_fill_mode=policy.gap_fill_mode,
    )
    if resolved.get("ambiguous"):
        px = float(resolved.get("fillPrice") or position["stopLoss"])
        _close(signal, position, px, AMBIGUOUS_EXIT, "AMBIGUOUS_EXIT", event, book, fee)
        emitted.append("AmbiguousExit")
        return emitted
    if resolved.get("sl"):
        px = float(resolved.get("fillPrice") or position["stopLoss"])
        _close(signal, position, px, SL_HIT, "STOP_LOSS", event, book, fee)
        emitted.append("SLReached")
        return emitted
    for name in resolved.get("tps") or []:
        if name == "tp1" and not position.get("tp1Done"):
            _partial(signal, position, "tp1", float(signal["takeProfit1"]), policy.tp1_close_pct, event, book, fee, TP1_HIT)
            if policy.lock_stop_on_tp and not position.get("closed"):
                _lock_stop_on_tp(signal, position, "tp1", event)
            emitted.append("TPReached")
        elif name == "tp2" and not position.get("tp2Done"):
            _partial(signal, position, "tp2", float(signal["takeProfit2"]), policy.tp2_close_pct, event, book, fee, TP2_HIT)
            if policy.lock_stop_on_tp and not position.get("closed"):
                _lock_stop_on_tp(signal, position, "tp2", event)
            emitted.append("TPReached")
        elif name == "tp_final" and not position.get("tpFinalDone"):
            if policy.tp_final_action == "close":
                _close(signal, position, float(signal.get("takeProfitFinal") or signal["takeProfit"]), TP_FINAL_HIT, "TAKE_PROFIT", event, book, fee)
                emitted.append("TPReached")
                return emitted
            position["tpFinalDone"] = True
            signal["tpFinalDone"] = True
            if policy.lock_stop_on_tp:
                _lock_stop_on_tp(signal, position, "tp_final", event)
            emitted.append("TPReached")
        if position.get("closed"):
            return emitted

    if event.get("dataAgeS") is not None and float(event["dataAgeS"]) > policy.max_data_age_s:
        signal["dataStale"] = True
        return emitted

    stop0 = float(position.get("initialStop") or position["stopLoss"])
    r_now = r_multiple(direction, float(position["entry"]), stop0, last)
    if r_now >= policy.break_even_R:
        buf = float(position["entry"]) * policy.break_even_buffer_pct
        be = float(position["entry"]) + (buf if direction == "LONG" else -buf)
        _move_stop(position, signal, be, "BREAK_EVEN", event)
    trail_ready = r_now >= policy.trail_after_R or bool(position.get("tp1Done") or position.get("tpFinalDone"))
    if trail_ready and policy.trail_kind not in ("none", "", None):
        atr = float(((snap or {}).get("values") or {}).get("ATR") or (signal.get("featuresAtSignal") or {}).get("ATR") or 0)
        if policy.trail_atr_timeframe:
            atr = _atr_from_timeframe(snap, str(policy.trail_atr_timeframe))
        if direction == "LONG":
            extreme_px = float(position["entry"]) + float(position.get("mfe") or 0)
        else:
            extreme_px = float(position["entry"]) - float(position.get("mfe") or 0)
        swing = ((snap or {}).get("values") or {}).get("swing_low" if direction == "LONG" else "swing_high")
        if policy.trail_kind in ("atr", "chandelier") and atr <= 0:
            return emitted
        cand = trailing_stop(
            direction,
            kind=policy.trail_kind,
            current_stop=float(position["stopLoss"]),
            extreme=extreme_px,
            atr=atr,
            mult=policy.trail_atr_multiplier,
            pct=policy.trail_pct,
            swing=float(swing) if swing is not None else None,
        )
        _move_stop(position, signal, cand, f"TRAIL_{policy.trail_kind}", event)
    return emitted


def _partial(
    signal: dict[str, Any],
    position: dict[str, Any],
    name: str,
    px: float,
    frac: float,
    event: dict[str, Any],
    book: dict[str, Any] | None,
    fee: float,
    to_state: str,
) -> None:
    initial = float(position.get("qtyInitial") or position["qty"])
    qty = min(float(position["qty"]), initial * frac)
    if qty <= 0:
        return
    _realize(book, position, qty, px, fee)
    position["qty"] = float(position["qty"]) - qty
    position[f"{name}Done"] = True
    signal[f"{name}Done"] = True
    flag = "tp1Done" if name == "tp1" else "tp2Done"
    position[flag] = True
    signal[flag] = True
    position.setdefault("executions", []).append({"ts": event.get("ts"), "qty": qty, "price": px, "reason": name.upper()})
    transition(signal, to_state, reason=name.upper(), event=event, etype="TPReached", extra=name)
    if float(position["qty"]) <= 1e-12:
        _close(signal, position, px, TP_FINAL_HIT, "TAKE_PROFIT", event, book, fee)


def _close(
    signal: dict[str, Any],
    position: dict[str, Any],
    px: float,
    to_state: str,
    reason: str,
    event: dict[str, Any],
    book: dict[str, Any] | None,
    fee: float,
) -> None:
    if position.get("closed"):
        return
    qty = float(position.get("qty") or 0)
    if qty > 0:
        _realize(book, position, qty, px, fee)
        position["qty"] = 0.0
    position["closed"] = True
    position["exit"] = px
    position["exitReason"] = reason
    position["closedAt"] = event.get("ts")
    transition(signal, to_state, reason=reason, event=event, etype="PositionClosed")
    finalize_outcome(signal, position, px, reason)
    if book is not None:
        still = [p for p in book.get("positions") or [] if p is not position and not p.get("closed")]
        closed = list(book.get("closed") or [])
        closed.append({**position, "pnl": position.get("realizedPnl")})
        book["positions"] = still
        book["closed"] = closed


def _realize(book: dict[str, Any] | None, position: dict[str, Any], qty: float, px: float, fee: float) -> None:
    direction = position.get("direction")
    entry = float(position["entry"])
    pnl = (px - entry) * qty if direction == "LONG" else (entry - px) * qty
    fee_paid = abs(px * qty) * fee
    net = pnl - fee_paid
    position["realizedPnl"] = float(position.get("realizedPnl") or 0) + net
    position["realizedGross"] = float(position.get("realizedGross") or 0) + pnl
    position["feesPaid"] = float(position.get("feesPaid") or 0) + fee_paid
    if book is None:
        return
    book["fees"] = float(book.get("fees") or 0) + fee_paid
    if direction == "LONG":
        book["balance"] = float(book["balance"]) + px * qty - fee_paid
    else:
        book["balance"] = float(book["balance"]) + net


def monitor_view(signal: dict[str, Any], last: float | None) -> dict[str, Any]:
    entry = float(signal.get("entry") or 0)
    sl = float(signal.get("stopLoss") or 0)
    tp = float(signal.get("takeProfitFinal") or signal.get("takeProfit") or 0)
    px = float(last or entry or 0)

    def dist(a: float, b: float) -> float | None:
        if not a or not b:
            return None
        return (b - a) / a

    created = float(signal.get("createdAt") or 0)
    expires = float(signal.get("expiresAt") or 0)
    now = time.time()
    return {
        "state": signal.get("status"),
        "last": last,
        "distanceToEntryPct": dist(px, entry) if px else None,
        "distanceToSlPct": dist(px, sl) if px else None,
        "distanceToTpPct": dist(px, tp) if px else None,
        "ruleScore": signal.get("currentRuleScore"),
        "initialRuleScore": signal.get("initialRuleScore"),
        "scoreKind": "RULE_VALIDATION_SCORE",
        "signalAgeS": now - created if created else None,
        "timeToExpirationS": max(0.0, expires - now) if expires else None,
        "marketRegime": signal.get("marketRegime"),
        "session": signal.get("session"),
        "warnings": signal.get("warnings") or [],
        "dataStale": signal.get("dataStale"),
        "entrySlippagePct": signal.get("entrySlippagePct"),
        "finalR": signal.get("finalR"),
        "maxFavorableR": signal.get("maxFavorableR"),
        "maxAdverseR": signal.get("maxAdverseR"),
        "givebackR": signal.get("givebackR"),
        "outcome": signal.get("outcome"),
    }


def mark_counterfactual(signal: dict[str, Any], high: float, low: float) -> None:
    """FALSE_INVALIDATION / research flag. Does not resurrect the signal."""
    if signal.get("status") != INVALIDATED:
        return
    if time.time() - float(signal.get("statusAt") or signal.get("createdAt") or 0) > 3600:
        return
    direction = signal.get("direction") or "LONG"
    tp = float(signal.get("takeProfitFinal") or signal.get("takeProfit") or 0)
    sl = float(signal.get("stopLoss") or 0)
    from app.trading.lifecycle_hits import sl_hit, tp_hit

    would_tp = tp_hit(direction, high, low, tp)
    would_sl = sl_hit(direction, high, low, sl)
    if would_tp and not would_sl:
        signal["falseInvalidation"] = True
    if not would_tp and would_sl and signal.get("status") in (VALID, WAITING_ENTRY):
        signal["missedInvalidation"] = True
