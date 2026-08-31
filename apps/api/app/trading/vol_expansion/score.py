"""Signal score and lifecycle state for volatility expansion. Not a trade executor."""

from __future__ import annotations

import logging
import math
from typing import Any

from app.analytics.engine import clip, tanh01
from app.trading.vol_expansion.schema import SCORE_MAX, band_of, component

log = logging.getLogger("ourbit.vol_expansion")

LEVERAGE_GATE_FLOOR = 0.20


def _pts(key: str, fraction: float | None) -> dict[str, Any]:
    mx = SCORE_MAX[key]
    if fraction is None or not math.isfinite(fraction):
        return component(status="UNAVAILABLE", max_points=mx)
    return component(status="AVAILABLE", raw=fraction, points=round(mx * clip(fraction, 0, 1), 2), max_points=mx)


def _legacy_accel_fraction(*, accelerating: bool, accel_value: float | None) -> float:
    base = 0.55 if accelerating else 0.0
    if accel_value is not None and math.isfinite(accel_value):
        base = max(base, tanh01(max(0.0, float(accel_value)) * 80, 1.0))
    if not accelerating and (accel_value is None or accel_value <= 0):
        base = 0.1
    return base


def leverage_relevance_multiplier(
    current_range_pct: float | None,
    min_relevant_range_pct: float | None,
) -> float:
    """Soft gate: 0.2 at empty range, 1.0 at/above threshold — no hard zero cliff."""
    if min_relevant_range_pct is None or min_relevant_range_pct <= 0:
        return 1.0
    if current_range_pct is None or not math.isfinite(current_range_pct):
        return 1.0
    return clip(LEVERAGE_GATE_FLOOR + (1.0 - LEVERAGE_GATE_FLOOR) * (float(current_range_pct) / float(min_relevant_range_pct)), 0.0, 1.0)


def accel_composite_fraction(composite: float | None) -> float | None:
    if composite is None or not math.isfinite(composite):
        return None
    return clip(math.tanh(max(0.0, float(composite) - 1.0) / 1.2), 0.0, 1.0)


