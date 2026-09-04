"""Per-trade lesson tags — synthetic hit/miss cases per tag, plus a reconciliation check that
the per-trade REVENGE_SIZE dimension-triggers sum to exactly what behavior.py's aggregate
`revenge` counter would produce (both now call the same lessons.py predicate)."""

from __future__ import annotations

from app.trading.performance.behavior import behavior_analytics
from app.trading.performance.lessons import (
    cut_winner_early,
    held_loser,
    poor_planned_rr,
    revenge_size_reasons,
    tag_lessons,
)
from app.trading.performance.rr import rr_analytics


def _trade(**kw):
    base = {
        "id": "t",
        "win": None,
        "maxFavorableR": None,
        "maxAdverseR": None,
        "realizedR": None,
        "plannedRr": None,
        "quantity": 1.0,
        "leverage": 1.0,
        "entryTime": 0,
        "exitTime": 100,
    }
    base.update(kw)
    return base


# ---- cut_winner_early ----


def test_cut_winner_early_hits():
    t = _trade(win=True, maxFavorableR=2.0, realizedR=0.5)
    hit = cut_winner_early(t)
    assert hit is not None
    assert hit["maxFavorableR"] == 2.0
    assert hit["captureFraction"] == 0.25


def test_cut_winner_early_misses_below_mfe_threshold():
    assert cut_winner_early(_trade(win=True, maxFavorableR=1.0, realizedR=0.1)) is None


def test_cut_winner_early_misses_when_capture_high_enough():
    assert cut_winner_early(_trade(win=True, maxFavorableR=2.0, realizedR=1.5)) is None


def test_cut_winner_early_misses_on_loss():
    assert cut_winner_early(_trade(win=False, maxFavorableR=2.0, realizedR=0.1)) is None


def test_cut_winner_early_misses_missing_fields():
    assert cut_winner_early(_trade(win=True, maxFavorableR=None, realizedR=0.1)) is None


# ---- held_loser ----


def test_held_loser_hits():
    hit = held_loser(_trade(win=False, maxAdverseR=1.5))
    assert hit is not None
    assert hit["maxAdverseR"] == 1.5


def test_held_loser_misses_below_threshold():
    assert held_loser(_trade(win=False, maxAdverseR=1.0)) is None


def test_held_loser_misses_on_win():
    assert held_loser(_trade(win=True, maxAdverseR=2.0)) is None


def test_held_loser_misses_missing_mae():
    assert held_loser(_trade(win=False, maxAdverseR=None)) is None


# ---- revenge_size_reasons ----


def test_revenge_size_hits_on_quantity_jump():
    prev = _trade(win=False, quantity=1.0, leverage=2.0)
    cur = _trade(win=None, quantity=1.3, leverage=2.0)
    reasons = revenge_size_reasons(prev, cur)
    assert len(reasons) == 1
    assert reasons[0]["dimension"] == "quantity"


def test_revenge_size_hits_on_leverage_jump():
    prev = _trade(win=False, quantity=1.0, leverage=2.0)
    cur = _trade(win=None, quantity=1.0, leverage=3.0)
    reasons = revenge_size_reasons(prev, cur)
    assert len(reasons) == 1
    assert reasons[0]["dimension"] == "leverage"


def test_revenge_size_hits_both_dimensions():
    prev = _trade(win=False, quantity=1.0, leverage=2.0)
    cur = _trade(win=None, quantity=1.3, leverage=3.0)
    reasons = revenge_size_reasons(prev, cur)
    assert {r["dimension"] for r in reasons} == {"quantity", "leverage"}


def test_revenge_size_misses_below_threshold():
    prev = _trade(win=False, quantity=1.0, leverage=2.0)
    cur = _trade(win=None, quantity=1.1, leverage=2.1)
    assert revenge_size_reasons(prev, cur) == []


def test_revenge_size_misses_when_prev_was_a_win():
    prev = _trade(win=True, quantity=1.0, leverage=2.0)
    cur = _trade(win=None, quantity=5.0, leverage=5.0)
    assert revenge_size_reasons(prev, cur) == []


# ---- poor_planned_rr ----


def test_poor_planned_rr_hits():
    hit = poor_planned_rr(_trade(plannedRr=0.5))
    assert hit is not None
    assert hit["plannedRr"] == 0.5


def test_poor_planned_rr_misses_at_or_above_threshold():
    assert poor_planned_rr(_trade(plannedRr=1.0)) is None
    assert poor_planned_rr(_trade(plannedRr=1.5)) is None


def test_poor_planned_rr_misses_missing():
    assert poor_planned_rr(_trade(plannedRr=None)) is None


