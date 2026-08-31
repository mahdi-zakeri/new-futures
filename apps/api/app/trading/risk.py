"""Deterministic risk checks and ATR/R:R geometry. Never places exchange orders."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.trading.versions import RISK_VERSION


@dataclass
class RiskConfig:
    version: str = RISK_VERSION
    max_risk_per_trade: float = 0.005
    max_open_positions: int = 8
    max_symbol_exposure: float = 0.15
    max_total_exposure: float = 0.6
    max_daily_loss: float = 0.03
    max_drawdown: float = 0.12
    atr_stop_mult: float = 1.5
    atr_target_mult: float = 2.5
    min_risk_reward: float = 1.5
    min_liquidity_score: float = 40.0
    max_spread_percentage: float = 0.25
    stale_seconds: float = 30.0
    cooldown_seconds: float = 300.0
    initial_capital: float = 10_000.0


def geometry(
    direction: str,
    entry: float,
    atr: float,
    cfg: RiskConfig,
    rr: float | None = None,
    capital: float | None = None,
) -> dict[str, float]:
    atr = max(atr, entry * 1e-4)
    if direction == "LONG":
        sl = entry - cfg.atr_stop_mult * atr
        risk = entry - sl
        tp = entry + (rr or cfg.min_risk_reward) * risk
        if cfg.atr_target_mult > 0:
            tp_atr = entry + cfg.atr_target_mult * atr
            tp = max(tp, tp_atr) if rr is None else tp
    else:
        sl = entry + cfg.atr_stop_mult * atr
        risk = sl - entry
        tp = entry - (rr or cfg.min_risk_reward) * risk
        if cfg.atr_target_mult > 0:
            tp_atr = entry - cfg.atr_target_mult * atr
            tp = min(tp, tp_atr) if rr is None else tp
    risk = abs(entry - sl)
    reward = abs(tp - entry)
    rr_v = (reward / risk) if risk else 0.0
    size = 0.0
    cap = cfg.initial_capital if capital is None else float(capital)
    if risk > 0:
        size = (cap * cfg.max_risk_per_trade) / risk
    return {
        "entry": entry,
        "stopLoss": sl,
        "takeProfit": tp,
        "riskReward": round(rr_v, 3),
        "positionSize": round(size, 6),
        "stopDistance": risk,
    }


def geometry_from_stop(
    direction: str,
    entry: float,
    stop: float,
    cfg: RiskConfig,
    tp_r: float | None = None,
    capital: float | None = None,
) -> dict[str, float]:
    """Structure-based stop, target as an R multiple of the resulting risk."""
    risk = abs(entry - stop)
    if entry <= 0 or risk <= 0:
        return geometry(direction, entry, risk, cfg, capital=capital)
    r = tp_r or cfg.min_risk_reward
    tp = entry + r * risk if direction == "LONG" else entry - r * risk
    cap = cfg.initial_capital if capital is None else float(capital)
    size = (cap * cfg.max_risk_per_trade) / risk
    return {
        "entry": entry,
        "stopLoss": stop,
        "takeProfit": tp,
        "riskReward": round(abs(tp - entry) / risk, 3),
        "positionSize": round(size, 6),
        "stopDistance": risk,
    }


def validate(
    *,
    cfg: RiskConfig,
    direction: str,
    geo: dict[str, float],
    liquidity_score: float,
    spread_pct: float,
    data_age_s: float | None,
    open_positions: int,
    symbol_exposure: float,
    total_exposure: float,
    daily_pnl_frac: float,
    drawdown: float,
    duplicate: bool,
    in_cooldown: bool,
    session_ok: bool,
) -> tuple[bool, list[str]]:
    failed: list[str] = []
    if data_age_s is not None and data_age_s > cfg.stale_seconds:
        failed.append("NO_SIGNAL_DATA_STALE")
    if liquidity_score < cfg.min_liquidity_score:
        failed.append("liquidity below minimum")
    if spread_pct > cfg.max_spread_percentage:
        failed.append("spread above maximum")
    if geo["riskReward"] < cfg.min_risk_reward:
        failed.append("risk/reward below minimum")
    if open_positions >= cfg.max_open_positions:
        failed.append("max open positions")
    if symbol_exposure >= cfg.max_symbol_exposure:
        failed.append("max symbol exposure")
    if total_exposure >= cfg.max_total_exposure:
        failed.append("max total exposure")
    if daily_pnl_frac <= -cfg.max_daily_loss:
        failed.append("max daily loss")
    if drawdown >= cfg.max_drawdown:
        failed.append("max drawdown")
    if duplicate:
        failed.append("duplicate signal")
    if in_cooldown:
        failed.append("cooldown")
    if not session_ok:
        failed.append("session not allowed")
    if geo["entry"] <= 0 or geo["positionSize"] <= 0:
        failed.append("invalid size")
    return len(failed) == 0, failed


def config_dict(cfg: RiskConfig) -> dict[str, Any]:
    return asdict(cfg)
