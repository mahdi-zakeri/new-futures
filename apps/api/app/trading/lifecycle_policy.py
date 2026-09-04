"""All lifecycle thresholds. Defaults are starting points, not production truth."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace

from app.trading.versions import LIFECYCLE_VERSION


@dataclass
class LifecyclePolicy:
    version: str = LIFECYCLE_VERSION
    validation_enabled: bool = True
    entry_mode: str = "stop"  # stop | limit | zone | market
    hit_mode: str = "CANDLE_MODE"  # CANDLE_MODE | TICK_MODE
    ambiguity_policy: str = "CONSERVATIVE"  # CONSERVATIVE | OPTIMISTIC
    gap_fill_mode: str = "last"  # last | level
    signal_max_age_s: float = 1800.0
    validation_interval_s: float = 60.0
    max_data_age_s: float = 30.0
    entry_tolerance: float = 0.0005
    tp_tolerance: float = 0.0
    sl_tolerance: float = 0.0
    entry_chase_atr: float = 1.5
    minimum_rule_score: float = 55.0
    invalidation_threshold: float = 45.0
    decay_kind: str = "linear"  # linear | none | threshold_age
    decay_factor: float = 20.0
    decay_warn_age_s: float = 600.0
    expire_on_session_change: bool = False
    hard_min_liquidity: float = 35.0
    hard_max_spread_pct: float = 0.4
    soft_min_relative_volume: float = 1.2
    soft_max_abs_funding: float = 0.001
    tp1_fraction: float = 0.5
    tp2_fraction: float = 0.75
    tp1_close_pct: float = 0.30
    tp2_close_pct: float = 0.30
    # trail: TP1/TP2 take partials and ratchet the stop; TP final locks the runner (no flatten).
    # close: legacy — hitting takeProfitFinal exits the remainder.
    tp_final_action: str = "trail"  # trail | close
    lock_stop_on_tp: bool = True
    break_even_R: float = 1.0
    break_even_buffer_pct: float = 0.0004
    trail_kind: str = "atr"  # none | atr | pct | chandelier | swing
    trail_atr_multiplier: float = 2.0
    # None = trail on the live monitoring snapshot's ATR (entry/trigger TF). A display
    # timeframe ("5m"/"15m"/"1h"/"4h"/"24h") pulls ATR from snap.mtf.perTimeframeValues.
    trail_atr_timeframe: str | None = None
    trail_pct: float = 0.012
    trail_after_R: float = 1.0
    max_mae_R: float | None = None
    maximum_time_in_trade_s: float | None = None
    rule_exit_enabled: bool = False
    ghost_window_s: float = 3600.0
    event_skew_s: float = 2.0
    hard_htf_trend: bool = True
    weight_hard: float = 2.0
    weight_soft: float = 1.0


def policy_from_dict(raw: dict | None, base: LifecyclePolicy | None = None) -> LifecyclePolicy:
    p = base or LifecyclePolicy()
    if not raw:
        return p
    allowed = {f.name for f in fields(LifecyclePolicy)}
    kw = {k: raw[k] for k in raw if k in allowed}
    return replace(p, **kw)
