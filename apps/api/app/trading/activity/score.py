"""Per-timeframe activity score from closed bars. Missing data is UNAVAILABLE, never silent zero."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from app.analytics.engine import Klines, clip, tanh01
from app.trading.activity.schema import (
    AVAILABLE,
    FUTURES_KEYS,
    NOT_SUPPORTED,
    PRICE_KEYS,
    UNAVAILABLE,
    category_of,
    component,
    normalize_weights,
)
from app.trading.features import compute_features
from app.trading.mtf import to_ms
from app.trading.regime import ema_trend
from app.trading.sessions import active_sessions

MIN_BARS = 12


def _median(xs: list[float]) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    return s[len(s) // 2]


def _ratio_score(current: float, baseline: float | None, scale: float = 1.0) -> dict[str, Any]:
    if baseline is None or baseline <= 0 or not math.isfinite(current):
        return component(status=UNAVAILABLE, raw=current)
    return component(status=AVAILABLE, raw=current / baseline, score=clip(100.0 * tanh01(current / baseline - 1.0, scale), 0, 100))


def _abs_score(current: float, scale: float) -> dict[str, Any]:
    if not math.isfinite(current) or current < 0:
        return component(status=UNAVAILABLE, raw=current)
    return component(status=AVAILABLE, raw=current, score=clip(100.0 * tanh01(current, scale), 0, 100))


def score_timeframe(
    symbol: str,
    timeframe: str,
    kl: Klines,
    ts_ms: int,
    *,
    weights: dict[str, float] | None = None,
    depth: dict[str, Any] | None = None,
    deal_count: int | None = None,
    deal_ewma: float | None = None,
    oi: float | None = None,
    oi_prev: float | None = None,
    session_rvol_baseline: float | None = None,
    last_score: float | None = None,
    history: list[float] | None = None,
    accel_delta: float = 25.0,
    breakout_pct: float = 97.0,
    min_weight_mass: float = 0.50,
    spread_bps: float | None = None,
    notional_24h: float | None = None,
    min_24h_notional: float = 0.0,
    max_spread_bps: float = 50.0,
    liquidity_ok: bool | None = None,
) -> dict[str, Any] | None:
    """Score one closed series. `kl` must already exclude unclosed / future bars."""
    n = len(kl.close) if kl else 0
    if n < MIN_BARS or not kl.open:
        return None
    w = normalize_weights(weights)
    o, h, low, c = kl.open, kl.high, kl.low, kl.close
    last_o, last_c = float(o[-1] or 0), float(c[-1] or 0)
    if last_o <= 0 or last_c <= 0:
        return None

    signed = last_c / last_o - 1.0
    abs_move = abs(signed)
    prior_moves = [abs(c[i] / o[i] - 1.0) for i in range(max(0, n - 51), n - 1) if o[i] > 0]
    price_rel = _ratio_score(abs_move, _median(prior_moves), 1.0)
    price_abs = _abs_score(abs_move, 0.04)

    rng = (float(h[-1]) - float(low[-1])) / last_o
    prior_rng = [(float(h[i]) - float(low[i])) / float(o[i]) for i in range(max(0, n - 51), n - 1) if o[i] > 0]
    range_rel = _ratio_score(rng, _median(prior_rng), 0.8)
    range_abs = _abs_score(rng, 0.03)

    feat = compute_features(symbol, timeframe, kl, ts_ms, depth=depth)
    vals = feat.get("values") or {}
    regime_type = ema_trend(vals)  # TREND_UP | TREND_DOWN | RANGE — reuses values already computed above

    # relative_volume/volume_zscore: read from compute_features() rather than a local manual
    # SMA/z, so this matches the exact number strategy gates/replay/funnel already use — same
    # precedent as volatility_ratio below (compute_features already falls back to a neutral
    # 1.0/0.0 rather than None on <20 bars; no extra local gating layered on top here).
    rvol = vals.get("relative_volume")
    if rvol is None or rvol <= 0:
        rvol_c = component(status=UNAVAILABLE, raw=rvol)
    else:
        rvol_c = component(status=AVAILABLE, raw=rvol, score=clip(100.0 * tanh01(rvol - 1.0, 1.5), 0, 100))
    z_raw = vals.get("volume_zscore")
    z_score = clip(50.0 + 12.5 * max(-4.0, min(4.0, z_raw)), 0, 100) if z_raw is not None else None
    vratio = vals.get("volatility_ratio")
    if vratio is None or float(vratio) <= 0:
        vol_c = component(status=UNAVAILABLE, raw=vratio)
    else:
        vol_c = component(status=AVAILABLE, raw=float(vratio), score=clip(100.0 * tanh01(float(vratio) - 1.0, 0.8), 0, 100))
    rv_now = float(vals.get("rolling_return_volatility") or 0)
    # Prior window: drop last bar conceptually via ratio vs 50-bar stdev already in features.
    vol_abs = _abs_score(rv_now, 0.02) if rv_now > 0 else component(status=UNAVAILABLE, raw=rv_now)

    roc = abs(float(vals.get("ROC") or 0))
    slope = abs(float(vals.get("EMA_slope") or 0))
    accel = abs(float(vals.get("price_acceleration") or 0))
    mom_raw = roc + slope * 50 + accel * 20
    mom_rel = _abs_score(mom_raw, 0.08)
    if n < 15:
        mom_rel = component(status=UNAVAILABLE, raw=mom_raw)

    if deal_count is None:
        trade_c = component(status=UNAVAILABLE)
    elif deal_ewma is None or deal_ewma <= 0:
        trade_c = component(status=UNAVAILABLE, raw=deal_count)
    else:
        trade_c = _ratio_score(float(deal_count), deal_ewma, 1.0)

    if oi is None or oi_prev is None or oi_prev <= 0:
        oi_c = component(status=UNAVAILABLE, raw=oi)
        oi_chg = None
    else:
        oi_chg = (float(oi) - float(oi_prev)) / float(oi_prev)
        oi_c = component(status=AVAILABLE, raw=oi_chg, score=clip(100.0 * tanh01(abs(oi_chg), 0.05), 0, 100))

    liq_c = component(status=NOT_SUPPORTED)

    if rvol is None or session_rvol_baseline is None or session_rvol_baseline <= 0:
        sess_c = component(status=UNAVAILABLE, raw=rvol)
    else:
        sess_c = _ratio_score(rvol, session_rvol_baseline, 1.0)

    comps = {
        "price_movement": price_rel,
        "relative_volatility": vol_c,
        "relative_volume": rvol_c,
        "range_expansion": range_rel,
        "momentum": mom_rel,
        "trade_activity": trade_c,
        "oi_activity": oi_c,
        "liquidation_activity": liq_c,
        "session_activity": sess_c,
    }
    abs_comps = {
        "price_movement": price_abs,
        "relative_volatility": vol_abs if vol_abs.get("status") == AVAILABLE else vol_c,
        "relative_volume": rvol_c,
        "range_expansion": range_abs,
        "momentum": mom_rel,
        "trade_activity": trade_c,
        "oi_activity": oi_c,
        "liquidation_activity": liq_c,
        "session_activity": sess_c,
    }

    rel_score, rel_mass, rel_break = _blend(comps, w, min_weight_mass)
    abs_score, _, abs_break = _blend(abs_comps, w, min_weight_mass)
    price_score, _, _ = _blend(comps, w, min_weight_mass, keys=PRICE_KEYS)
    fut_score, fut_mass, _ = _blend(comps, w, 0.0, keys=FUTURES_KEYS)
    if fut_mass <= 0:
        fut_score = None

    hist = list(history or [])
    rel_pct = None
    if len(hist) >= 20 and rel_score is not None:
        rel_pct = 100.0 * sum(1 for x in hist if x <= rel_score) / len(hist)

    coverage = "FULL" if rel_mass >= min_weight_mass else "PARTIAL"
    cat = category_of(rel_score or 0)
    accel = False
    if last_score is not None and rel_score is not None:
        if rel_score - last_score >= accel_delta:
            accel = True
        elif last_score > 1e-9 and rel_score / last_score >= 1.5 and rel_score >= 40:
            accel = True
    brk = bool(rel_pct is not None and rel_pct >= breakout_pct)
    if coverage == "PARTIAL":
        if cat == "VERY_HIGH":
            cat = "HIGH"
        brk = False

    if cat == "VERY_HIGH" and coverage == "FULL":
        state = "EXTREME"
    elif accel and (rel_score or 0) >= 50:
        state = "EXPANDING"
    elif cat in ("HIGH", "VERY_HIGH"):
        state = "ACTIVE"
    elif cat == "VERY_LOW":
        state = "QUIET"
    else:
        state = "NORMAL"

    if signed > 0.0005:
        direction = "BULLISH"
    elif signed < -0.0005:
        direction = "BEARISH"
    else:
        direction = "NEUTRAL"

    thin = False
    if liquidity_ok is False:
        thin = True
    if spread_bps is not None and spread_bps > max_spread_bps:
        thin = True
    if notional_24h is not None and min_24h_notional > 0 and notional_24h < min_24h_notional:
        thin = True
    high_risk = thin and cat in ("HIGH", "VERY_HIGH")

    sessions = active_sessions(datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc))
    row = {
        "symbol": symbol,
        "timeframe": timeframe,
        "asOfTs": ts_ms,
        "barOpenTs": to_ms(kl.time[-1]) if kl.time else ts_ms,
        "activityScore": round(rel_score, 2) if rel_score is not None else None,
        "absoluteActivityScore": round(abs_score, 2) if abs_score is not None else None,
        "priceActivityScore": round(price_score, 2) if price_score is not None else None,
        "futuresActivityScore": round(fut_score, 2) if fut_score is not None else None,
        "relativePercentile": round(rel_pct, 2) if rel_pct is not None else None,
        "category": cat,
        "state": state,
        "direction": direction,
        "regimeType": regime_type,
        "weight": None,  # filled by refresh_activity() from vol_expansion's already-cached ratios
        "movementPct": round(signed * 100.0, 4),
        "relativeVolume": rvol,
        "volumeZscore": z_score,
        "volatilityRatio": float(vratio) if vratio is not None else None,
        "rangePct": round(rng * 100.0, 4),
        "oiChange": oi_chg,
        "activityAcceleration": accel,
        "activityBreakout": brk,
        "highActivityHighRisk": high_risk,
        "liquidityOk": False if thin else True,
        "coverage": coverage,
        "weightMass": round(rel_mass, 4),
        "components": comps,
        "breakdown": rel_break,
        "sessions": sessions,
        "pattern": None,
        "last": last_c,
    }
    return row


def _blend(
    comps: dict[str, dict[str, Any]],
    weights: dict[str, float],
    min_mass: float,
    keys: tuple[str, ...] | None = None,
) -> tuple[float | None, float, dict[str, Any]]:
    use = keys or tuple(weights)
    mass = 0.0
    acc = 0.0
    breakdown: dict[str, Any] = {}
    for k in use:
        w = weights.get(k) or 0.0
        c = comps.get(k) or {}
        max_pts = round(w * 100.0, 2)
        if c.get("status") != AVAILABLE or c.get("score") is None:
            breakdown[k] = {
                "status": c.get("status") or UNAVAILABLE,
                "maxPoints": max_pts,
                "points": None,
                "score": None,
            }
            continue
        mass += w
        acc += w * float(c["score"])
        breakdown[k] = {
            "status": AVAILABLE,
            "maxPoints": max_pts,
            "points": round(float(c["score"]) / 100.0 * max_pts, 2),
            "score": round(float(c["score"]), 2),
        }
    if mass <= 0 or mass < min_mass:
        return None, mass, breakdown
    return round(acc / mass, 2), mass, breakdown


def detect_pattern(matrix_row: dict[str, Any]) -> str | None:
    def cat(tf: str) -> str:
        cell = matrix_row.get(tf) or {}
        return str(cell.get("category") or "VERY_LOW")

    def high(tf: str) -> bool:
        return cat(tf) in ("HIGH", "VERY_HIGH")

    def low(tf: str) -> bool:
        return cat(tf) in ("LOW", "VERY_LOW")

    htf = [high(x) for x in ("1m", "5m", "15m", "30m", "1h", "4h", "1d") if matrix_row.get(x)]
    if high("1m") and high("5m") and low("15m") and low("1h"):
        return "SHORT_EXPLOSION"
    if high("5m") and high("15m") and high("1h"):
        return "SUSTAINED"
    if sum(1 for x in ("1m", "5m", "15m", "1h", "4h") if high(x)) >= 3:
        return "FULL_EXPANSION"
    st_1h = (matrix_row.get("1h") or {}).get("state")
    st_4h = (matrix_row.get("4h") or {}).get("state")
    if st_1h == "EXPANDING" or st_4h == "EXPANDING":
        return "HTF_EXPANSION"
    cell = matrix_row.get("15m") or matrix_row.get("5m") or {}
    if cell.get("state") == "EXTREME":
        slope = float((cell.get("momentumSlope") or 0) or 0)
        direction = cell.get("direction")
        if direction == "BULLISH" and slope < 0:
            return "EXHAUSTION"
        if direction == "BEARISH" and slope > 0:
            return "EXHAUSTION"
    if any(htf):
        return None
    return None