def score_breakdown(
    *,
    vol_ratio: float | None,
    accelerating: bool,
    accel_value: float | None,
    mtf_agreement: float | None,
    mtf_bias: str | None,
    efficiency: float | None,
    volume_ratio: float | None,
    oi_change: float | None,
    liquidity_ok: bool | None,
    spread_bps: float | None = None,
    acceleration_composite: float | None = None,
    leverage_tier: str | None = None,
    min_relevant_range_pct: float | None = None,
    current_range_pct: float | None = None,
    symbol: str | None = None,
    suppress_warn_points: float = 3.0,
) -> dict[str, Any]:
    if vol_ratio is None:
        exp = _pts("volatility_expansion", None)
    else:
        exp = _pts("volatility_expansion", tanh01(float(vol_ratio) - 1.0, 0.9))

    known_tier = bool(leverage_tier and leverage_tier != "UNKNOWN")
    composite_frac = accel_composite_fraction(acceleration_composite)
    if known_tier and composite_frac is not None:
        ungated = composite_frac
        gate = leverage_relevance_multiplier(current_range_pct, min_relevant_range_pct)
        base = ungated * gate
        acc = _pts("volatility_acceleration", base)
        ungated_pts = SCORE_MAX["volatility_acceleration"] * ungated
        gated_pts = float(acc.get("points") or 0)
        if ungated_pts - gated_pts >= suppress_warn_points:
            log.warning(
                "leverage gate suppressed symbol=%s tier=%s ungated=%.2f gated=%.2f current_range_pct=%s threshold=%s",
                symbol or "?",
                leverage_tier,
                ungated_pts,
                gated_pts,
                current_range_pct,
                min_relevant_range_pct,
            )
    elif accel_value is None and not accelerating:
        acc = component(status="UNAVAILABLE", max_points=SCORE_MAX["volatility_acceleration"])
    else:
        acc = _pts("volatility_acceleration", _legacy_accel_fraction(accelerating=accelerating, accel_value=accel_value))

    if mtf_agreement is None:
        mtf = _pts("mtf_direction", None)
    else:
        bias_boost = 1.0 if mtf_bias in ("LONG_BIAS", "SHORT_BIAS") else 0.4
        mtf = _pts("mtf_direction", float(mtf_agreement) * bias_boost)

    if efficiency is None:
        eff = _pts("directional_efficiency", None)
    else:
        eff = _pts("directional_efficiency", clip(float(efficiency) / 0.55, 0, 1))

    if volume_ratio is None:
        vol = _pts("volume_expansion", None)
    else:
        vol = _pts("volume_expansion", tanh01(float(volume_ratio) - 1.0, 1.2))

    if oi_change is None:
        oi = _pts("oi_confirmation", None)
    else:
        oi = _pts("oi_confirmation", tanh01(abs(float(oi_change)) / 0.05, 1.0))

    if liquidity_ok is None and spread_bps is None:
        liq = component(status="UNAVAILABLE", max_points=SCORE_MAX["liquidity_squeeze"])
    else:
        ok = bool(liquidity_ok) if liquidity_ok is not None else (spread_bps is not None and float(spread_bps) <= 40)
        liq = _pts("liquidity_squeeze", 1.0 if ok else 0.25)

    parts = {
        "volatilityExpansion": exp,
        "volatilityAcceleration": acc,
        "mtfDirection": mtf,
        "directionalEfficiency": eff,
        "volumeExpansion": vol,
        "oiConfirmation": oi,
        "liquiditySqueeze": liq,
    }
    total = 0.0
    mass = 0.0
    for p in parts.values():
        if p.get("status") == "AVAILABLE" and p.get("points") is not None:
            total += float(p["points"])
            mass += float(p.get("maxPoints") or 0)
    if mass > 0 and mass < sum(SCORE_MAX.values()) - 0.1:
        total = total * (sum(SCORE_MAX.values()) / mass)
    score = round(clip(total, 0, 100), 1)
    return {"score": score, "breakdown": parts, "availableMass": mass}


def classify_direction(*, mtf_bias: str | None, efficiency: float | None, signed_primary: float | None) -> str:
    if efficiency is not None and efficiency < 0.22:
        return "NOISE"
    if mtf_bias in ("LONG_BIAS", "SHORT_BIAS"):
        return mtf_bias
    if signed_primary is not None and abs(signed_primary) > 0.005:
        return "LONG_BIAS" if signed_primary > 0 else "SHORT_BIAS"
    return "NEUTRAL"


def classify_state(
    *,
    prev: str | None,
    vol_ratio: float | None,
    accelerating: bool,
    efficiency: float | None,
    score: float,
    volume_ratio: float | None,
) -> str:
    band = band_of(vol_ratio)
    prev = prev or "NORMAL"
    if prev in ("EXTREME", "CONFIRMED_EXPANSION", "EARLY_EXPANSION") and vol_ratio is not None:
        if vol_ratio < 1.4 and not accelerating:
            return "NORMALIZATION" if prev != "NORMALIZATION" else "NORMAL"
        if prev == "EXTREME" and vol_ratio < 2.2 and not accelerating:
            return "EXHAUSTION"
    if band == "EXTREME" and score >= 70:
        return "EXTREME"
    if band in ("EXPANSION", "EXTREME") and (volume_ratio or 0) >= 1.5 and (efficiency or 0) >= 0.25:
        return "CONFIRMED_EXPANSION"
    if band in ("ELEVATED", "EXPANSION") and accelerating and score >= 45:
        return "EARLY_EXPANSION"
    if band == "EXPANSION" and score >= 55:
        return "CONFIRMED_EXPANSION"
    if prev == "NORMALIZATION" and band == "NORMAL":
        return "NORMAL"
    if prev == "EXHAUSTION" and (vol_ratio or 0) < 1.5:
        return "NORMALIZATION"
    if band in ("NORMAL", "UNKNOWN"):
        return "NORMAL"
    if prev != "NORMAL":
        return prev
    return "EARLY_EXPANSION" if band == "ELEVATED" else "NORMAL"
