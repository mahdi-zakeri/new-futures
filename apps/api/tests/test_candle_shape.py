"""app/trading/candle_shape.py — the shared classifier both rolling.py and the candle
drill-down explorer's /candle-shapes route import (never a second hammer/doji definition).
Confirms annotate_candle()'s output matches what rolling.py's own tests already established
(see test_activity_rolling.py) — this file exercises the shared module directly."""

from __future__ import annotations

from app.trading.candle_shape import annotate_candle, candle_direction, candle_shape, combined_label, trend_context
from app.trading.features import wick_pcts


def test_candle_direction():
    assert candle_direction(100.0, 101.0) == "BULLISH"
    assert candle_direction(100.0, 99.0) == "BEARISH"
    assert candle_direction(100.0, 100.0) == "FLAT"


def test_annotate_candle_matches_wick_pcts_exactly():
    o, h, low, c = 100.0, 101.2, 97.0, 101.0
    result = annotate_candle(o, h, low, c, [c], 0, doji_body_pct=0.05, hammer_max_body_pct=0.30, hammer_min_shadow_to_body=2.0, hammer_max_opposite_shadow_pct=0.10, trend_lookback_bars=5, trend_min_change_pct=0.001)
    body, upper, lower = wick_pcts(o, h, low, c)
    assert result["bodyPct"] == round(body, 4)
    assert result["upperShadowPct"] == round(upper, 4)
    assert result["lowerShadowPct"] == round(lower, 4)


def test_annotate_candle_doji_ratios_none_not_fabricated():
    result = annotate_candle(100.0, 101.0, 99.0, 100.0, [100.0], 0, doji_body_pct=0.05, hammer_max_body_pct=0.30, hammer_min_shadow_to_body=2.0, hammer_max_opposite_shadow_pct=0.10, trend_lookback_bars=5, trend_min_change_pct=0.001)
    assert result["isDoji"] is True
    assert result["shape"] == "DOJI"
    assert result["upperToBody"] is None
    assert result["lowerToBody"] is None
    assert result["totalShadowToBody"] is None


def test_annotate_candle_hammer_plus_downtrend_yields_hammer_label():
    closes = [100.0 - i for i in range(5)] + [95.9]
    result = annotate_candle(94.9, 96.1, 91.9, 95.9, closes, 5, doji_body_pct=0.05, hammer_max_body_pct=0.30, hammer_min_shadow_to_body=2.0, hammer_max_opposite_shadow_pct=0.10, trend_lookback_bars=5, trend_min_change_pct=0.001)
    assert result["shape"] == "HAMMER_SHAPE"
    assert result["trendContext"] == "TREND_DOWN"
    assert result["label"] == "HAMMER"


def test_trend_context_unknown_without_enough_history():
    assert trend_context([100.0, 101.0], 1, lookback_bars=5, min_change_pct=0.001) == "UNKNOWN"


def test_combined_label_none_when_trend_unknown_or_range():
    assert combined_label("HAMMER_SHAPE", "UNKNOWN") is None
    assert combined_label("HAMMER_SHAPE", "RANGE") is None
    assert combined_label("NORMAL", "TREND_DOWN") is None


def test_candle_shape_marubozu_is_normal():
    body, upper, lower = wick_pcts(100.0, 105.0, 100.0, 105.0)
    assert candle_shape(body, upper, lower, doji_body_pct=0.05, hammer_max_body_pct=0.30, hammer_min_shadow_to_body=2.0, hammer_max_opposite_shadow_pct=0.10) == "NORMAL"


# ---- Candle drill-down explorer routes: pure annotation, no upstream fetch ----


def test_candle_drill_config_route_returns_configured_chain():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as tc:
        r = tc.get("/api/v1/trading/candle-drill/config")
    assert r.status_code == 200
    chain = r.json()["chain"]
    assert chain == ["Week1", "Day1", "Hour4", "Min60", "Min15", "Min5", "Min1"]


def test_candle_shapes_route_annotates_without_any_upstream_call():
    """No get_client/OurbitClient dependency on this route at all (confirmed by inspecting its
    signature — it takes only the request body) — this test's own success without any client
    fixture/mock configured is itself proof it's pure computation over the request body."""
    from fastapi.testclient import TestClient

    from app.main import app

    bars = [
        {"t": 0, "o": 100.0, "h": 101.2, "l": 97.0, "c": 101.0},
        {"t": 1, "o": 100.0, "h": 101.0, "l": 99.0, "c": 100.0},
    ]
    with TestClient(app) as tc:
        r = tc.post("/api/v1/trading/candle-shapes", json={"bars": bars})
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 2
    assert items[0]["shape"] == "HAMMER_SHAPE"
    assert items[1]["isDoji"] is True
    assert items[1]["shape"] == "DOJI"
