"""Reason-normalization, numeric extraction, operational/market-condition classification, and
authoritative-field selection for scripts/invalidation_breakdown.py. Test strings are pulled
directly from the real formats emitted by app/trading/risk.py::validate(), each strategy's
evaluate() in app/trading/strategies.py, and app/trading/lifecycle_validate.py's HARD_RULES/
SOFT_RULES ids — catalogued by reading those functions, not guessed (see this task's
Investigation)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

import invalidation_breakdown as ib  # noqa: E402


def test_normalize_strips_relative_volume_multiplier_task_example():
    """The task's own explicit test case."""
    assert ib.normalize_category("relative volume 0.30x") == "relative volume"
    assert ib.normalize_category("relative volume 2.10x") == "relative volume"


def test_normalize_strips_bare_rsi_number():
    assert ib.normalize_category("RSI 58.6") == "RSI"
    assert ib.normalize_category("RSI 97.0") == "RSI"


def test_normalize_strips_percent_spread():
    assert ib.normalize_category("spread 0.055%") == "spread"
    assert ib.normalize_category("spread 0.412%") == "spread"


def test_normalize_strips_liquidity_integer():
    assert ib.normalize_category("liquidity 42") == "liquidity"
    assert ib.normalize_category("liquidity 7") == "liquidity"


def test_normalize_leaves_no_number_strings_unchanged():
    assert ib.normalize_category("cooldown") == "cooldown"
    assert ib.normalize_category("duplicate signal") == "duplicate signal"
    assert ib.normalize_category("no breakout close") == "no breakout close"
    assert ib.normalize_category("session blocked") == "session blocked"


def test_normalize_does_not_mangle_timeframe_labels():
    """'1h'/'4h' are timeframe labels, not a dynamic threshold — must survive intact (the
    digit there is followed by a letter, not a unit/word-boundary)."""
    assert ib.normalize_category("1h trend TREND_UP") == "1h trend TREND_UP"
    assert ib.normalize_category("4h unavailable") == "4h unavailable"


def test_normalize_strips_trailing_parenthetical():
    assert ib.normalize_category("no 1h trend (1h TREND_DOWN)") == "no 1h trend"
    assert (
        ib.normalize_category("no structural setup (close 0.25339 vs level 0.285, 0.17 ATR from EMA21)")
        == "no structural setup"
    )


def test_normalize_lifecycle_hard_rule_ids_are_passthrough():
    """lifecycle_validate.py's rule ids are already clean categories — no numbers to strip."""
    for rid in ("htf_trend", "liquidity", "spread", "max_age", "entry_chase", "session", "score_threshold"):
        assert ib.normalize_category(rid) == rid


def test_extract_numeric_ignores_unit_suffix():
    assert ib.extract_numeric("relative volume 0.30x") == 0.30
    assert ib.extract_numeric("spread 0.055%") == 0.055
    assert ib.extract_numeric("liquidity 42") == 42.0


def test_extract_numeric_none_when_absent():
    assert ib.extract_numeric("cooldown") is None
    assert ib.extract_numeric("no breakout close") is None
    assert ib.extract_numeric("session blocked") is None


def test_is_operational_classifies_risk_gate_reasons():
    for cat in ("cooldown", "duplicate signal", "session blocked", "session not allowed", "max open positions", "max drawdown", "NO_SIGNAL_DATA_STALE"):
        assert ib.is_operational(cat) is True, cat


def test_is_operational_classifies_market_condition_reasons_as_not_operational():
    for cat in ("relative volume", "RSI", "no breakout close", "liquidity", "spread", "1h trend TREND_UP", "htf_trend", "score_threshold", "volatility EXTREME blocked"):
        assert ib.is_operational(cat) is False, cat


def test_invalidation_reasons_prefers_status_reason_when_present():
    """Lifecycle path: statusReason is authoritative, not reasons.failed."""
    sig = {"statusReason": "htf_trend", "reasons": {"failed": ["should not be used"]}}
    reasons, source = ib.invalidation_reasons(sig)
    assert reasons == ["htf_trend"]
    assert source == "statusReason"


def test_invalidation_reasons_splits_comma_joined_status_reason():
    sig = {"statusReason": "liquidity,spread", "reasons": {}}
    reasons, source = ib.invalidation_reasons(sig)
    assert reasons == ["liquidity", "spread"]
    assert source == "statusReason"


def test_invalidation_reasons_falls_back_to_reasons_failed_when_status_reason_absent():
    """Creation-time path: statusReason is None/missing, reasons.failed is the only record."""
    sig = {"statusReason": None, "reasons": {"failed": ["relative volume 0.82x", "RSI 50.2", "cooldown"]}}
    reasons, source = ib.invalidation_reasons(sig)
    assert reasons == ["relative volume 0.82x", "RSI 50.2", "cooldown"]
    assert source == "reasons.failed"


def test_invalidation_reasons_handles_missing_reasons_key_gracefully():
    sig = {"statusReason": None}
    reasons, source = ib.invalidation_reasons(sig)
    assert reasons == []
    assert source == "reasons.failed"


def test_numeric_detail_for_lifecycle_category_reads_last_validation():
    sig = {
        "validations": [
            {"hard": [{"id": "liquidity", "ok": False, "detail": "liquidity=42.3"}]},
        ]
    }
    assert ib.numeric_detail_for_lifecycle_category(sig, "liquidity") == 42.3


def test_numeric_detail_for_lifecycle_category_none_when_no_validations():
    assert ib.numeric_detail_for_lifecycle_category({"validations": []}, "liquidity") is None
    assert ib.numeric_detail_for_lifecycle_category({}, "liquidity") is None


def test_build_report_data_aggregates_per_strategy_and_separates_operational():
    signals = [
        {
            "strategyId": "momentum_breakout_long",
            "status": "INVALIDATED",
            "statusReason": None,
            "reasons": {"failed": ["relative volume 0.30x", "RSI 58.6", "cooldown"]},
        },
        {
            "strategyId": "momentum_breakout_long",
            "status": "INVALIDATED",
            "statusReason": None,
            "reasons": {"failed": ["relative volume 0.45x", "cooldown"]},
        },
        {"strategyId": "momentum_breakout_long", "status": "CANDIDATE", "reasons": {}},
        {"strategyId": "mean_reversion", "status": "INVALIDATED", "statusReason": "htf_trend", "reasons": {}, "validations": []},
    ]
    data = ib.build_report_data(signals)
    mbl = data["perStrategy"]["momentum_breakout_long"]
    assert mbl["total"] == 3
    assert mbl["invalidatedCount"] == 2
    assert abs(mbl["invalidationRate"] - round(2 / 3, 4)) < 1e-9

    market_cats = {r["category"]: r for r in mbl["marketConditionReasons"]}
    op_cats = {r["category"]: r for r in mbl["operationalReasons"]}
    assert "relative volume" in market_cats
    assert market_cats["relative volume"]["count"] == 2
    assert market_cats["relative volume"]["distribution"]["min"] == 0.30
    assert market_cats["relative volume"]["distribution"]["max"] == 0.45
    assert "RSI" in market_cats
    assert "cooldown" in op_cats
    assert op_cats["cooldown"]["count"] == 2
    # cooldown must never leak into the market-condition ranking
    assert "cooldown" not in market_cats

    mr = data["perStrategy"]["mean_reversion"]
    assert mr["invalidatedCount"] == 1
    assert mr["reasonSource"] == {"statusReason": 1}
