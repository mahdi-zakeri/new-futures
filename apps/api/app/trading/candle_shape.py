"""Per-candle shape classifier — single source of truth, shared by app/trading/activity/rolling.py
(rolling anomaly view) and the candle drill-down explorer (app/api/trading.py's
/candle-shapes route). Extracted verbatim from rolling.py (no behavior change) so a second
hammer/doji definition never gets written anywhere else in this codebase.

Reuses features.py::wick_pcts() for all candle geometry (body/upper/lower % of range) — this
module only adds threshold-based classification on top of that. Descriptive/analytical only,
same framing as config.py's candle_shape_* settings comment: not a strategy/funnel gate, no
validated predictive evidence. A hammer and a hanging man are geometrically identical — shape
classification alone never claims either name; see combined_label() for the trend-qualified
call, which itself returns None (no guess) unless the trend context is actually known.
"""

from __future__ import annotations

from typing import Any

from app.trading.features import wick_pcts

# Defaults mirror config.py's Settings defaults so this module's own functions/tests never need
# a Settings instance; callers (rolling.py's route, the drill-down route) pass the real
# configured values explicitly.
DEFAULT_DOJI_BODY_PCT = 0.05
DEFAULT_HAMMER_MAX_BODY_PCT = 0.30
DEFAULT_HAMMER_MIN_SHADOW_TO_BODY = 2.0
DEFAULT_HAMMER_MAX_OPPOSITE_SHADOW_PCT = 0.10
DEFAULT_TREND_LOOKBACK_BARS = 5
DEFAULT_TREND_MIN_CHANGE_PCT = 0.001


def candle_direction(o: float, c: float) -> str:
    if c > o:
        return "BULLISH"
    if c < o:
        return "BEARISH"
    return "FLAT"


def candle_shape(
    body_pct: float,
    upper_pct: float,
    lower_pct: float,
    *,
    doji_body_pct: float,
    hammer_max_body_pct: float,
    hammer_min_shadow_to_body: float,
    hammer_max_opposite_shadow_pct: float,
) -> str:
    """Shape only — a hammer and a hanging man are geometrically identical, so this never
    returns either name; see combined_label() for the trend-qualified call."""
    if body_pct <= doji_body_pct:
        return "DOJI"
    if body_pct <= hammer_max_body_pct:
        if lower_pct >= hammer_min_shadow_to_body * body_pct and upper_pct <= hammer_max_opposite_shadow_pct:
            return "HAMMER_SHAPE"
        if upper_pct >= hammer_min_shadow_to_body * body_pct and lower_pct <= hammer_max_opposite_shadow_pct:
            return "INVERTED_HAMMER_SHAPE"
    return "NORMAL"


def trend_context(closes: list[float], idx: int, *, lookback_bars: int, min_change_pct: float) -> str:
    """Plain % change from the close `lookback_bars` before this candle to the close
    immediately preceding it (both strictly before `idx`, within this same windowed series —
    never looks outside the window). NOT EMA-based — see config.py's candle_shape_trend_*
    comment for why. "UNKNOWN" when the window doesn't have `lookback_bars` candles before
    `idx` yet, never a guessed direction."""
    if idx < lookback_bars:
        return "UNKNOWN"
    base_close = closes[idx - lookback_bars]
    prev_close = closes[idx - 1]
    if base_close <= 0:
        return "UNKNOWN"
    change = (prev_close - base_close) / base_close
    if change > min_change_pct:
        return "TREND_UP"
    if change < -min_change_pct:
        return "TREND_DOWN"
    return "RANGE"


def combined_label(shape: str, trend: str) -> str | None:
    """Only offered once both shape and trend are known — a hammer (bullish reversal cue) and a
    hanging man (bearish reversal cue) share the same shape and are told apart only by the
    preceding trend; ambiguous/unknown trend context yields no combined call (None), never a
    guess. Mirrors the classic inverted-hammer/shooting-star pairing the same way."""
    if shape == "HAMMER_SHAPE":
        if trend == "TREND_DOWN":
            return "HAMMER"
        if trend == "TREND_UP":
            return "HANGING_MAN"
        return None
    if shape == "INVERTED_HAMMER_SHAPE":
        if trend == "TREND_DOWN":
            return "INVERTED_HAMMER"
        if trend == "TREND_UP":
            return "SHOOTING_STAR"
        return None
    return None


def annotate_candle(
    o: float,
    h: float,
    low: float,
    c: float,
    closes: list[float],
    idx: int,
    *,
    doji_body_pct: float,
    hammer_max_body_pct: float,
    hammer_min_shadow_to_body: float,
    hammer_max_opposite_shadow_pct: float,
    trend_lookback_bars: int,
    trend_min_change_pct: float,
) -> dict[str, Any]:
    """One candle's full shape annotation: direction, wick_pcts()-derived body/shadow
    percentages, shadow:body ratios (None once the body is at-or-below the doji cutoff — never
    a fabricated large/inf number; that cutoff is the same floor that keeps a real ratio
    bounded), shape, trend context, and the trend-qualified combined label.

    `closes` must be the full array this candle's index `idx` belongs to (oldest first) — trend
    context is computed relative to that same array only, never outside it. This is the single
    place per-candle shape composition happens; every caller (rolling.py's rolling-window view,
    the candle drill-down explorer) calls this rather than repeating the ratio/isDoji logic.
    """
    body_pct, upper_pct, lower_pct = wick_pcts(o, h, low, c)
    is_doji = body_pct <= doji_body_pct
    shape = candle_shape(
        body_pct,
        upper_pct,
        lower_pct,
        doji_body_pct=doji_body_pct,
        hammer_max_body_pct=hammer_max_body_pct,
        hammer_min_shadow_to_body=hammer_min_shadow_to_body,
        hammer_max_opposite_shadow_pct=hammer_max_opposite_shadow_pct,
    )
    trend = trend_context(closes, idx, lookback_bars=trend_lookback_bars, min_change_pct=trend_min_change_pct)
    return {
        "direction": candle_direction(o, c),
        "bodyPct": round(body_pct, 4),
        "upperShadowPct": round(upper_pct, 4),
        "lowerShadowPct": round(lower_pct, 4),
        "upperToBody": None if is_doji else round(upper_pct / body_pct, 4),
        "lowerToBody": None if is_doji else round(lower_pct / body_pct, 4),
        "totalShadowToBody": None if is_doji else round((upper_pct + lower_pct) / body_pct, 4),
        "isDoji": is_doji,
        "shape": shape,
        "trendContext": trend,
        "label": combined_label(shape, trend),
    }
