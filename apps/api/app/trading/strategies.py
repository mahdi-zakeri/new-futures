"""Versioned rule strategies. Parameters live in config, not code branches."""

from __future__ import annotations

import copy
from typing import Any, Callable

from app.news.gates import apply_news_gates
from app.trading.flow.gates import apply_flow_gates
from app.trading.regime import ema_trend
from app.trading.sessions import allowed as session_allowed
from app.trading.versions import STRATEGY_CATALOG_VERSION

EvalFn = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]

DEFAULT_MOMENTUM_LONG: dict[str, Any] = {
    "timeframe": "15m",
    "confirmation_timeframe": "1h",
    "min_relative_volume": 1.5,
    "breakout_period": 20,
    "rsi_min": 55,
    "rsi_max": 75,
    "min_liquidity_score": 40,
    "max_spread_percentage": 0.25,
    "min_risk_reward": 1.5,
    # Empty = sessions.allowed() no-ops (see app/trading/sessions.py). FX cash-session hours
    # (Asia/London/NY) leave a 20:00-24:00 UTC gap with no active session on a 24/7 market;
    # liquidity/spread/volatility are already gated directly above, so session added nothing
    # but a daily dead zone. v1.2's original hours are in LEGACY_V1_2_ALLOWED_SESSIONS below.
    "allowed_sessions": [],
    "block_funding_against": True,
}

DEFAULT_MOMENTUM_SHORT: dict[str, Any] = {
    **DEFAULT_MOMENTUM_LONG,
    "rsi_min": 25,
    "rsi_max": 45,
}

DEFAULT_MEAN_REV: dict[str, Any] = {
    "timeframe": "15m",
    "confirmation_timeframe": "1h",
    "rsi_ob": 70,
    "rsi_os": 30,
    "max_volatility_class": "HIGH",
    "min_liquidity_score": 40,
    "max_spread_percentage": 0.25,
    "min_risk_reward": 1.2,
    "allowed_sessions": [],  # see note on DEFAULT_MOMENTUM_LONG.allowed_sessions
    "bb_dev": 0.05,
}


DEFAULT_CONTINUATION: dict[str, Any] = {
    # timeframes
    "timeframe": "15m",
    "trend_timeframe": "1h",
    "htf_timeframe": "4h",
    # AGREE_WITH_HTF: trend TF must share HTF direction via EMA stack + slope (today's gate).
    # RANGE: trend TF must be consolidating; direction comes from HTF regime only.
    "trend_timeframe_regime": "AGREE_WITH_HTF",
    # trend group (only 21/50/200 are carried per timeframe by mtf.CARRY_VALUES)
    "ema_fast": 50,
    "ema_slow": 200,
    # structure
    "setup_mode": "auto",  # auto | breakout | pullback
    "breakout_lookback": 20,  # 10 | 20 | 50 (feature-engine levels)
    "swing_lookback": 10,
    "pullback_ema": 21,
    "pullback_tolerance_atr": 0.6,
    # volume
    "min_relative_volume": 1.5,
    "pullback_reentry_vol_mult": 1.1,
    "pullback_volume_hard": True,
    # momentum
    "rsi_neutral": 50.0,
    "rsi_min": 52.0,
    "rsi_max": 68.0,
    "rsi_slope_min": 0.0,
    "rsi_exhaustion": 78.0,
    # volatility and geometry
    "max_extension_atr": 1.5,
    "min_stop_atr": 0.5,
    "max_stop_atr": 2.5,
    "sl_atr_buffer": 0.25,
    "blocked_volatility_classes": ["EXTREME"],
    # risk
    "min_risk_reward": 1.5,
    "tp1_r": 1.0,
    "tp2_r": 2.0,
    "tp_final_r": 3.0,
    "tp1_close_pct": 0.3,
    "tp2_close_pct": 0.3,
    "be_at_r": 1.0,
    "trail_at_r": 2.0,
    "trail_kind": "atr",
    "trail_atr_multiplier": 2.0,
    # context
    "allowed_sessions": ["LONDON", "NEW_YORK", "LONDON_NEW_YORK"],
    "preferred_sessions": ["LONDON_NEW_YORK"],
    "disabled_regimes": ["RANGE"],
    "btc_mode": "warning",  # off | warning | hard
    "micro_severity": "warning",  # off | warning | hard
    "micro_threshold": 0.25,
    # liquidity
    "min_liquidity_score": 40.0,
    "max_spread_percentage": 0.25,
    "block_low_liquidity": True,
    # score
    "candidate_score": 55.0,
    "valid_score": 70.0,
    "high_quality_score": 85.0,
    "group_caps": {
        "trend": 25.0,
        "structure": 25.0,
        "volume": 15.0,
        "momentum": 15.0,
        "microstructure": 10.0,
        "context": 10.0,
    },
    # validation
    "signal_max_age_s": 1800.0,
    "invalidation_threshold": 45.0,
    # ablation switches: a disabled group keeps its full cap so the score stays 0-100,
    # but its gate and its differentiating information are removed.
    "use_volume": True,
    "use_momentum": True,
    "use_microstructure": True,
    "use_btc_context": True,
    "use_session_filter": False,  # see note on DEFAULT_MOMENTUM_LONG.allowed_sessions
    "use_extension_filter": True,
}

RANGE_KEYS = (10, 20, 50)