# ---- tag_lessons ----


def test_tag_lessons_clean_when_nothing_fires():
    trades = [_trade(id="a", win=True, maxFavorableR=0.5, realizedR=0.4, plannedRr=2.0)]
    tagged = tag_lessons(trades)
    tags = [x["tag"] for x in tagged[0]["lessons"]]
    assert tags == ["CLEAN"]


def test_tag_lessons_can_carry_multiple_tags():
    prev = _trade(id="p", win=False, quantity=1.0, leverage=1.0)
    cur = _trade(id="c", win=False, maxAdverseR=2.0, plannedRr=0.5, quantity=2.0, leverage=1.0)
    tagged = tag_lessons([prev, cur])
    tags = {x["tag"] for x in tagged[1]["lessons"]}
    assert tags == {"HELD_LOSER", "REVENGE_SIZE", "POOR_PLANNED_RR"}
    for lesson in tagged[1]["lessons"]:
        assert lesson["sentence"]
        assert "Treat as a review cue, not a diagnosis." in lesson["sentence"]


def test_tag_lessons_first_trade_cannot_be_revenge_size():
    trades = [_trade(id="only", win=False, quantity=99.0, leverage=99.0)]
    tagged = tag_lessons(trades)
    tags = [x["tag"] for x in tagged[0]["lessons"]]
    assert "REVENGE_SIZE" not in tags


# ---- reconciliation: per-trade tagging must never drift from the aggregate formulas ----


def _synthetic_trades():
    trades = []
    # Alternate win/loss with values that hit every predicate at least once, including one
    # trade that double-triggers revenge (both quantity AND leverage jump).
    rows = [
        dict(id="0", win=True, maxFavorableR=2.0, realizedR=1.8, plannedRr=2.0, quantity=1.0, leverage=2.0),
        dict(id="1", win=False, maxAdverseR=1.5, plannedRr=0.8, quantity=1.0, leverage=2.0),
        # after a loss: both qty and leverage jump >=25% -> double-triggers revenge
        dict(id="2", win=True, maxFavorableR=2.0, realizedR=0.2, plannedRr=1.5, quantity=2.0, leverage=3.0),
        dict(id="3", win=False, maxAdverseR=2.0, plannedRr=1.5, quantity=2.0, leverage=3.0),
        # after a loss: only qty jumps
        dict(id="4", win=True, maxFavorableR=0.5, realizedR=0.5, plannedRr=1.5, quantity=3.0, leverage=3.0),
    ]
    for i, r in enumerate(rows):
        r["entryTime"] = i * 1000
        r["exitTime"] = i * 1000 + 500
        trades.append(_trade(**r))
    return trades


def test_reconciliation_cut_winners_and_hold_losers_match_rr_analytics():
    trades = _synthetic_trades()
    tagged = tag_lessons(trades)
    tagged_cut = sum(1 for t in tagged for lesson in t["lessons"] if lesson["tag"] == "CUT_WINNER_EARLY")
    tagged_held = sum(1 for t in tagged for lesson in t["lessons"] if lesson["tag"] == "HELD_LOSER")

    rr = rr_analytics(trades, min_sample=1)
    assert tagged_cut == rr["cutWinnersEarlyCount"]
    assert tagged_held == rr["holdLosersBeyondRiskCount"]


def test_reconciliation_revenge_size_dimension_count_matches_behavior_aggregate():
    trades = _synthetic_trades()

    # Per-dimension trigger count (what behavior.py's aggregate `revenge` counter sums to),
    # computed independently here from the same shared function to prove it isn't hardcoded.
    dimension_triggers = 0
    for i in range(1, len(trades)):
        dimension_triggers += len(revenge_size_reasons(trades[i - 1], trades[i]))

    beh = behavior_analytics(trades, min_sample=1)
    revenge_pattern = next(p for p in beh["patterns"] if p["kind"] == "revenge_sizing")
    assert dimension_triggers == revenge_pattern["count"]
    assert dimension_triggers == 3  # trade 2: qty+lev (2), trade 4: qty only (1)

    # Per-trade REVENGE_SIZE tag count is <= the dimension-trigger count, and strictly less
    # here because trade "2" double-triggers (both dimensions) but only carries ONE tag.
    tagged = tag_lessons(trades)
    tagged_revenge_trades = sum(1 for t in tagged if any(l["tag"] == "REVENGE_SIZE" for l in t["lessons"]))
    assert tagged_revenge_trades == 2  # trades "2" and "4"
    assert tagged_revenge_trades < dimension_triggers
