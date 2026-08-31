"""R, MFE/MAE, giveback, outcome labels. No probability language."""

from __future__ import annotations

from typing import Any

from app.trading.lifecycle_hits import r_multiple, risk_distance


def classify_outcome(signal: dict[str, Any], position: dict[str, Any] | None) -> str:
    st = signal.get("status")
    if st == "EXPIRED":
        return "EXPIRED"
    if st == "INVALIDATED":
        return "INVALIDATED"
    if st == "CANCELLED":
        return "CANCELLED"
    if st in ("SL_HIT", "FAILED", "AMBIGUOUS_EXIT"):
        realized = float((position or {}).get("realizedR") or signal.get("finalR") or 0)
        if (position or {}).get("tp1Done") or (position or {}).get("tp2Done"):
            return "PARTIAL_WIN" if realized > 0 else ("PARTIAL_LOSS" if realized < 0 else "BREAKEVEN")
        if abs(realized) < 0.05:
            return "BREAKEVEN"
        return "LOSS" if realized < 0 else "WIN"
    if st in ("TP_FINAL_HIT", "CLOSED"):
        realized = float((position or {}).get("realizedR") or signal.get("finalR") or 0)
        if (position or {}).get("tp1Done") and st != "TP_FINAL_HIT":
            return "PARTIAL_WIN" if realized > 0 else "PARTIAL_LOSS"
        if realized > 0.05:
            return "WIN"
        if realized < -0.05:
            return "LOSS"
        return "BREAKEVEN"
    return "OPEN"


def update_excursions(
    position: dict[str, Any],
    *,
    direction: str,
    high: float,
    low: float,
    ts: float,
) -> None:
    entry = float(position["entry"])
    stop0 = float(position.get("initialStop") or position["stopLoss"])
    fav = high if direction == "LONG" else low
    adv = low if direction == "LONG" else high
    fav_r = r_multiple(direction, entry, stop0, fav)
    adv_r = r_multiple(direction, entry, stop0, adv)
    if fav_r >= float(position.get("maxFavorableR") or -1e9):
        position["maxFavorableR"] = fav_r
        position["timeToMfe"] = ts - float(position.get("openedAt") or ts)
        position["mfe"] = (fav - entry) if direction == "LONG" else (entry - fav)
        position["mfeTs"] = ts
    if adv_r <= float(position.get("maxAdverseR") or 1e9):
        position["maxAdverseR"] = adv_r
        position["timeToMae"] = ts - float(position.get("openedAt") or ts)
        position["mae"] = (entry - adv) if direction == "LONG" else (adv - entry)
        position["maeTs"] = ts


def finalize_outcome(signal: dict[str, Any], position: dict[str, Any] | None, exit_px: float | None, reason: str) -> dict[str, Any]:
    entry = float((position or signal).get("entry") or signal.get("triggerPrice") or signal.get("entry") or 0)
    stop0 = float((position or {}).get("initialStop") or signal.get("stopLoss") or 0)
    direction = signal.get("direction") or "LONG"
    final_r = r_multiple(direction, entry, stop0, exit_px) if exit_px is not None else 0.0
    mfe_r = float((position or {}).get("maxFavorableR") or 0)
    mae_r = float((position or {}).get("maxAdverseR") or 0)
    giveback = mfe_r - final_r
    efficiency = (final_r / mfe_r) if mfe_r > 0 else None
    if position is not None:
        position["realizedR"] = final_r
        position["givebackR"] = giveback
        position["exitEfficiency"] = efficiency
        position["finalR"] = final_r
    signal["finalR"] = final_r
    signal["maxFavorableR"] = mfe_r
    signal["maxAdverseR"] = mae_r
    signal["givebackR"] = giveback
    signal["exitEfficiency"] = efficiency
    label = classify_outcome(signal, position)
    out = {
        "label": label,
        "exitReason": reason,
        "finalR": round(final_r, 6),
        "maxFavorableR": round(mfe_r, 6),
        "maxAdverseR": round(mae_r, 6),
        "givebackR": round(giveback, 6),
        "exitEfficiency": None if efficiency is None else round(efficiency, 6),
        "mfe": (position or {}).get("mfe"),
        "mae": (position or {}).get("mae"),
        "timeToMfe": (position or {}).get("timeToMfe"),
        "timeToMae": (position or {}).get("timeToMae"),
        "riskDistance": risk_distance(entry, stop0),
        "tp1Done": bool((position or {}).get("tp1Done")),
        "tp2Done": bool((position or {}).get("tp2Done")),
    }
    signal["outcome"] = out
    return out
