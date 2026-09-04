"""Signal validation & lifecycle engine. Deterministic; no ML."""

from app.trading.lifecycle import (
    ACTIVE,
    AMBIGUOUS_EXIT,
    CREATED,
    EXPIRED,
    FAILED,
    INVALIDATED,
    SL_HIT,
    TP1_HIT,
    TP_FINAL_HIT,
    TRIGGERED,
    WAITING_ENTRY,
    apply_position,
    apply_signal,
    attach_lifecycle,
    market_event,
)
from app.trading.lifecycle_hits import only_risk_reducing_stop, r_multiple, resolve_bar_exit, trailing_stop
from app.trading.lifecycle_policy import LifecyclePolicy
from app.trading.paper import empty_book, on_signal
from app.trading.risk import RiskConfig


def _sig(**kw):
    row = {
        "id": "s1",
        "symbol": "BTC_USDT",
        "direction": "LONG",
        "status": CREATED,
        "entry": 100_000.0,
        "stopLoss": 98_500.0,
        "takeProfit": 103_000.0,
        "createdAt": 1_000_000.0,
        "confidenceScore": 80.0,
        "featuresAtSignal": {"ATR": 800.0, "close": 100_000.0},
        "session": "LONDON",
    }
    row.update(kw)
    return attach_lifecycle(row, LifecyclePolicy())


def _snap():
    return {
        "values": {"ATR": 800.0, "relative_volume": 2.0, "spread_percentage": 0.01, "close": 100_000.0},
        "liquidityScore": 80.0,
        "primaryRegime": "TREND_UP",
        "mtf": {"perTimeframe": {"1h": "TREND_UP"}},
        "sessions": ["LONDON"],
        "scores": {"momentum": 70, "volume": 70, "volatility": 50},
        "intel": {"fundingRate": 0.0001},
    }


def _pol(**kw) -> LifecyclePolicy:
    base = dict(max_data_age_s=9_999, validation_interval_s=0, entry_chase_atr=10)
    base.update(kw)
    return LifecyclePolicy(**base)


def test_created_arms_waiting_without_fill():
    sig = _sig()
    ev = market_event(kind="candle", last=99_000.0, high=99_000.0, low=98_900.0, ts=1_000_010.0, event_id="a", data_age_s=1)
    apply_signal(sig, ev, _snap(), _pol())
    assert sig["status"] == WAITING_ENTRY
    assert sig["validations"]


def test_long_stop_entry_triggers():
    sig = _sig(status=WAITING_ENTRY)
    ev = market_event(kind="tick", last=100_050.0, ts=1_000_020.0, event_id="b", data_age_s=1)
    apply_signal(sig, ev, _snap(), _pol())
    assert sig["status"] == TRIGGERED
    assert sig["triggerPrice"] == 100_050.0
    assert sig["expectedEntry"] == 100_000.0
    assert sig["entrySlippagePct"] > 0


def test_short_stop_entry_and_sl_tp_symmetry():
    snap = _snap()
    snap["mtf"] = {"perTimeframe": {"1h": "TREND_DOWN"}}
    snap["primaryRegime"] = "TREND_DOWN"
    sig = _sig(direction="SHORT", entry=100_000.0, stopLoss=101_500.0, takeProfit=97_000.0, status=WAITING_ENTRY)
    apply_signal(sig, market_event(kind="tick", last=99_900.0, ts=1_000_020.0, event_id="sh", data_age_s=1), snap, _pol())
    assert sig["status"] == TRIGGERED
    pos = {
        "id": "pos_s1",
        "signalId": "s1",
        "direction": "SHORT",
        "qty": 1.0,
        "qtyInitial": 1.0,
        "entry": 99_900.0,
        "stopLoss": 101_500.0,
        "initialStop": 101_500.0,
        "openedAt": 1_000_020.0,
    }
    sig["status"] = ACTIVE
    apply_position(
        sig,
        pos,
        market_event(kind="candle", last=102_000.0, high=102_000.0, low=99_000.0, ts=1_000_030.0, event_id="ssl"),
        _snap(),
        _pol(hit_mode="CANDLE_MODE"),
    )
    assert sig["status"] == SL_HIT


