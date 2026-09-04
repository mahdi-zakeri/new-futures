"""Overfitting/bias guards for scripts/pattern_discovery.py: minimum sample size, minimum
distinct symbols (rejected outright, not just flagged), walk-forward robustness, baseline
comparison, and the stacked-condition complexity/evidence-density flag. The script lives
outside apps/api but imports from it (same sys.path convention every scripts/*.py already
uses in reverse) — mirrored here so these guard functions get real pytest coverage."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

import pattern_discovery as pd  # noqa: E402


def _mk_firings(symbol: str, n: int, *, favorable_n: int, start_index: int = 100) -> list[pd.Firing]:
    """n firings on one symbol, spaced 10 bars apart (so walk-forward windows have room),
    the first `favorable_n` marked favorable."""
    out = []
    for i in range(n):
        out.append(
            pd.Firing(
                symbol=symbol,
                index=start_index + i * 10,
                ts_ms=1_700_000_000_000 + i * 36_000_000,
                forward_return=0.05 if i < favorable_n else -0.01,
                favorable=i < favorable_n,
            )
        )
    return out


def _mk_series(symbol: str, n_bars: int) -> list[pd.BarRecord]:
    return [pd.BarRecord(index=i, ts_ms=1_700_000_000_000 + i * 3_600_000, close=100.0, values={}) for i in range(n_bars)]


def _cond(field: str = "RSI", op: str = "<", value: object = 30) -> tuple:
    return (pd.Condition(field, op, value),)


def _default_kwargs(**overrides):
    kw = dict(min_sample_size=30, min_symbols=3, is_bars=180, oos_bars=60, baseline_multiple=1.5)
    kw.update(overrides)
    return kw


def test_min_sample_size_guard_rejects_thin_evidence():
    firings = _mk_firings("BTC_USDT", 10, favorable_n=8)  # well under 30
    series = {"BTC_USDT": _mk_series("BTC_USDT", 2000)}
    baseline = {"rate": 0.1, "n": 1000, "favorable": 100}
    cand = pd.evaluate_candidate(firings, _cond(), "LONG", baseline, series_by_symbol=series, **_default_kwargs())
    assert not cand.survives
    assert any("sample size" in r for r in cand.rejected_reasons)


def test_min_distinct_symbols_guard_rejects_single_symbol_pattern():
    """>=30 firings but all on one symbol must be rejected outright, not just flagged —
    per the task's explicit requirement."""
    firings = _mk_firings("BTC_USDT", 40, favorable_n=32)
    series = {"BTC_USDT": _mk_series("BTC_USDT", 2000)}
    baseline = {"rate": 0.1, "n": 1000, "favorable": 100}
    cand = pd.evaluate_candidate(firings, _cond(), "LONG", baseline, series_by_symbol=series, **_default_kwargs())
    assert not cand.survives
    assert any("distinct symbol" in r for r in cand.rejected_reasons)
    assert len(cand.symbols) == 1


def test_min_distinct_symbols_guard_passes_with_enough_symbols():
    """Same total N, spread across >=3 symbols, otherwise identical shape — the distinct-
    symbol guard specifically must not fire here (other guards may still apply)."""
    firings = (
        _mk_firings("BTC_USDT", 14, favorable_n=11)
        + _mk_firings("ETH_USDT", 13, favorable_n=10)
        + _mk_firings("SOL_USDT", 13, favorable_n=10)
    )
    series = {s: _mk_series(s, 2000) for s in ("BTC_USDT", "ETH_USDT", "SOL_USDT")}
    baseline = {"rate": 0.1, "n": 1000, "favorable": 100}
    cand = pd.evaluate_candidate(firings, _cond(), "LONG", baseline, series_by_symbol=series, **_default_kwargs())
    assert not any("distinct symbol" in r for r in cand.rejected_reasons)
    assert len(cand.symbols) == 3


def test_baseline_guard_rejects_edge_indistinguishable_from_baseline():
    """Win rate close to the unconditional baseline (does not clear baseline x1.5) must be
    rejected — reuses funnel_vs_baseline.py::verdict()'s gap-magnitude philosophy."""
    firings = (
        _mk_firings("BTC_USDT", 14, favorable_n=3)
        + _mk_firings("ETH_USDT", 14, favorable_n=3)
        + _mk_firings("SOL_USDT", 14, favorable_n=3)
    )  # win rate ~21%
    series = {s: _mk_series(s, 2000) for s in ("BTC_USDT", "ETH_USDT", "SOL_USDT")}
    baseline = {"rate": 0.20, "n": 1000, "favorable": 200}  # baseline x1.5 = 30% — 21% does not clear it
    cand = pd.evaluate_candidate(firings, _cond(), "LONG", baseline, series_by_symbol=series, **_default_kwargs())
    assert not cand.survives
    assert any("does not clear baseline" in r for r in cand.rejected_reasons)