# Frozen v1.2/v1.1/continuation:v1.0 session allowlists, kept only as a reference so the old
# hard-gated behavior stays reproducible via a replay's config override (ReplayIn.config) even
# though the live catalog no longer hard-gates on session. Never read by STRATEGIES itself.
LEGACY_V1_2_ALLOWED_SESSIONS: dict[str, Any] = {
    "momentum_breakout_long": ["LONDON", "NEW_YORK", "LONDON_NEW_YORK", "ASIA"],
    "momentum_breakdown_short": ["LONDON", "NEW_YORK", "LONDON_NEW_YORK", "ASIA"],
    "mean_reversion": ["ASIA", "LONDON", "NEW_YORK"],
    "mtf_trend_continuation": {"use_session_filter": True, "allowed_sessions": ["LONDON", "NEW_YORK", "LONDON_NEW_YORK"]},
}


def _conf(weights: dict[str, float]) -> float:
    if not weights:
        return 0.0
    return round(100.0 * sum(weights.values()) / len(weights), 1)


def _clamp01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def _levels(v: dict[str, Any], lookback: int) -> tuple[float, float]:
    """Closed-bar extremes for a configured lookback; falls back to the 20-bar breakout levels."""
    if int(lookback) in RANGE_KEYS:
        hi = v.get(f"range_high_{int(lookback)}")
        lo = v.get(f"range_low_{int(lookback)}")
        if hi is not None and lo is not None:
            return float(hi), float(lo)
    return float(v.get("breakout_level") or 0.0), float(v.get("breakdown_level") or 0.0)


def _rsi_band(cfg: dict[str, Any], direction: str) -> tuple[float, float, float]:
    lo, hi = float(cfg["rsi_min"]), float(cfg["rsi_max"])
    ex = float(cfg["rsi_exhaustion"])
    if direction == "SHORT":
        return 100.0 - hi, 100.0 - lo, 100.0 - ex
    return lo, hi, ex