def test_long_tp_and_sl():
    sig = _sig(status=ACTIVE)
    pos = {
        "id": "p",
        "direction": "LONG",
        "qty": 1.0,
        "qtyInitial": 1.0,
        "entry": 100_000.0,
        "stopLoss": 98_500.0,
        "initialStop": 98_500.0,
        "openedAt": 1_000_000.0,
    }
    apply_position(
        sig,
        pos,
        market_event(kind="candle", last=103_100.0, high=103_200.0, low=100_100.0, ts=1_000_040.0, event_id="tp"),
        None,
        _pol(hit_mode="CANDLE_MODE", tp1_fraction=0.99, tp2_fraction=0.995, tp_final_action="close"),
    )
    assert sig["status"] in (TP_FINAL_HIT, TP1_HIT)


def test_same_candle_tp_sl_is_ambiguous_conservative():
    hit = resolve_bar_exit(
        "LONG",
        110.0,
        90.0,
        105.0,
        stop=95.0,
        tps=[("tp_final", 108.0)],
        ambiguity_policy="CONSERVATIVE",
        gap_fill_mode="level",
    )
    assert hit["ambiguous"] is True
    assert hit["sl"] is True
    assert hit["fillReason"] == "AMBIGUOUS_EXIT"
    sig = _sig(status=ACTIVE, takeProfitFinal=108.0, stopLoss=95.0, entry=100.0)
    pos = {
        "id": "p",
        "direction": "LONG",
        "qty": 1.0,
        "qtyInitial": 1.0,
        "entry": 100.0,
        "stopLoss": 95.0,
        "initialStop": 95.0,
        "openedAt": 1.0,
    }
    apply_position(
        sig,
        pos,
        market_event(kind="candle", last=105.0, high=110.0, low=90.0, ts=2.0, event_id="amb"),
        None,
        _pol(hit_mode="CANDLE_MODE"),
    )
    assert sig["status"] == AMBIGUOUS_EXIT
    assert (sig.get("outcome") or {}).get("exitReason") == "AMBIGUOUS_EXIT"


def test_lower_tf_resolves_ambiguity():
    hit = resolve_bar_exit(
        "LONG",
        110.0,
        90.0,
        105.0,
        stop=95.0,
        tps=[("tp_final", 108.0)],
        lower_bars=[{"high": 109.0, "low": 101.0}, {"high": 104.0, "low": 90.0}],
    )
    assert hit["ambiguous"] is False
    assert hit["tps"] == ["tp_final"]
    assert hit["resolvedBy"] == "lower_tf"


def test_expire_before_entry_is_not_failed():
    sig = _sig(createdAt=1_000_000.0, expiresAt=1_000_010.0)
    apply_signal(sig, market_event(kind="tick", last=99_990.0, ts=1_000_020.0, event_id="ex", data_age_s=1), _snap(), _pol(signal_max_age_s=10))
    assert sig["status"] == EXPIRED
    assert (sig.get("outcome") or {}).get("label") == "EXPIRED"


def test_hard_invalidation_and_decay():
    sig = _sig(status=WAITING_ENTRY, createdAt=1_000_000.0)
    snap = _snap()
    snap["mtf"] = {"perTimeframe": {"1h": "TREND_DOWN"}}
    snap["primaryRegime"] = "TREND_DOWN"
    apply_signal(sig, market_event(kind="candle", last=100_000.0, ts=1_000_030.0, event_id="inv", data_age_s=1), snap, _pol())
    assert sig["status"] == INVALIDATED
    sig2 = _sig(status=WAITING_ENTRY, createdAt=1_000_000.0, initialRuleScore=50.0)
    apply_signal(
        sig2,
        market_event(kind="candle", last=99_000.0, high=99_000.0, low=98_900.0, ts=1_001_700.0, event_id="dec", data_age_s=1),
        _snap(),
        _pol(signal_max_age_s=1800, decay_factor=80, invalidation_threshold=40),
    )
    assert sig2["status"] in (INVALIDATED, WAITING_ENTRY, EXPIRED)


def test_duplicate_market_event_idempotent():
    sig = _sig()
    ev = market_event(kind="candle", last=99_000.0, high=99_000.0, low=98_900.0, ts=1_000_010.0, event_id="dup", data_age_s=1)
    apply_signal(sig, ev, _snap(), _pol())
    n = len(sig["events"])
    apply_signal(sig, ev, _snap(), _pol())
    assert len(sig["events"]) == n


def test_gap_through_sl_uses_last():
    hit = resolve_bar_exit("LONG", 90.0, 90.0, 90.0, stop=95.0, tps=[("tp_final", 108.0)], gap_fill_mode="last")
    assert hit["sl"] is True
    assert hit["fillPrice"] == 90.0
    assert hit["ambiguous"] is False


