"""Rule-based capital-flow interpretation. Missing feeds stay UNAVAILABLE / NOT_SUPPORTED."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.analytics.engine import Klines, clip
from app.trading.features import compute_features
from app.trading.flow.schema import (
    AVAILABLE,
    NOT_SUPPORTED,
    UNAVAILABLE,
    component,
    leverage_band,
    normalize_weights,
)
from app.trading.regime import ema_trend

MIN_BARS = 16


def _px_chg(c: list[float]) -> float | None:
    if len(c) < 2 or not c[-2]:
        return None
    return (c[-1] - c[-2]) / abs(c[-2])


class CapitalFlowAnalyzer(ABC):
    name = "base"

    @abstractmethod
    def analyze(self, payload: dict[str, Any]) -> dict[str, Any]:
        ...


class RuleBasedCapitalFlowAnalyzer(CapitalFlowAnalyzer):
    name = "rules"

    def analyze(self, payload: dict[str, Any]) -> dict[str, Any]:
        return score_flow(**payload)


class AICapitalFlowAnalyzer(CapitalFlowAnalyzer):
    name = "ai"

    def analyze(self, payload: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("AICapitalFlowAnalyzer is not enabled; use RuleBasedCapitalFlowAnalyzer")


def score_flow(
    symbol: str,
    timeframe: str,
    kl: Klines,
    ts_ms: int,
    *,
    weights: dict[str, float] | None = None,
    depth: dict[str, Any] | None = None,
    deals: list[dict[str, Any]] | None = None,
    oi: float | None = None,
    oi_prev: float | None = None,
    funding: float | None = None,
    funding_prev: float | None = None,
    index_price: float | None = None,
    fair_price: float | None = None,
    activity_score: float | None = None,
    mtf_alignment: float | None = None,
    last_score: float | None = None,
) -> dict[str, Any] | None:
    if not kl or len(kl.close) < MIN_BARS:
        return None
    w = normalize_weights(weights)
    feat = compute_features(symbol, timeframe, kl, ts_ms, funding=float(funding or 0), depth=depth)
    v = feat["values"]
    c = list(kl.close)
    vol = list(kl.vol)
    px = _px_chg(c)
    rvol = float(v.get("relative_volume") or 0)
    trend = ema_trend(v)
    evidence: list[str] = []
    contra: list[str] = []

    # --- components (never silent-zero missing feeds) ---
    structure_s = 55.0 if trend == "TREND_UP" else 45.0 if trend == "TREND_DOWN" else 50.0
    if px is not None:
        structure_s = clip(structure_s + (40.0 if px > 0 else -40.0) * min(1.0, abs(px) / 0.012), 0, 100)
        evidence.append(f"price {px * 100:+.2f}% last bar")
    structure_c = component(status=AVAILABLE, raw={"trend": trend, "priceChange": px}, score=structure_s)

    vol_state = "NORMAL_VOLUME"
    if rvol >= 3.0:
        vol_state = "VOLUME_CLIMAX"
    elif rvol >= 2.0:
        vol_state = "VOLUME_EXPANSION"
    elif rvol >= 1.5:
        vol_state = "HIGH_VOLUME"
    elif rvol > 0 and rvol < 0.6:
        vol_state = "VOLUME_DRYUP"
    volume_c = component(status=AVAILABLE, raw=rvol, score=clip(min(100.0, rvol / 3.0 * 100.0), 0, 100))
    evidence.append(f"RVOL {rvol:.2f}x ({vol_state})")

    oi_chg = None
    if oi is None or oi_prev is None or oi_prev <= 0:
        oi_c = component(status=UNAVAILABLE, raw=oi)
        contra.append("OI change unavailable (need two holdVol snapshots)")
    else:
        oi_chg = (float(oi) - float(oi_prev)) / float(oi_prev)
        oi_c = component(status=AVAILABLE, raw=oi_chg, score=clip(50.0 + 400.0 * oi_chg, 0, 100))
        evidence.append(f"OI {oi_chg * 100:+.2f}% vs prior snapshot")

    tape_c, delta_pct = _tape(deals)
    if tape_c["status"] == AVAILABLE:
        evidence.append(f"tape buy share {float(tape_c['raw']):.2f}")
    else:
        contra.append("CVD/tape UNAVAILABLE — not inferred from candles")

    spot_c = component(status=NOT_SUPPORTED, raw=None)
    contra.append("spot volume NOT_SUPPORTED on this futures path")
    liq_c = component(status=NOT_SUPPORTED, raw=None)
    contra.append("liquidations NOT_SUPPORTED — squeeze labels will not fire")
    exch_c = component(status=AVAILABLE, raw={"venue": "ourbit", "share": 1.0}, score=40.0)
    contra.append("single-venue (Ourbit); not global market flow")

    fund_vel = None
    if funding is None:
        fund_c = component(status=UNAVAILABLE)
        contra.append("funding missing")
    else:
        fund_vel = None if funding_prev is None else float(funding) - float(funding_prev)
        crowd = min(100.0, abs(float(funding)) / 0.0015 * 80.0)
        fund_c = component(status=AVAILABLE, raw={"rate": funding, "velocity": fund_vel}, score=crowd)
        evidence.append(f"funding {float(funding):.5f}")

    spread = float(v.get("spread_percentage") or 0)
    depth_ok = float(v.get("depth") or 0) > 0
    liq_score = 80.0 if spread < 0.05 and depth_ok else 40.0 if depth_ok else 20.0
    liquidity_c = component(status=AVAILABLE if depth_ok else UNAVAILABLE, raw=spread, score=liq_score if depth_ok else None)
    mtf_c = component(
        status=AVAILABLE if mtf_alignment is not None else UNAVAILABLE,
        raw=mtf_alignment,
        score=float(mtf_alignment) if mtf_alignment is not None else None,
    )

    comps = {
        "structure": structure_c,
        "volume": volume_c,
        "oi": oi_c,
        "order_flow": tape_c,
        "spot_futures": spot_c,
        "funding": fund_c,
        "liquidations": liq_c,
        "liquidity": liquidity_c,
        "multi_timeframe": mtf_c,
        "multi_exchange": exch_c,
    }

    mass = sum(w[k] for k, c0 in comps.items() if c0["status"] == AVAILABLE)
    flow_score = 0.0
    if mass >= 0.35:
        acc = 0.0
        for k, c0 in comps.items():
            if c0["status"] == AVAILABLE and c0.get("score") is not None:
                acc += w[k] * float(c0["score"])
        flow_score = round(acc / mass, 2)
    coverage = "FULL" if mass >= 0.75 else "PARTIAL" if mass >= 0.35 else "SPARSE"
    data_quality = "HIGH" if mass >= 0.7 and tape_c["status"] == AVAILABLE and oi_c["status"] == AVAILABLE else (
        "MEDIUM" if mass >= 0.45 else "LOW"
    )
    confidence = round(100.0 * min(1.0, mass / 0.85) * (0.85 if oi_c["status"] == AVAILABLE else 0.65) * (0.9 if tape_c["status"] == AVAILABLE else 0.75), 1)

    px_dir = 0 if px is None else (1 if px > 0.0008 else -1 if px < -0.0008 else 0)
    oi_dir = 0 if oi_chg is None else (1 if oi_chg > 0.002 else -1 if oi_chg < -0.002 else 0)
    cvd_dir = 0 if delta_pct is None else (1 if delta_pct > 0.08 else -1 if delta_pct < -0.08 else 0)

    poi = _price_oi_hypothesis(px_dir, oi_dir)
    state, flow_bias = _state(
        px_dir=px_dir,
        oi_dir=oi_dir,
        cvd_dir=cvd_dir,
        rvol=rvol,
        vol_state=vol_state,
        funding=funding,
        poi=poi,
        px=px or 0.0,
        oi_chg=oi_chg or 0.0,
    )
    if px_dir and cvd_dir and px_dir != cvd_dir:
        state = "FLOW_DIVERGENCE"
        contra.append("price direction disagrees with tape")
    if px_dir and oi_dir and px_dir != oi_dir and state not in ("SHORT_COVERING_HYPOTHESIS", "LONG_CLOSING_HYPOTHESIS"):
        if state == "NEUTRAL":
            state = "FLOW_DIVERGENCE"
        contra.append("price vs OI disagree (covering vs new positioning is unresolved)")

    lev = 0.0
    if oi_c["status"] == AVAILABLE:
        lev += min(40.0, abs(oi_chg or 0) * 400)
    if fund_c["status"] == AVAILABLE:
        lev += min(40.0, abs(float(funding or 0)) / 0.0015 * 40.0)
    if rvol >= 2:
        lev += 15.0
    leverage_score = clip(lev, 0, 100)
    leverage_pressure = leverage_band(leverage_score)

    chase = bool(abs(px or 0) >= 0.02 and rvol >= 2.0 and leverage_pressure in ("HIGH", "EXTREME"))
    if chase:
        state = "EXTENDED_MOVE"
        contra.append("EXTENDED_MOVE / HIGH_CHASE_RISK — wait for pullback, do not chase")

    decision = _decision(state, flow_bias, leverage_pressure, chase, trend, data_quality)

    basis = None
    if fair_price and index_price and index_price:
        basis = (float(fair_price) - float(index_price)) / float(index_price)

    accel = None
    if last_score is not None:
        accel = round(flow_score - float(last_score), 2)

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "asOfTs": ts_ms / 1000.0,
        "analyzer": "rules",
        "capitalFlowScore": flow_score if mass >= 0.35 else None,
        "confidence": confidence if mass >= 0.35 else None,
        "flowState": state,
        "flowBias": flow_bias,
        "flowDirection": flow_bias,
        "priceOiHypothesis": poi,
        "volumeState": vol_state,
        "leveragePressure": leverage_pressure,
        "leverageScore": round(leverage_score, 1),
        "chaseRisk": chase,
        "dataQuality": data_quality,
        "coverage": coverage,
        "weightMass": round(mass, 3),
        "components": comps,
        "breakdown": {
            k: {"status": c0["status"], "score": c0.get("score"), "weight": w[k], "raw": c0.get("raw")} for k, c0 in comps.items()
        },
        "positiveEvidence": evidence,
        "negativeEvidence": contra,
        "relativeVolume": rvol,
        "priceChange": px,
        "oiChange": oi_chg,
        "deltaPct": delta_pct,
        "funding": funding,
        "fundingVelocity": fund_vel,
        "basis": basis,
        "activityScore": activity_score,
        "trend": trend,
        "venue": "ourbit",
        "marketScope": "EXCHANGE_SPECIFIC",
        "note": "Not smart-money. Ourbit futures only. Liquidations and spot are not in this feed.",
        "decision": decision,
        "flowAcceleration": accel,
        "executesTrade": False,
        "bars": len(c),
        "lastVolume": float(vol[-1]) if vol else None,
    }


def _tape(deals: list[dict[str, Any]] | None) -> tuple[dict[str, Any], float | None]:
    if not deals or len(deals) < 8:
        return component(status=UNAVAILABLE), None
    buy = sell = 0.0
    for d in deals:
        qty = float(d.get("v") or 0)
        if int(d.get("T") or 0) == 1:
            buy += qty
        else:
            sell += qty
    tot = buy + sell
    if tot <= 0:
        return component(status=UNAVAILABLE), None
    share = buy / tot
    delta = (buy - sell) / tot
    return component(status=AVAILABLE, raw=share, score=clip(share * 100.0, 0, 100)), delta


def _price_oi_hypothesis(px_dir: int, oi_dir: int) -> str:
    if not px_dir or not oi_dir:
        return "INCONCLUSIVE"
    if px_dir > 0 and oi_dir > 0:
        return "NEW_POSITIONING_EXPANSION"
    if px_dir < 0 and oi_dir > 0:
        return "INCREASING_POSITIONING_PRESSURE"
    if px_dir > 0 and oi_dir < 0:
        return "POSSIBLE_SHORT_COVERING_OR_CLOSE"
    return "POSSIBLE_LONG_CLOSING_OR_LIQUIDATION"


def _state(*, px_dir: int, oi_dir: int, cvd_dir: int, rvol: float, vol_state: str, funding: float | None, poi: str, px: float, oi_chg: float) -> tuple[str, str]:
    if rvol < 0.4 and abs(px) < 0.002:
        return "NEUTRAL", "NEUTRAL"
    if poi == "NEW_POSITIONING_EXPANSION" and rvol >= 1.5:
        bias = "INFLOW"
        st = "BULLISH_EXPANSION" if rvol >= 2.0 else "INFLOW"
        if funding is not None and abs(funding) >= 0.001 and oi_chg > 0.02:
            return "LEVERAGE_BUILDUP", bias
        return st, bias
    if poi == "INCREASING_POSITIONING_PRESSURE" and rvol >= 1.5:
        return "BEARISH_EXPANSION", "OUTFLOW"
    if poi == "POSSIBLE_SHORT_COVERING_OR_CLOSE" and rvol >= 1.8:
        return "SHORT_COVERING_HYPOTHESIS", "INFLOW"
    if poi == "POSSIBLE_LONG_CLOSING_OR_LIQUIDATION" and rvol >= 1.8:
        if vol_state == "VOLUME_CLIMAX" and px < -0.015:
            return "CAPITULATION", "OUTFLOW"
        return "LONG_CLOSING_HYPOTHESIS", "OUTFLOW"
    if oi_dir < 0 and rvol >= 1.2 and abs(px) < 0.004:
        return "LEVERAGE_RESET", "NEUTRAL"
    if px_dir > 0 and rvol >= 1.2 and oi_dir >= 0:
        return "ACCUMULATION" if rvol < 1.8 else "INFLOW", "INFLOW"
    if px_dir < 0 and rvol >= 1.2:
        return "DISTRIBUTION" if rvol < 1.8 else "OUTFLOW", "OUTFLOW"
    if cvd_dir and px_dir and cvd_dir != px_dir:
        return "FLOW_DIVERGENCE", "NEUTRAL"
    return "NEUTRAL", "NEUTRAL"


def _decision(state: str, bias: str, lev: str, chase: bool, trend: str, quality: str) -> dict[str, Any]:
    long_v = "WAIT"
    short_v = "WAIT"
    action = "WAIT"
    reason = f"state={state} bias={bias} leverage={lev} quality={quality}"
    if quality == "LOW":
        return {
            "action": "REJECT",
            "direction": "NONE",
            "long": "FAIL",
            "short": "FAIL",
            "reason": "data quality too low for a flow-based candidate",
            "required": ["more OI history", "tape or depth"],
        }
    if chase or state == "EXTENDED_MOVE" or lev == "EXTREME":
        return {
            "action": "WAIT",
            "direction": "NONE",
            "long": "WAIT",
            "short": "WAIT",
            "reason": "HIGH_CHASE_RISK or extreme leverage pressure",
            "required": ["pullback", "funding normalization", "structure retest", "stable OI"],
        }
    if bias == "INFLOW" and trend != "TREND_DOWN" and state in ("INFLOW", "BULLISH_EXPANSION", "ACCUMULATION"):
        long_v, action = "PASS", "OPEN"
    elif bias == "OUTFLOW" and trend != "TREND_UP" and state in ("OUTFLOW", "BEARISH_EXPANSION", "DISTRIBUTION"):
        short_v, action = "PASS", "OPEN"
    elif state in ("SHORT_COVERING_HYPOTHESIS", "LONG_CLOSING_HYPOTHESIS", "FLOW_DIVERGENCE"):
        action = "WAIT"
        reason += " — covering vs new risk is unresolved without liquidations"
    return {
        "action": action,
        "direction": "LONG" if long_v == "PASS" else "SHORT" if short_v == "PASS" else "NONE",
        "long": long_v,
        "short": short_v,
        "reason": reason,
        "required": [],
        "executesTrade": False,
    }