def mtf_trend_continuation(snap: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Hierarchical MTF continuation: HTF direction, regime, structure, volume, momentum, context.

    One function for both directions. Hard failures stop the ladder; soft failures only warn
    and lower the grouped RULE_SCORE, which is satisfied-rule strength, never P(profit).

    ``trend_timeframe_regime`` selects the middle-TF archetype: AGREE_WITH_HTF (default,
    trend TF stacked with HTF) or RANGE (HTF trend, middle TF consolidating, entry pullback).
    """
    v = snap["values"]
    mtf = snap.get("mtf") or {}
    per = mtf.get("perTimeframe") or {}
    per_v = mtf.get("perTimeframeValues") or {}
    caps: dict[str, float] = {**DEFAULT_CONTINUATION["group_caps"], **(cfg.get("group_caps") or {})}
    passed: list[str] = []
    failed: list[str] = []
    warnings: list[str] = []
    groups: dict[str, float] = {}
    conditions: dict[str, str] = {}
    close = float(v.get("close") or 0.0)
    open_ = float(v.get("open") or close)
    atr = float(v.get("ATR") or 0.0)
    entry_tf = cfg["timeframe"]
    htf = cfg["htf_timeframe"]
    ttf = cfg["trend_timeframe"]

    def finish(
        direction: str,
        *,
        hard_fail: bool,
        setup: str | None = None,
        setup_ref: float | None = None,
        stop: float | None = None,
    ) -> dict[str, Any]:
        score = round(sum(caps.get(g, 0.0) * f for g, f in groups.items()), 1)
        if hard_fail:
            tier, quality = "NO_SIGNAL", "C"
        elif score >= float(cfg["high_quality_score"]) and not warnings:
            tier, quality = "HIGH_QUALITY_SIGNAL", "A+"
        elif score >= float(cfg["valid_score"]):
            tier, quality = "VALID_SIGNAL", "A"
        elif score >= float(cfg["candidate_score"]):
            tier, quality = "CANDIDATE", "B"
        else:
            tier, quality = "NO_SIGNAL", "C"
        row: dict[str, Any] = {
            "pass": tier in ("VALID_SIGNAL", "HIGH_QUALITY_SIGNAL"),
            "direction": direction,
            "confidence": score,
            "ruleScore": score,
            "ruleScoreKind": "RULE_SCORE",
            "signalTier": tier,
            "quality": quality,
            "setup": setup,
            "setupReference": setup_ref,
            "groupScores": {g: round(caps.get(g, 0.0) * f, 1) for g, f in groups.items()},
            "conditions": conditions,
            "reasons": {"passed": passed, "failed": failed, "warnings": warnings},
            "weights": dict(groups),
        }
        if stop is not None:
            row["geometry"] = {"stopLoss": stop, "tpFinalR": float(cfg["tp_final_r"])}
            row["lifecyclePolicy"] = _continuation_policy(cfg, setup)
        return row

    # ---- Layer 1: market filter (hard) -------------------------------------------------
    liq = float(snap.get("liquidityScore") or 0.0)
    if liq < float(cfg["min_liquidity_score"]):
        conditions["market_filter"] = "FAIL"
        failed.append(f"liquidity {liq:.0f} below minimum")
        return finish("LONG", hard_fail=True)
    has_book = float(v.get("depth") or 0.0) > 0
    if cfg.get("block_low_liquidity") and has_book and str(v.get("liquidity_class")) == "LOW":
        conditions["market_filter"] = "FAIL"
        failed.append("liquidity class LOW")
        return finish("LONG", hard_fail=True)
    spread = float(v.get("spread_percentage") or 0.0)
    if has_book and spread > float(cfg["max_spread_percentage"]):
        conditions["market_filter"] = "FAIL"
        failed.append(f"spread {spread:.3f}% above maximum")
        return finish("LONG", hard_fail=True)
    vol_class = str(v.get("volatility_class") or "NORMAL")
    if vol_class in (cfg.get("blocked_volatility_classes") or []):
        conditions["market_filter"] = "FAIL"
        failed.append(f"volatility {vol_class} blocked")
        return finish("LONG", hard_fail=True)
    if atr <= 0:
        conditions["market_filter"] = "FAIL"
        failed.append("ATR unavailable")
        return finish("LONG", hard_fail=True)
    conditions["market_filter"] = "PASS" if has_book else "NEUTRAL"
    book_note = f"spread {spread:.3f}%" if has_book else "no book (spread/class unchecked)"
    passed.append(f"liquidity {liq:.0f}, {book_note}, volatility {vol_class}")

    # ---- Layer 2: higher-timeframe direction (hard, one group) --------------------------
    t_htf = per.get(htf)
    trend_v = per_v.get(ttf) or {}
    ttf_req = str(cfg.get("trend_timeframe_regime") or "AGREE_WITH_HTF")
    if t_htf is None:
        conditions["trend"] = "FAIL"
        failed.append(f"{htf} unavailable")
        return finish("LONG", hard_fail=True)
    if ttf_req == "RANGE":
        t_mid = per.get(ttf)
        if t_mid is None:
            conditions["trend"] = "FAIL"
            failed.append(f"{ttf} unavailable")
            return finish("LONG", hard_fail=True)
        if t_htf not in ("TREND_UP", "TREND_DOWN"):
            conditions["trend"] = "FAIL"
            failed.append(f"no {htf} trend ({htf} {t_htf})")
            return finish("LONG", hard_fail=True)
        if t_mid != "RANGE":
            conditions["trend"] = "FAIL"
            failed.append(f"{ttf} not RANGE ({t_mid})")
            return finish("LONG", hard_fail=True)
        direction = "LONG" if t_htf == "TREND_UP" else "SHORT"
        want = "TREND_UP" if direction == "LONG" else "TREND_DOWN"
        trend_bits = [
            1.0 if t_htf == want else 0.0,
            1.0 if t_mid == "RANGE" else 0.0,
            1.0 if per.get(entry_tf, ema_trend(v)) == want else 0.0,
            1.0,  # HTF regime already verified as a hard gate
        ]
        groups["trend"] = sum(trend_bits) / len(trend_bits)
        conditions["trend"] = "PASS"
        passed.append(f"{htf} {t_htf}, {ttf} RANGE -> {direction}")
    else:
        if not trend_v:
            conditions["trend"] = "FAIL"
            failed.append(f"{ttf} unavailable")
            return finish("LONG", hard_fail=True)
        e_fast = float(trend_v.get(f"EMA{int(cfg.get('ema_fast') or 50)}") or 0.0)
        e_slow = float(trend_v.get(f"EMA{int(cfg.get('ema_slow') or 200)}") or 0.0)
        slope = float(trend_v.get("EMA_slope") or 0.0)
        long_htf = t_htf != "TREND_DOWN" and e_fast > e_slow and slope > 0
        short_htf = t_htf != "TREND_UP" and e_fast < e_slow and slope < 0
        if long_htf == short_htf:  # neither, or contradictory data
            conditions["trend"] = "FAIL"
            failed.append(f"no {ttf}/{htf} alignment ({htf} {t_htf}, slope {slope:+.4f})")
            return finish("LONG", hard_fail=True)
        direction = "LONG" if long_htf else "SHORT"
        want = "TREND_UP" if direction == "LONG" else "TREND_DOWN"
        trend_bits = [
            1.0 if t_htf == want else 0.0,
            1.0 if per.get(ttf) == want else 0.0,
            1.0 if per.get(entry_tf, ema_trend(v)) == want else 0.0,
            1.0,  # EMA stack + slope already verified as a hard gate
        ]
        groups["trend"] = sum(trend_bits) / len(trend_bits)
        conditions["trend"] = "PASS"
        passed.append(f"{htf} {t_htf}, {ttf} EMA stack + slope {slope:+.4f} -> {direction}")

    # ---- Layer 3: regime allowlist (hard) ----------------------------------------------
    regime = str(snap.get("primaryRegime") or "")
    disabled = cfg.get("disabled_regimes") or []
    opposing = ("TREND_DOWN", "BREAKDOWN") if direction == "LONG" else ("TREND_UP", "BREAKOUT")
    if regime in disabled:
        conditions["regime"] = "FAIL"
        failed.append(f"regime {regime} disabled")
        return finish(direction, hard_fail=True)
    if regime in opposing:
        conditions["regime"] = "FAIL"
        failed.append(f"regime {regime} opposes {direction}")
        return finish(direction, hard_fail=True)
    conditions["regime"] = "PASS"
    passed.append(f"regime {regime or 'UNCLASSIFIED'}")

    # ---- Layer 4: structure, breakout XOR pullback (hard) ------------------------------
    long_side = direction == "LONG"
    br_hi, br_lo = _levels(v, int(cfg["breakout_lookback"]))
    sw_hi, sw_lo = _levels(v, int(cfg["swing_lookback"]))
    bar_high = float(v.get("high") or close)
    bar_low = float(v.get("low") or close)
    ema_pb = float(v.get(f"EMA{int(cfg['pullback_ema'])}") or v.get("EMA21") or close)
    rsi_slope = float(v.get("RSI_slope") or 0.0)
    closed_with = (close > open_) if long_side else (close < open_)
    mode = str(cfg.get("setup_mode") or "auto")
    breakout_level = br_hi if long_side else br_lo
    broke = (close > br_hi) if long_side else (close < br_lo)
    breakout_ok = mode in ("auto", "breakout") and broke and closed_with
    pb_dist_atr = abs(close - ema_pb) / atr
    structure_intact = (bar_low > sw_lo) if long_side else (bar_high < sw_hi)
    slope_ok_pb = rsi_slope >= 0 if long_side else rsi_slope <= 0
    pullback_ok = (
        mode in ("auto", "pullback")
        and pb_dist_atr <= float(cfg["pullback_tolerance_atr"])
        and structure_intact
        and closed_with
        and slope_ok_pb
    )
    if breakout_ok:
        setup = "BREAKOUT"
        setup_ref = breakout_level
    elif pullback_ok:
        setup = "PULLBACK"
        setup_ref = ema_pb
    else:
        conditions["structure"] = "FAIL"
        failed.append(
            f"no structural setup (close {close:.6g} vs level {breakout_level:.6g}, "
            f"{pb_dist_atr:.2f} ATR from EMA{int(cfg['pullback_ema'])})"
        )
        return finish(direction, hard_fail=True)
    ext_atr = abs(close - setup_ref) / atr
    struct_bits = [1.0, 1.0 if closed_with else 0.0, 1.0 if structure_intact else 0.0]
    struct_bits.append(_clamp01(1.0 - ext_atr / max(float(cfg["max_extension_atr"]), 1e-9)))
    groups["structure"] = sum(struct_bits) / len(struct_bits)
    conditions["structure"] = "PASS"
    passed.append(f"{setup} setup, {ext_atr:.2f} ATR from reference")

    # ---- Layer 5: volume confirmation --------------------------------------------------
    rel = float(v.get("relative_volume") or 0.0)
    rel_prev = float(v.get("volume_rel_prev") or rel)
    min_rel = float(cfg["min_relative_volume"])
    if not cfg.get("use_volume", True):
        groups["volume"] = 1.0
        conditions["volume"] = "NEUTRAL"
        warnings.append("volume group disabled by config")
    elif setup == "BREAKOUT":
        if rel < min_rel:
            conditions["volume"] = "FAIL"
            failed.append(f"breakout without volume ({rel:.2f}x < {min_rel:.2f}x)")
            return finish(direction, hard_fail=True)
        groups["volume"] = _clamp01(rel / (2.0 * min_rel))
        conditions["volume"] = "PASS"
        passed.append(f"breakout volume {rel:.2f}x")
    else:
        mult = float(cfg["pullback_reentry_vol_mult"])
        expansion = rel / rel_prev if rel_prev > 0 else 0.0
        if expansion < mult:
            if cfg.get("pullback_volume_hard", True):
                conditions["volume"] = "FAIL"
                failed.append(f"pullback without re-entry volume ({expansion:.2f}x < {mult:.2f}x)")
                return finish(direction, hard_fail=True)
            conditions["volume"] = "WARN"
            warnings.append(f"weak re-entry volume {expansion:.2f}x")
            groups["volume"] = 0.0
        else:
            groups["volume"] = _clamp01(expansion / (2.0 * mult))
            conditions["volume"] = "PASS"
            passed.append(f"pullback re-entry volume {expansion:.2f}x")
        if rel_prev >= min_rel:
            warnings.append(f"pullback bar was high volume ({rel_prev:.2f}x)")
            groups["volume"] = min(groups["volume"], 0.5)

    # ---- Layer 6: momentum confirmation ------------------------------------------------
    rsi_v = float(v.get("RSI") or 50.0)
    band_lo, band_hi, exhaust = _rsi_band(cfg, direction)
    neutral = float(cfg["rsi_neutral"])
    if not cfg.get("use_momentum", True):
        groups["momentum"] = 1.0
        conditions["momentum"] = "NEUTRAL"
        warnings.append("momentum group disabled by config")
    else:
        exhausted = rsi_v >= exhaust if long_side else rsi_v <= exhaust
        wrong_side = rsi_v < neutral if long_side else rsi_v > neutral
        if exhausted:
            conditions["momentum"] = "FAIL"
            failed.append(f"RSI {rsi_v:.1f} past exhaustion {exhaust:.0f}")
            return finish(direction, hard_fail=True)
        if wrong_side:
            conditions["momentum"] = "FAIL"
            failed.append(f"RSI {rsi_v:.1f} on the wrong side of {neutral:.0f}")
            return finish(direction, hard_fail=True)
        in_band = band_lo <= rsi_v <= band_hi
        slope_min = float(cfg["rsi_slope_min"])
        slope_ok = rsi_slope >= slope_min if long_side else rsi_slope <= -slope_min
        if not in_band:
            warnings.append(f"RSI {rsi_v:.1f} outside {band_lo:.0f}-{band_hi:.0f}")
        if not slope_ok:
            warnings.append(f"RSI slope {rsi_slope:+.1f} not confirming")
        groups["momentum"] = (1.0 if in_band else 0.4) * (1.0 if slope_ok else 0.5)
        conditions["momentum"] = "PASS" if in_band and slope_ok else "WARN"
        passed.append(f"RSI {rsi_v:.1f}, slope {rsi_slope:+.1f}")

    # ---- Layer 7: microstructure (soft by default) -------------------------------------
    depth = float(v.get("depth") or 0.0)
    imb = float(v.get("orderbook_imbalance") or 0.0)
    thr = max(float(cfg["micro_threshold"]), 1e-9)
    if not cfg.get("use_microstructure", True) or str(cfg.get("micro_severity")) == "off":
        groups["microstructure"] = 1.0
        conditions["microstructure"] = "NEUTRAL"
    elif depth <= 0:
        groups["microstructure"] = 0.5
        conditions["microstructure"] = "NEUTRAL"
    else:
        signed = imb if long_side else -imb
        if signed <= -thr:
            if str(cfg.get("micro_severity")) == "hard":
                conditions["microstructure"] = "FAIL"
                failed.append(f"order flow against {direction} ({signed:+.2f})")
                return finish(direction, hard_fail=True)
            conditions["microstructure"] = "WARN"
            warnings.append(f"order flow against {direction} ({signed:+.2f})")
            groups["microstructure"] = 0.0
        else:
            groups["microstructure"] = _clamp01(0.5 + signed / (2.0 * thr))
            conditions["microstructure"] = "PASS"

    # ---- Layer 8: session (hard allowlist) ---------------------------------------------
    sessions = list(snap.get("sessions") or [])
    if cfg.get("use_session_filter", True):
        if not session_allowed(cfg.get("allowed_sessions") or [], snap.get("now")):
            conditions["session"] = "FAIL"
            failed.append("session blocked")
            return finish(direction, hard_fail=True)
        preferred = set(cfg.get("preferred_sessions") or [])
        sess_frac = 1.0 if preferred & set(sessions) else 0.7
        conditions["session"] = "PASS"
    else:
        sess_frac = 1.0
        conditions["session"] = "NEUTRAL"

    # ---- Layer 8b: leader (BTC) context ------------------------------------------------
    btc = snap.get("btc") or {}
    if not cfg.get("use_btc_context", True) or str(cfg.get("btc_mode")) == "off" or not btc:
        btc_frac = 0.5 if cfg.get("use_btc_context", True) and str(cfg.get("btc_mode")) != "off" else 1.0
        conditions["btc_context"] = "NEUTRAL"
    else:
        btc_trend = str(btc.get("trend") or "")
        against = btc_trend == ("TREND_DOWN" if long_side else "TREND_UP")
        if against and str(cfg.get("btc_mode")) == "hard":
            conditions["btc_context"] = "FAIL"
            failed.append(f"BTC {btc_trend} against {direction}")
            return finish(direction, hard_fail=True)
        if against:
            conditions["btc_context"] = "WARN"
            warnings.append(f"BTC {btc_trend} against {direction}")
            btc_frac = 0.0
        else:
            conditions["btc_context"] = "PASS"
            btc_frac = 1.0 if btc_trend == want else 0.6
        if str(btc.get("volatilityClass")) == "EXTREME":
            warnings.append("BTC volatility EXTREME")
            btc_frac = min(btc_frac, 0.5)

    fund = float(v.get("current_funding") or 0.0)
    fund_class = str(v.get("funding_class") or "NEUTRAL")
    fund_against = (fund > 0 and long_side) or (fund < 0 and not long_side)
    if fund_against and fund_class.endswith("EXTREME"):
        warnings.append(f"funding {fund_class} against {direction}")
        fund_frac = 0.0
    else:
        fund_frac = 1.0
    groups["context"] = (btc_frac + sess_frac + fund_frac) / 3.0

    # ---- Layer 9: extension and stop width (hard) --------------------------------------
    if cfg.get("use_extension_filter", True) and ext_atr > float(cfg["max_extension_atr"]):
        conditions["extension"] = "FAIL"
        failed.append(f"chased entry, {ext_atr:.2f} ATR beyond reference")
        return finish(direction, hard_fail=True)
    conditions["extension"] = "PASS" if cfg.get("use_extension_filter", True) else "NEUTRAL"

    buf = atr * float(cfg["sl_atr_buffer"])
    stop = (sw_lo - buf) if long_side else (sw_hi + buf)
    risk = (close - stop) if long_side else (stop - close)
    min_risk = atr * float(cfg["min_stop_atr"])
    max_risk = atr * float(cfg["max_stop_atr"])
    if risk < min_risk:
        risk = min_risk
        stop = (close - min_risk) if long_side else (close + min_risk)
    if risk > max_risk:
        conditions["stop_width"] = "FAIL"
        failed.append(f"structural stop too wide ({risk / atr:.2f} ATR)")
        return finish(direction, hard_fail=True)
    conditions["stop_width"] = "PASS"
    passed.append(f"stop {risk / atr:.2f} ATR behind structure, targets in R")

    return finish(direction, hard_fail=False, setup=setup, setup_ref=setup_ref, stop=stop)


def _continuation_policy(cfg: dict[str, Any], setup: str | None) -> dict[str, Any]:
    """Lifecycle overrides carried on the signal. Keys must exist on LifecyclePolicy."""
    final_r = max(float(cfg["tp_final_r"]), 1e-9)
    out = {
        "entry_mode": "limit" if setup == "PULLBACK" else "stop",
        "tp1_fraction": round(float(cfg["tp1_r"]) / final_r, 4),
        "tp2_fraction": round(float(cfg["tp2_r"]) / final_r, 4),
        "tp1_close_pct": float(cfg["tp1_close_pct"]),
        "tp2_close_pct": float(cfg["tp2_close_pct"]),
        "break_even_R": float(cfg["be_at_r"]),
        "trail_kind": str(cfg["trail_kind"]),
        "trail_after_R": float(cfg["trail_at_r"]),
        "trail_atr_multiplier": float(cfg["trail_atr_multiplier"]),
        "tp_final_action": "trail",
        "lock_stop_on_tp": True,
        "signal_max_age_s": float(cfg["signal_max_age_s"]),
        "invalidation_threshold": float(cfg["invalidation_threshold"]),
        "minimum_rule_score": float(cfg["valid_score"]),
        "entry_chase_atr": float(cfg["max_extension_atr"]),
    }
    tf = cfg.get("trail_atr_timeframe")
    if tf:
        out["trail_atr_timeframe"] = str(tf)
    return out


def momentum_breakout_long(snap: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    v = snap["values"]
    mtf = snap.get("mtf") or {}
    per = mtf.get("perTimeframe") or {}
    passed: list[str] = []
    failed: list[str] = []
    warnings: list[str] = []
    w: dict[str, float] = {}

    t15 = per.get(cfg["timeframe"]) or ema_trend(v)
    t1h = per.get(cfg["confirmation_timeframe"])
    ok_t = t15 == "TREND_UP"
    (passed if ok_t else failed).append(f"{cfg['timeframe']} trend {t15}")
    w["trend"] = 1.0 if ok_t else 0.0
    ok_c = t1h == "TREND_UP" if t1h else False
    if t1h is None:
        failed.append(f"{cfg['confirmation_timeframe']} unavailable")
        w["mtf"] = 0.0
    else:
        (passed if ok_c else failed).append(f"{cfg['confirmation_timeframe']} trend {t1h}")
        w["mtf"] = 1.0 if ok_c else 0.0
    rel = float(v.get("relative_volume") or 0)
    ok_v = rel >= cfg["min_relative_volume"]
    (passed if ok_v else failed).append(f"relative volume {rel:.2f}x")
    w["volume"] = min(1.0, rel / max(cfg["min_relative_volume"], 1e-9)) if ok_v else 0.0
    rsi_v = float(v.get("RSI") or 50)
    ok_r = cfg["rsi_min"] <= rsi_v <= cfg["rsi_max"]
    (passed if ok_r else failed).append(f"RSI {rsi_v:.1f}")
    w["rsi"] = 1.0 if ok_r else 0.0
    ok_b = float(v.get("breakout_up") or 0) >= 1.0
    (passed if ok_b else failed).append("breakout confirmed" if ok_b else "no breakout close")
    w["breakout"] = 1.0 if ok_b else 0.0
    liq = float(snap.get("liquidityScore") or 0)
    ok_l = liq >= cfg["min_liquidity_score"]
    (passed if ok_l else failed).append(f"liquidity {liq:.0f}")
    w["liquidity"] = 1.0 if ok_l else 0.0
    sp = float(v.get("spread_percentage") or 0)
    ok_s = sp <= cfg["max_spread_percentage"]
    (passed if ok_s else failed).append(f"spread {sp:.3f}%")
    sess_ok = session_allowed(cfg.get("allowed_sessions") or [], snap.get("now"))
    (passed if sess_ok else failed).append("session allowed" if sess_ok else "session blocked")
    w["session"] = 1.0 if sess_ok else 0.0
    fund = float(v.get("current_funding") or 0)
    if cfg.get("block_funding_against") and fund > 0.001:
        warnings.append("funding elevated against long")
    ok = not failed
    return {
        "pass": ok,
        "direction": "LONG",
        "confidence": _conf(w),
        "reasons": {"passed": passed, "failed": failed, "warnings": warnings},
        "weights": w,
    }


def momentum_breakdown_short(snap: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    v = snap["values"]
    mtf = snap.get("mtf") or {}
    per = mtf.get("perTimeframe") or {}
    passed: list[str] = []
    failed: list[str] = []
    warnings: list[str] = []
    w: dict[str, float] = {}
    t15 = per.get(cfg["timeframe"]) or ema_trend(v)
    t1h = per.get(cfg["confirmation_timeframe"])
    ok_t = t15 == "TREND_DOWN"
    (passed if ok_t else failed).append(f"{cfg['timeframe']} trend {t15}")
    w["trend"] = 1.0 if ok_t else 0.0
    ok_c = t1h == "TREND_DOWN" if t1h else False
    if t1h is None:
        failed.append(f"{cfg['confirmation_timeframe']} unavailable")
        w["mtf"] = 0.0
    else:
        (passed if ok_c else failed).append(f"{cfg['confirmation_timeframe']} trend {t1h}")
        w["mtf"] = 1.0 if ok_c else 0.0
    rel = float(v.get("relative_volume") or 0)
    ok_v = rel >= cfg["min_relative_volume"]
    (passed if ok_v else failed).append(f"relative volume {rel:.2f}x")
    w["volume"] = 1.0 if ok_v else 0.0
    rsi_v = float(v.get("RSI") or 50)
    ok_r = cfg["rsi_min"] <= rsi_v <= cfg["rsi_max"]
    (passed if ok_r else failed).append(f"RSI {rsi_v:.1f}")
    w["rsi"] = 1.0 if ok_r else 0.0
    ok_b = float(v.get("breakdown") or 0) >= 1.0
    (passed if ok_b else failed).append("breakdown confirmed" if ok_b else "no breakdown close")
    w["breakout"] = 1.0 if ok_b else 0.0
    liq = float(snap.get("liquidityScore") or 0)
    (passed if liq >= cfg["min_liquidity_score"] else failed).append(f"liquidity {liq:.0f}")
    w["liquidity"] = 1.0 if liq >= cfg["min_liquidity_score"] else 0.0
    sp = float(v.get("spread_percentage") or 0)
    (passed if sp <= cfg["max_spread_percentage"] else failed).append(f"spread {sp:.3f}%")
    sess_ok = session_allowed(cfg.get("allowed_sessions") or [], snap.get("now"))
    (passed if sess_ok else failed).append("session allowed" if sess_ok else "session blocked")
    w["session"] = 1.0 if sess_ok else 0.0
    fund = float(v.get("current_funding") or 0)
    if cfg.get("block_funding_against") and fund < -0.001:
        warnings.append("funding elevated against short")
    return {
        "pass": not failed,
        "direction": "SHORT",
        "confidence": _conf(w),
        "reasons": {"passed": passed, "failed": failed, "warnings": warnings},
        "weights": w,
    }


def mean_reversion(snap: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    v = snap["values"]
    tags = snap.get("regimeTags") or []
    passed: list[str] = []
    failed: list[str] = []
    warnings: list[str] = []
    w: dict[str, float] = {}
    ok_r = "RANGE" in tags or ema_trend(v) == "RANGE"
    (passed if ok_r else failed).append("regime RANGE" if ok_r else f"regime {ema_trend(v)}")
    w["regime"] = 1.0 if ok_r else 0.0
    last = float(v.get("close") or 0)
    mid = float(v.get("bollinger_mid") or last)
    dev = abs(last / mid - 1.0) if mid else 0.0
    ok_d = dev >= cfg.get("bb_dev", 0.05)
    (passed if ok_d else failed).append(f"distance from mid {dev:.3%}")
    w["deviation"] = 1.0 if ok_d else 0.0
    rsi_v = float(v.get("RSI") or 50)
    long_ok = rsi_v <= cfg["rsi_os"]
    short_ok = rsi_v >= cfg["rsi_ob"]
    if not (long_ok or short_ok):
        failed.append(f"RSI {rsi_v:.1f} not extreme")
        w["rsi"] = 0.0
        direction = "LONG"
    else:
        direction = "LONG" if long_ok else "SHORT"
        passed.append(f"RSI extreme {rsi_v:.1f} -> {direction}")
        w["rsi"] = 1.0
    vc = str(v.get("volatility_class") or "NORMAL")
    ok_vol = vc != "EXTREME"
    (passed if ok_vol else failed).append(f"volatility {vc}")
    w["vol"] = 1.0 if ok_vol else 0.0
    liq = float(snap.get("liquidityScore") or 0)
    (passed if liq >= cfg["min_liquidity_score"] else failed).append(f"liquidity {liq:.0f}")
    w["liquidity"] = 1.0 if liq >= cfg["min_liquidity_score"] else 0.0
    sess_ok = session_allowed(cfg.get("allowed_sessions") or [], snap.get("now"))
    (passed if sess_ok else failed).append("session allowed" if sess_ok else "session blocked")
    w["session"] = 1.0 if sess_ok else 0.0
    if vc == "HIGH":
        warnings.append("volatility HIGH")
    return {
        "pass": not failed,
        "direction": direction,
        "confidence": _conf(w),
        "reasons": {"passed": passed, "failed": failed, "warnings": warnings},
        "weights": w,
        "targetHint": "bollinger_mid",
    }


def custom_builder(snap: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """AND-combine user conditions: {field, op, value}."""
    v = {**snap.get("values", {}), "trend": ema_trend(snap.get("values") or {})}
    v["session"] = ",".join(snap.get("sessions") or [])
    act = snap.get("activity") or {}
    v["activity_score"] = act.get("activityScore")
    v["HIGH_ACTIVITY"] = "true" if (act.get("activityScore") or 0) >= 75 else "false"
    v["ACTIVITY_ACCELERATING"] = "true" if act.get("activityAcceleration") else "false"
    v["ACTIVITY_BREAKOUT"] = "true" if act.get("activityBreakout") else "false"
    news = snap.get("news") or {}
    v["news_impact"] = news.get("impactScoreNow")
    v["news_confidence"] = news.get("confidenceScore")
    v["news_direction"] = news.get("direction")
    v["news_event"] = news.get("eventType")
    v["news_age_s"] = news.get("ageS")
    v["news_sources"] = news.get("sourceCount")
    v["news_signal"] = news.get("signal")
    v["HIGH_IMPACT_NEWS"] = "true" if float(news.get("impactScoreNow") or 0) >= 80 else "false"
    v["HIGH_IMPACT_BEARISH_NEWS"] = (
        "true" if str(news.get("direction") or "") == "BEARISH" and float(news.get("impactScoreNow") or 0) >= 70 else "false"
    )
    flow = snap.get("flow") or {}
    v["capital_flow_score"] = flow.get("capitalFlowScore")
    v["flow_confidence"] = flow.get("confidence")
    v["capital_flow_state"] = flow.get("flowState")
    v["flow_bias"] = flow.get("flowBias")
    v["oi_change"] = flow.get("oiChange")
    v["volume_ratio"] = v.get("relative_volume")
    v["funding_percentile"] = v.get("funding_percentile")
    v["cvd_direction"] = (
        "BULLISH" if (flow.get("deltaPct") or 0) > 0 else "BEARISH" if (flow.get("deltaPct") or 0) < 0 else "NEUTRAL"
    )
    v["leverage_pressure"] = flow.get("leveragePressure")
    v["HIGH_CHASE_RISK"] = "true" if flow.get("chaseRisk") else "false"
    passed: list[str] = []
    failed: list[str] = []
    w: dict[str, float] = {}
    ops = {
        ">": lambda a, b: float(a) > float(b),
        ">=": lambda a, b: float(a) >= float(b),
        "<": lambda a, b: float(a) < float(b),
        "<=": lambda a, b: float(a) <= float(b),
        "=": lambda a, b: str(a) == str(b),
        "!=": lambda a, b: str(a) != str(b),
        "in": lambda a, b: str(b) in str(a),
    }
    for i, cond in enumerate(cfg.get("conditions") or []):
        field, op, want = cond.get("field"), cond.get("op"), cond.get("value")
        got = v.get(field)
        fn = ops.get(op)
        ok = bool(fn(got, want)) if fn and got is not None else False
        label = f"{field} {op} {want} (got {got})"
        (passed if ok else failed).append(label)
        w[f"c{i}"] = 1.0 if ok else 0.0
    direction = cfg.get("direction") or "LONG"
    out: dict[str, Any] = {
        "pass": not failed and bool(w),
        "direction": direction,
        "confidence": _conf(w),
        "reasons": {"passed": passed, "failed": failed, "warnings": []},
        "weights": w,
    }
    lp = cfg.get("lifecyclePolicy")
    if isinstance(lp, dict) and lp:
        out["lifecyclePolicy"] = dict(lp)
    return out


STRATEGIES: dict[str, dict[str, Any]] = {
    "momentum_breakout_long": {
        "id": "momentum_breakout_long",
        "name": "MomentumBreakoutLong",
        "version": "v1.3",
        "kind": "breakout",
        "direction": "LONG",
        "config": copy.deepcopy(DEFAULT_MOMENTUM_LONG),
        "evaluate": momentum_breakout_long,
        "catalogVersion": STRATEGY_CATALOG_VERSION,
    },
    "momentum_breakdown_short": {
        "id": "momentum_breakdown_short",
        "name": "MomentumBreakdownShort",
        "version": "v1.3",
        "kind": "breakout",
        "direction": "SHORT",
        "config": copy.deepcopy(DEFAULT_MOMENTUM_SHORT),
        "evaluate": momentum_breakdown_short,
        "catalogVersion": STRATEGY_CATALOG_VERSION,
    },
    "mtf_trend_continuation": {
        "id": "mtf_trend_continuation",
        "name": "MTFTrendContinuation",
        "version": "continuation:v1.2",
        "kind": "trend_continuation",
        "direction": "BOTH",
        "config": copy.deepcopy(DEFAULT_CONTINUATION),
        "evaluate": mtf_trend_continuation,
        "catalogVersion": STRATEGY_CATALOG_VERSION,
        "scoreKind": "RULE_SCORE",
        "layers": [
            "market_filter",
            "htf_trend",
            "regime",
            "structure",
            "volume",
            "momentum",
            "microstructure",
            "session",
            "btc_context",
            "extension",
        ],
    },
    "mean_reversion": {
        "id": "mean_reversion",
        "name": "MeanReversion",
        "version": "v1.2",
        "kind": "mean_reversion",
        "direction": "BOTH",
        "config": copy.deepcopy(DEFAULT_MEAN_REV),
        "evaluate": mean_reversion,
        "catalogVersion": STRATEGY_CATALOG_VERSION,
    },
}


def catalog() -> list[dict[str, Any]]:
    rows = []
    for s in STRATEGIES.values():
        rows.append({k: v for k, v in s.items() if k != "evaluate"})
    return rows


def apply_activity_gates(snap: dict[str, Any], cfg: dict[str, Any], res: dict[str, Any]) -> dict[str, Any]:
    """Optional activity confirmation. Absent keys leave the strategy result unchanged."""
    reasons = res.setdefault("reasons", {})
    passed = list(reasons.get("passed") or [])
    failed = list(reasons.get("failed") or [])
    act = snap.get("activity") or {}
    gated = False
    if cfg.get("min_activity_score") is not None:
        gated = True
        sc = act.get("activityScore")
        ok = sc is not None and float(sc) >= float(cfg["min_activity_score"])
        (passed if ok else failed).append(f"activityScore {sc} >= {cfg['min_activity_score']}")
    if cfg.get("require_activity_acceleration"):
        gated = True
        ok = bool(act.get("activityAcceleration"))
        (passed if ok else failed).append("activity accelerating" if ok else "activity not accelerating")
    if cfg.get("require_activity_breakout"):
        gated = True
        ok = bool(act.get("activityBreakout"))
        (passed if ok else failed).append("activity breakout" if ok else "no activity breakout")
    if not gated:
        return res
    reasons["passed"] = passed
    reasons["failed"] = failed
    if failed:
        res["pass"] = False
    return res


def evaluate_all(
    snap: dict[str, Any],
    extra: list[dict[str, Any]] | None = None,
    only_ids: list[str] | None = None,
    config_override: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    items = list(STRATEGIES.values())
    for spec in extra or []:
        items.append({**spec, "evaluate": spec.get("evaluate") or custom_builder})
    wanted = set(only_ids) if only_ids else None
    for spec in items:
        if wanted is not None and spec.get("id") not in wanted:
            continue
        fn: EvalFn = spec["evaluate"]
        cfg = copy.deepcopy(spec.get("config") or {})
        if config_override:
            cfg.update(config_override)
        try:
            res = fn(snap, cfg)
            res = apply_activity_gates(snap, cfg, res)
            res = apply_news_gates(snap, cfg, res)
            res = apply_flow_gates(snap, cfg, res)
        except Exception as exc:  # noqa: BLE001
            res = {
                "pass": False,
                "direction": spec.get("direction") or "LONG",
                "confidence": 0.0,
                "reasons": {"passed": [], "failed": [f"eval error {type(exc).__name__}"], "warnings": []},
            }
        out.append({**res, "strategyId": spec["id"], "strategyName": spec["name"], "strategyVersion": spec["version"]})
    return out