def test_partial_tp_then_sl():
    sig = _sig(status=ACTIVE)
    pos = {
        "id": "p",
        "direction": "LONG",
        "qty": 10.0,
        "qtyInitial": 10.0,
        "entry": 100_000.0,
        "stopLoss": 98_500.0,
        "initialStop": 98_500.0,
        "openedAt": 1_000_000.0,
    }
    apply_position(
        sig,
        pos,
        market_event(kind="candle", last=101_600.0, high=101_600.0, low=100_100.0, ts=1_000_050.0, event_id="t1"),
        None,
        _pol(hit_mode="CANDLE_MODE"),
    )
    assert sig["status"] == TP1_HIT
    assert pos["tp1Done"] is True
    assert pos["qty"] < 10
    apply_position(
        sig,
        pos,
        market_event(kind="candle", last=98_400.0, high=100_000.0, low=98_400.0, ts=1_000_060.0, event_id="sl2"),
        None,
        _pol(hit_mode="CANDLE_MODE"),
    )
    assert sig["status"] == SL_HIT
    assert (sig.get("outcome") or {}).get("label") in ("PARTIAL_WIN", "PARTIAL_LOSS", "BREAKEVEN", "LOSS")


def test_all_signal_tps_lock_stop_and_trail_runner():
    sig = _sig(status=ACTIVE)
    pos = {
        "id": "p",
        "direction": "LONG",
        "qty": 10.0,
        "qtyInitial": 10.0,
        "entry": 100_000.0,
        "stopLoss": 98_500.0,
        "initialStop": 98_500.0,
        "openedAt": 1_000_000.0,
    }
    pol = _pol(hit_mode="CANDLE_MODE", trail_kind="atr", tp_final_action="trail", lock_stop_on_tp=True)
    apply_position(
        sig,
        pos,
        market_event(kind="candle", last=103_100.0, high=103_200.0, low=100_100.0, ts=1_000_040.0, event_id="alltp"),
        None,
        pol,
    )
    assert pos["tp1Done"] is True
    assert pos["tp2Done"] is True
    assert pos["tpFinalDone"] is True
    assert not pos.get("closed")
    assert abs(pos["qty"] - 4.0) < 1e-9
    assert pos["stopLoss"] >= float(sig["takeProfit2"]) - 1e-6
    locked = float(pos["stopLoss"])
    apply_position(
        sig,
        pos,
        market_event(kind="candle", last=locked - 50.0, high=locked + 10.0, low=locked - 50.0, ts=1_000_050.0, event_id="trailsl"),
        None,
        pol,
    )
    assert sig["status"] == SL_HIT
    assert pos.get("closed") is True
    assert (sig.get("outcome") or {}).get("label") in ("PARTIAL_WIN", "WIN", "BREAKEVEN")


def test_stop_never_moves_backwards():
    assert only_risk_reducing_stop("LONG", 100.0, 99.0) == 100.0
    assert only_risk_reducing_stop("LONG", 100.0, 101.0) == 101.0
    assert only_risk_reducing_stop("SHORT", 100.0, 101.0) == 100.0
    nxt = trailing_stop("LONG", kind="atr", current_stop=99.0, extreme=110.0, atr=2.0, mult=2.0, pct=0.0, swing=None)
    assert nxt >= 99.0


def test_r_mfe_mae_long_short():
    assert abs(r_multiple("LONG", 100.0, 90.0, 120.0) - 2.0) < 1e-9
    assert abs(r_multiple("SHORT", 100.0, 110.0, 80.0) - 2.0) < 1e-9
    sig = _sig(status=ACTIVE)
    pos = {
        "id": "p",
        "direction": "LONG",
        "qty": 1.0,
        "qtyInitial": 1.0,
        "entry": 100_000.0,
        "stopLoss": 98_500.0,
        "initialStop": 98_500.0,
        "openedAt": 1_000_000.0,
    }
    apply_position(
        sig,
        pos,
        market_event(kind="candle", last=101_000.0, high=102_000.0, low=99_500.0, ts=1_000_070.0, event_id="mfe"),
        None,
        _pol(hit_mode="CANDLE_MODE"),
    )
    assert pos["maxFavorableR"] > 0
    assert pos["maxAdverseR"] < 0