def test_baseline_guard_passes_real_edge():
    firings = (
        _mk_firings("BTC_USDT", 14, favorable_n=12)
        + _mk_firings("ETH_USDT", 14, favorable_n=12)
        + _mk_firings("SOL_USDT", 14, favorable_n=12)
    )  # win rate ~86%
    series = {s: _mk_series(s, 2000) for s in ("BTC_USDT", "ETH_USDT", "SOL_USDT")}
    baseline = {"rate": 0.20, "n": 1000, "favorable": 200}
    cand = pd.evaluate_candidate(firings, _cond(), "LONG", baseline, series_by_symbol=series, **_default_kwargs())
    assert not any("does not clear baseline" in r for r in cand.rejected_reasons)


def test_complexity_flag_fires_on_thin_stacked_conditions_not_on_single_condition():
    """Same N=35 for both: a 1-condition candidate needs N>=30 (clears it, no flag); a
    3-condition candidate needs N>=90 under the same min_sample_size — flagged, not silently
    dropped, per the task's 'flag/deprioritize... rather than just showing win rate'."""
    firings = (
        _mk_firings("BTC_USDT", 12, favorable_n=10)
        + _mk_firings("ETH_USDT", 12, favorable_n=10)
        + _mk_firings("SOL_USDT", 11, favorable_n=9)
    )  # n=35
    series = {s: _mk_series(s, 2000) for s in ("BTC_USDT", "ETH_USDT", "SOL_USDT")}
    baseline = {"rate": 0.05, "n": 1000, "favorable": 50}

    single = pd.evaluate_candidate(firings, _cond("RSI", "<", 30), "LONG", baseline, series_by_symbol=series, **_default_kwargs())
    triple = pd.evaluate_candidate(
        firings,
        (pd.Condition("RSI", "<", 30), pd.Condition("relative_volume", ">=", 2.0), pd.Condition("trend", "=", "TREND_UP")),
        "LONG",
        baseline,
        series_by_symbol=series,
        **_default_kwargs(),
    )
    assert "LOW_EVIDENCE_FOR_COMPLEXITY" not in single.flags
    assert "LOW_EVIDENCE_FOR_COMPLEXITY" in triple.flags
    # The complexity flag is informational, not a rejection on its own.
    assert triple.complexity == 3


def test_walk_forward_windows_shape_matches_rolling_is_oos_pattern():
    """Mirrors backtest.py::walk_forward()'s own loop shape: windows roll forward by
    oos_bars, each covering is_bars then oos_bars, stopping once the series runs out."""
    windows = pd.walk_forward_windows(500, is_bars=180, oos_bars=60)
    assert windows[0] == (range(0, 180), range(180, 240))
    assert windows[1] == (range(60, 240), range(240, 300))
    for is_r, oos_r in windows:
        assert is_r.stop == oos_r.start
        assert oos_r.stop <= 500


def test_find_firings_and_baseline_rate_on_synthetic_signal():
    """End-to-end (minus real klines/compute_features): a field that's genuinely below
    threshold precedes a favorable move more often than the unconditional baseline."""
    series: dict[str, list[pd.BarRecord]] = {}
    for sym in ("AAA_USDT", "BBB_USDT", "CCC_USDT"):
        recs = []
        price = 100.0
        for i in range(200):
            rsi_val = 20.0 if i % 10 == 0 else 55.0  # occasional oversold reading
            recs.append(pd.BarRecord(index=i, ts_ms=i, close=price, values={"RSI": rsi_val}))
            price *= 1.01 if i % 10 == 0 else 1.0009  # bigger forward pop right after oversold reading
        series[sym] = recs

    cond = (pd.Condition("RSI", "<", 30),)
    firings = pd.find_firings(series, cond, direction="LONG", forward_bars=3, favorable_return=0.01)
    baseline = pd.baseline_rate(series, direction="LONG", forward_bars=3, favorable_return=0.01)
    assert len(firings) > 0
    win_rate = sum(1 for f in firings if f.favorable) / len(firings)
    assert win_rate > baseline["rate"]


def test_insufficient_forward_bars_are_not_guessed():
    """A firing near the end of a series with no room for the forward horizon must not be
    included — fail closed, do not guess a forward return."""
    series = {"BTC_USDT": [pd.BarRecord(index=i, ts_ms=i, close=100.0, values={"RSI": 20.0}) for i in range(5)]}
    firings = pd.find_firings(series, (pd.Condition("RSI", "<", 30),), direction="LONG", forward_bars=10, favorable_return=0.01)
    assert firings == []
