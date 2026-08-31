"""Direction-aware entry / TP / SL detection. Deterministic; no inferred tick order."""

from __future__ import annotations

from typing import Any, Iterable


def risk_distance(entry: float, stop: float) -> float:
    return abs(float(entry) - float(stop))


def r_multiple(direction: str, entry: float, stop: float, px: float) -> float:
    risk = risk_distance(entry, stop)
    if risk <= 0:
        return 0.0
    if direction == "LONG":
        return (float(px) - float(entry)) / risk
    return (float(entry) - float(px)) / risk


def _tol(level: float, frac: float) -> float:
    return abs(float(level)) * float(frac or 0.0)


def long_sl(low: float, stop: float, tol: float = 0.0) -> bool:
    return float(low) <= float(stop) + _tol(stop, tol)


def long_tp(high: float, tp: float, tol: float = 0.0) -> bool:
    return float(high) >= float(tp) - _tol(tp, tol)


def short_sl(high: float, stop: float, tol: float = 0.0) -> bool:
    return float(high) >= float(stop) - _tol(stop, tol)


def short_tp(low: float, tp: float, tol: float = 0.0) -> bool:
    return float(low) <= float(tp) + _tol(tp, tol)


def sl_hit(direction: str, high: float, low: float, stop: float, tol: float = 0.0) -> bool:
    if direction == "LONG":
        return long_sl(low, stop, tol)
    return short_sl(high, stop, tol)


def tp_hit(direction: str, high: float, low: float, tp: float, tol: float = 0.0) -> bool:
    if direction == "LONG":
        return long_tp(high, tp, tol)
    return short_tp(low, tp, tol)


def entry_hit(
    direction: str,
    *,
    mode: str,
    high: float,
    low: float,
    last: float,
    entry: float,
    entry_low: float | None,
    entry_high: float | None,
    tolerance: float,
) -> bool:
    band = _tol(entry, tolerance)
    if mode == "market":
        return abs(float(last) - float(entry)) <= max(band, abs(entry) * 1e-9)
    if mode == "zone":
        lo = float(entry_low if entry_low is not None else entry - band)
        hi = float(entry_high if entry_high is not None else entry + band)
        return float(low) <= hi and float(high) >= lo
    if mode == "limit":
        if direction == "LONG":
            return float(low) <= float(entry) + band
        return float(high) >= float(entry) - band
    # stop (breakout) — spec default
    if direction == "LONG":
        return float(high) >= float(entry) - band
    return float(low) <= float(entry) + band


def levels_in_bar(
    direction: str,
    high: float,
    low: float,
    *,
    stop: float | None,
    tps: Iterable[tuple[str, float]],
    sl_tol: float,
    tp_tol: float,
) -> tuple[bool, list[str]]:
    hit_sl = bool(stop is not None and sl_hit(direction, high, low, float(stop), sl_tol))
    hit_tps = [name for name, px in tps if tp_hit(direction, high, low, float(px), tp_tol)]
    return hit_sl, hit_tps


def _walk_lower_tf(
    direction: str,
    bars: list[dict[str, Any]],
    *,
    stop: float | None,
    tps: list[tuple[str, float]],
    sl_tol: float,
    tp_tol: float,
) -> str | None:
    """Return 'sl' or first tp name using time-ordered lower bars. None if still ambiguous."""
    for bar in bars:
        hi = float(bar["high"])
        lo = float(bar["low"])
        hit_sl, hit_tps = levels_in_bar(direction, hi, lo, stop=stop, tps=tps, sl_tol=sl_tol, tp_tol=tp_tol)
        if hit_sl and hit_tps:
            continue
        if hit_sl:
            return "sl"
        if hit_tps:
            return hit_tps[0]
    return None


def resolve_bar_exit(
    direction: str,
    high: float,
    low: float,
    last: float,
    *,
    stop: float | None,
    tps: list[tuple[str, float]],
    sl_tol: float = 0.0,
    tp_tol: float = 0.0,
    ambiguity_policy: str = "CONSERVATIVE",
    lower_bars: list[dict[str, Any]] | None = None,
    gap_fill_mode: str = "last",
) -> dict[str, Any]:
    """
    Decide SL/TP for one observable event.

    If both sides qualify and lower-TF cannot order them, do not guess:
    CONSERVATIVE → SL, OPTIMISTIC → first TP, always ambiguous=True.
    """
    hit_sl, hit_tps = levels_in_bar(direction, high, low, stop=stop, tps=tps, sl_tol=sl_tol, tp_tol=tp_tol)
    out: dict[str, Any] = {
        "sl": False,
        "tps": [],
        "ambiguous": False,
        "fillReason": None,
        "fillPrice": None,
        "resolvedBy": "none",
    }
    if not hit_sl and not hit_tps:
        return out
    if hit_sl and hit_tps:
        ordered = _walk_lower_tf(direction, lower_bars or [], stop=stop, tps=tps, sl_tol=sl_tol, tp_tol=tp_tol)
        if ordered == "sl":
            out.update(sl=True, fillReason="STOP_LOSS", fillPrice=float(stop), resolvedBy="lower_tf")
            return out
        if ordered:
            px = next(p for n, p in tps if n == ordered)
            out.update(tps=[ordered], fillReason="TAKE_PROFIT", fillPrice=float(px), resolvedBy="lower_tf")
            return out
        out["ambiguous"] = True
        out["resolvedBy"] = ambiguity_policy
        if ambiguity_policy == "OPTIMISTIC":
            name = hit_tps[0]
            px = next(p for n, p in tps if n == name)
            out.update(tps=[name], fillReason="TAKE_PROFIT", fillPrice=float(px))
        else:
            out.update(sl=True, fillReason="AMBIGUOUS_EXIT", fillPrice=float(stop if stop is not None else last))
        return out
    if hit_sl:
        fill = float(last) if gap_fill_mode == "last" else float(stop)
        out.update(sl=True, fillReason="STOP_LOSS", fillPrice=fill, resolvedBy="level")
        return out
    # TPs only: all touched TPs in configured order (tp1, tp2, tp_final)
    out.update(tps=hit_tps, fillReason="TAKE_PROFIT", fillPrice=next(p for n, p in tps if n == hit_tps[0]), resolvedBy="level")
    return out


def only_risk_reducing_stop(direction: str, current: float, candidate: float) -> float:
    if direction == "LONG":
        return max(float(current), float(candidate))
    return min(float(current), float(candidate))


def trailing_stop(
    direction: str,
    *,
    kind: str,
    current_stop: float,
    extreme: float,
    atr: float,
    mult: float,
    pct: float,
    swing: float | None,
) -> float:
    if kind in ("none", "", None):
        return current_stop
    candidate = current_stop
    if kind in ("atr", "chandelier"):
        candidate = (extreme - atr * mult) if direction == "LONG" else (extreme + atr * mult)
    elif kind == "pct":
        candidate = (extreme * (1 - pct)) if direction == "LONG" else (extreme * (1 + pct))
    elif kind == "swing" and swing is not None:
        candidate = float(swing)
    return only_risk_reducing_stop(direction, current_stop, candidate)