def test_mae_kill_is_failed_not_expired():
    sig = _sig(status=ACTIVE)
    pos = {
        "id": "p",
        "direction": "LONG",
        "qty": 1.0,
        "qtyInitial": 1.0,
        "entry": 100_000.0,
        "stopLoss": 90_000.0,
        "initialStop": 90_000.0,
        "openedAt": 1_000_000.0,
    }
    apply_position(
        sig,
        pos,
        market_event(kind="candle", last=99_000.0, high=100_000.0, low=99_000.0, ts=1_000_080.0, event_id="mae"),
        None,
        _pol(hit_mode="CANDLE_MODE", max_mae_R=0.05),
    )
    assert sig["status"] == FAILED
    assert (sig.get("outcome") or {}).get("exitReason") == "MAE_LIMIT"


def test_stale_data_does_not_validate():
    sig = _sig()
    apply_signal(
        sig,
        market_event(kind="candle", last=99_990.0, ts=1_000_010.0, event_id="stale", data_age_s=500),
        _snap(),
        _pol(max_data_age_s=30),
    )
    assert sig["status"] in (CREATED, "VALIDATING")
    assert sig.get("dataStale") is True


def test_paper_fill_from_triggered():
    book = empty_book(10_000)
    sig = _sig(status=TRIGGERED, positionSize=0.01)
    on_signal(book, sig, 100_000.0, RiskConfig())
    assert sig["status"] == ACTIVE
    assert book["openCount"] == 1
    on_signal(book, sig, 100_000.0, RiskConfig())
    assert book["openCount"] == 1


def _trail_fixture():
    """Active long, TPs out of reach, already past trail_after_R / break_even_R."""
    sig = _sig(
        status=ACTIVE,
        takeProfit=200_000.0,
        takeProfit1=200_000.0,
        takeProfit2=200_000.0,
        takeProfitFinal=200_000.0,
        featuresAtSignal={"ATR": 800.0, "close": 100_000.0},
    )
    pos = {
        "id": "p",
        "direction": "LONG",
        "qty": 1.0,
        "qtyInitial": 1.0,
        "entry": 100_000.0,
        "stopLoss": 98_500.0,
        "initialStop": 98_500.0,
        "openedAt": 1_000_000.0,
        "tp1Done": False,
        "tp2Done": False,
        "tpFinalDone": False,
    }
    snap = {
        "values": {"ATR": 800.0, "close": 102_000.0},
        "mtf": {"perTimeframeValues": {"15m": {"ATR": 800.0}, "4h": {"ATR": 1_500.0}}},
    }
    ev = market_event(kind="candle", last=102_000.0, high=102_000.0, low=101_000.0, ts=1_000_080.0, event_id="trailatr")
    return sig, pos, snap, ev


def test_trail_atr_timeframe_none_matches_legacy_snapshot_atr():
    """Default / explicit None must keep today's snap['values']['ATR'] lookup."""
    sig_a, pos_a, snap, ev = _trail_fixture()
    sig_b, pos_b, _, _ = _trail_fixture()
    pol_legacy = _pol(hit_mode="CANDLE_MODE", trail_kind="atr", trail_after_R=1.0, break_even_R=99.0)
    pol_none = _pol(
        hit_mode="CANDLE_MODE",
        trail_kind="atr",
        trail_after_R=1.0,
        break_even_R=99.0,
        trail_atr_timeframe=None,
    )
    apply_position(sig_a, pos_a, ev, snap, pol_legacy)
    apply_position(sig_b, pos_b, ev, snap, pol_none)
    assert pos_a["stopLoss"] == pos_b["stopLoss"]
    assert pos_a["stopLoss"] > 98_500.0


def test_trail_atr_timeframe_4h_uses_htf_not_entry_atr():
    sig_entry, pos_entry, snap, ev = _trail_fixture()
    sig_htf, pos_htf, _, _ = _trail_fixture()
    common = dict(hit_mode="CANDLE_MODE", trail_kind="atr", trail_after_R=1.0, break_even_R=99.0)
    apply_position(sig_entry, pos_entry, ev, snap, _pol(**common, trail_atr_timeframe=None))
    apply_position(sig_htf, pos_htf, ev, snap, _pol(**common, trail_atr_timeframe="4h"))
    assert pos_htf["stopLoss"] < pos_entry["stopLoss"]
    # LONG ATR trail: extreme - ATR*mult. Larger 4h ATR → lower (wider) stop, still above initial SL.
    extreme = 102_000.0
    assert abs(pos_htf["stopLoss"] - (extreme - 1_500.0 * 2.0)) < 1e-6
    assert abs(pos_entry["stopLoss"] - (extreme - 800.0 * 2.0)) < 1e-6
