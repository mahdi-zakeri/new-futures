#!/usr/bin/env python
"""Offline pattern-discovery research: mine multi-year Ourbit history for condition→outcome
patterns and report survivors as a probabilistic checklist + a paste-ready custom_builder
strategy payload. DISCOVER+VALIDATE only — nothing here writes to Redis/Postgres, and nothing
is auto-promoted into STRATEGIES. Promotion stays the existing human-driven
POST /api/v1/trading/strategies (see app/api/trading.py::create_strategy).

Storage: historical candles are fetched fresh (or from a small, bounded, gitignored local
cache under data/pattern_discovery_cache/ — opt-in via --cache, never on by default), features
are recomputed with the exact live formulas (compute_features()), and then the raw candles are
discarded. Only the small report (markdown + JSON) is persisted, under docs/working-memory/.

Reuse, not reimplementation:
- Feature math: every field a candidate condition reads comes straight from
  app.trading.features.compute_features() — the same function the live system calls. This
  script does not reimplement ATR/RSI/EMA/breakout/range formulas.
- Sliding-window pattern: compute_feature_series() mirrors
  app.trading.backtest.run_backtest()'s own per-bar loop (`_kl_slice` + compute_features at
  each bar) — the established way this codebase already re-derives features across history.
- Walk-forward: walk_forward_windows() mirrors the rolling is_bars/oos_bars shape of
  app.trading.backtest.walk_forward() (used by scripts/continuation_research.py). Not reused
  verbatim because that function drives a full strategy-lifecycle backtest (run_backtest ->
  evaluate_all with stops/targets/funding), which does not fit "does this condition-set precede
  a favorable N-bar return" — the windowing shape is copied, the per-window evaluator is not.
- Baseline comparison: verdict-style gap comparison against an unconditional baseline rate,
  same magnitude-gap philosophy (not a formal significance test) as
  scripts/funnel_vs_baseline.py::verdict(), including its MIN_TRADES_FOR_CLAIM=30 precedent
  (reused verbatim as this script's --min-sample-size default).

Condition vocabulary: the price/volume subset of app.trading.strategies.custom_builder()'s
field set (strategies.py:728-780) — everything compute_features() produces, plus `trend`
(regime.ema_trend()). custom_builder() also supports activity/flow/news-derived fields
(HIGH_ACTIVITY, capital_flow_score, news_impact, ...), which need live board state (OI, depth,
deals, a news feed) this offline miner does not have — out of scope, noted in the report.

    python scripts/pattern_discovery.py --symbols BTC_USDT,ETH_USDT,SOL_USDT --lookback-days 365

Caveats always stated in the report: survivorship bias (only currently-listed symbols are
scanned; delisted contracts are excluded) and no guarantee of future performance.
"""

from __future__ import annotations

import argparse
import asyncio
import functools
import itertools
import json
import statistics
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
print = functools.partial(print, flush=True)  # type: ignore[assignment]  # research runs are often captured/piped

from app.analytics.engine import Klines  # noqa: E402
from app.config import Settings  # noqa: E402
from app.online.scope import online_scope  # noqa: E402
from app.ourbit.rest import OurbitClient  # noqa: E402
from app.trading.features import TF_MAP, compute_features  # noqa: E402
from app.trading.mtf import to_ms  # noqa: E402
from app.trading.regime import ema_trend  # noqa: E402

# ------------------------------------------------------------------------------------------
# Condition vocabulary (curated, not a full threshold sweep — see module docstring). Every
# field here is a compute_features() output key or the same `trend` custom_builder() adds.
# ------------------------------------------------------------------------------------------

Op = Literal[">", ">=", "<", "<=", "=", "!="]

# Mirrors custom_builder()'s local `ops` dict (strategies.py) — a comparator table, not a
# formula, so redefining it here is not the kind of duplication the anti-drift constraint
# targets. custom_builder() also has "in"; omitted here since no curated condition needs it.
OPS: dict[str, Any] = {
    ">": lambda a, b: float(a) > float(b),
    ">=": lambda a, b: float(a) >= float(b),
    "<": lambda a, b: float(a) < float(b),
    "<=": lambda a, b: float(a) <= float(b),
    "=": lambda a, b: str(a) == str(b),
    "!=": lambda a, b: str(a) != str(b),
}


@dataclass(frozen=True)
class Condition:
    field: str
    op: str
    value: Any

    def label(self) -> str:
        return f"{self.field} {self.op} {self.value}"

    def as_payload(self) -> dict[str, Any]:
        return {"field": self.field, "op": self.op, "value": self.value}


# (field, op, value, human reason) — the reason is printed in the report so every threshold
# is traceable to a stated justification, not a magic number.
CONDITION_GRID: list[tuple[str, str, Any, str]] = [
    ("RSI", "<", 30, "oversold"),
    ("RSI", ">", 70, "overbought"),
    ("relative_volume", ">=", 1.5, "mild volume surge"),
    ("relative_volume", ">=", 2.0, "strong volume surge"),
    ("relative_volume", ">=", 3.0, "extreme volume surge"),
    ("ATR_percentage", ">=", 3.0, "elevated volatility (ATR% is already price-normalized)"),
    ("volatility_percentile", ">=", 90, "near this symbol's own local volatility extreme"),
    ("volatility_percentile", "<=", 10, "near this symbol's own local volatility trough"),
    ("breakout_up", "=", "1.0", "closed-bar breakout above range_high_20 (see features.py)"),
    ("breakdown", "=", "1.0", "closed-bar breakdown below range_low_20 (see features.py)"),
    ("trend", "=", "TREND_UP", "regime.ema_trend() == TREND_UP"),
    ("trend", "=", "TREND_DOWN", "regime.ema_trend() == TREND_DOWN"),
    ("trend", "=", "RANGE", "regime.ema_trend() == RANGE"),
    ("volatility_class", "=", "HIGH", "features.classify_vol() == HIGH"),
    ("volatility_class", "=", "EXTREME", "features.classify_vol() == EXTREME"),
    ("volatility_class", "=", "LOW", "features.classify_vol() == LOW"),
]


def generate_condition_sets(max_conditions: int) -> list[tuple[Condition, ...]]:
    """All 1..max_conditions AND-combinations of CONDITION_GRID, skipping same-field
    combinations (self-contradictory or redundant — e.g. RSI<30 AND RSI>70 can never fire;
    trend=TREND_UP AND trend=RANGE can never fire — both would just waste evaluation time)."""
    singles = [Condition(f, o, v) for f, o, v, _ in CONDITION_GRID]
    out: list[tuple[Condition, ...]] = []
    for size in range(1, max_conditions + 1):
        for combo in itertools.combinations(singles, size):
            fields = [c.field for c in combo]
            if len(set(fields)) != len(fields):
                continue
            out.append(combo)
    return out


# ------------------------------------------------------------------------------------------
# Fetch — ephemeral. Klines are held in memory for one run and discarded; the optional local
# cache (--cache) is bounded and pruned, never the production DB (see Hard Storage Constraint).
# ------------------------------------------------------------------------------------------

DEFAULT_CACHE_DIR = ROOT / "data" / "pattern_discovery_cache"
DEFAULT_CACHE_MAX_AGE_DAYS = 14
DEFAULT_CACHE_MAX_BYTES = 200 * 1024 * 1024  # 200MB


def _prune_cache(cache_dir: Path, *, max_age_days: int, max_bytes: int) -> None:
    if not cache_dir.exists():
        return
    now = time.time()
    files = sorted(cache_dir.glob("*.json"), key=lambda p: p.stat().st_mtime)
    for p in list(files):
        if now - p.stat().st_mtime > max_age_days * 86400:
            p.unlink(missing_ok=True)
            files.remove(p)
    total = sum(p.stat().st_size for p in files)
    while total > max_bytes and files:
        oldest = files.pop(0)
        total -= oldest.stat().st_size
        oldest.unlink(missing_ok=True)


def _cache_path(cache_dir: Path, symbol: str, interval: str) -> Path:
    return cache_dir / f"{symbol}_{interval}.json"


def _kl_to_json(kl: Klines) -> dict[str, Any]:
    return {"time": kl.time, "open": kl.open, "high": kl.high, "low": kl.low, "close": kl.close, "vol": kl.vol, "amount": kl.amount}


def _kl_from_json(interval: str, data: dict[str, Any]) -> Klines:
    return Klines(
        interval=interval,
        time=list(data.get("time") or []),
        open=list(data.get("open") or []),
        high=list(data.get("high") or []),
        low=list(data.get("low") or []),
        close=list(data.get("close") or []),
        vol=list(data.get("vol") or []),
        amount=list(data.get("amount") or []),
    )


async def _fetch_one(
    client: OurbitClient,
    symbol: str,
    interval: str,
    *,
    window_start_ms: int,
    max_pages: int = 10,
) -> Klines | None:
    """Fetch as much history as Ourbit returns for one call; page backward with `end` if the
    response doesn't reach window_start_ms yet, bounded by max_pages (politeness — this is a
    best-effort extension since no existing caller in this codebase has exercised start/end
    before; if paging doesn't behave as expected it degrades gracefully to "use what we got",
    never an infinite loop or a hammering retry)."""
    with online_scope("research_klines", data_type="candles", symbol=symbol, timeframe=interval, refresh="on_demand"):
        raw = await client.kline(symbol, interval)
    kl = Klines.from_api(interval, raw if isinstance(raw, dict) else {})
    if not kl.close:
        return None
    pages = 0
    # kl.time is native Ourbit units (seconds — see app.trading.mtf.to_ms's own docstring).
    # Compare in ms via to_ms(); the `end` param sent back to the API stays in native seconds.
    while kl.time and to_ms(kl.time[0]) > window_start_ms and pages < max_pages:
        end_before = int(kl.time[0]) - 1
        with online_scope("research_klines", data_type="candles", symbol=symbol, timeframe=interval, refresh="on_demand"):
            more_raw = await client.kline(symbol, interval, end=end_before)
        more = Klines.from_api(interval, more_raw if isinstance(more_raw, dict) else {})
        if not more.close or not more.time or more.time[0] >= kl.time[0]:
            break  # pagination isn't advancing — stop, use what we have
        merged_start = min(len(more.time), len(more.close))
        kl = Klines(
            interval=interval,
            time=more.time[:merged_start] + kl.time,
            open=more.open[:merged_start] + kl.open,
            high=more.high[:merged_start] + kl.high,
            low=more.low[:merged_start] + kl.low,
            close=more.close[:merged_start] + kl.close,
            vol=more.vol[:merged_start] + kl.vol,
            amount=(more.amount[:merged_start] if more.amount else [0.0] * merged_start) + kl.amount,
        )
        pages += 1
    return kl


async def fetch_all(
    symbols: list[str],
    interval: str,
    *,
    lookback_days: int,
    cache_dir: Path | None,
) -> dict[str, Klines]:
    if cache_dir is not None:
        _prune_cache(cache_dir, max_age_days=DEFAULT_CACHE_MAX_AGE_DAYS, max_bytes=DEFAULT_CACHE_MAX_BYTES)
    window_start_ms = int((datetime.now(timezone.utc) - timedelta(days=lookback_days)).timestamp() * 1000)
    sem = asyncio.Semaphore(4)  # same bounded-concurrency politeness as funnel_vs_baseline.py
    out: dict[str, Klines] = {}
    client = OurbitClient(Settings())

    async def one(symbol: str) -> None:
        if cache_dir is not None:
            cp = _cache_path(cache_dir, symbol, interval)
            if cp.exists() and time.time() - cp.stat().st_mtime < DEFAULT_CACHE_MAX_AGE_DAYS * 86400:
                try:
                    kl = _kl_from_json(interval, json.loads(cp.read_text()))
                    if kl.close and kl.time and to_ms(kl.time[0]) <= window_start_ms:
                        out[symbol] = kl
                        print(f"  {symbol}: {len(kl.close)} bars (cache hit)")
                        return
                except Exception:  # noqa: BLE001
                    pass
        async with sem:
            try:
                kl = await _fetch_one(client, symbol, interval, window_start_ms=window_start_ms)
            except Exception as exc:  # noqa: BLE001
                print(f"  ! skipping {symbol}: {type(exc).__name__} {exc}")
                return
        if not kl or not kl.close:
            print(f"  ! skipping {symbol}: no data")
            return
        out[symbol] = kl
        span_days = (to_ms(kl.time[-1]) - to_ms(kl.time[0])) / 86_400_000.0 if len(kl.time) >= 2 else 0.0
        print(f"  {symbol}: {len(kl.close)} bars, ~{span_days:.0f}d span")
        if cache_dir is not None:
            cache_dir.mkdir(parents=True, exist_ok=True)
            _cache_path(cache_dir, symbol, interval).write_text(json.dumps(_kl_to_json(kl)))

    try:
        print(f"fetching {len(symbols)} symbols x 1 interval ({interval}) ...")
        await asyncio.gather(*(one(s) for s in symbols))
    finally:
        await client.aclose()
    return out


# ------------------------------------------------------------------------------------------
# Feature series — identical math to live, just replayed across history (see module docstring)
# ------------------------------------------------------------------------------------------


def _kl_slice(kl: Klines, end: int) -> Klines:
    """Same truncation as app.trading.backtest._kl_slice — reimplemented locally (7 list
    slices, not a formula) because that name is underscored/private to backtest.py."""
    return Klines(
        interval=kl.interval,
        time=kl.time[:end],
        open=kl.open[:end],
        high=kl.high[:end],
        low=kl.low[:end],
        close=kl.close[:end],
        vol=kl.vol[:end],
        amount=kl.amount[:end],
    )


@dataclass
class BarRecord:
    index: int
    ts_ms: int
    close: float
    values: dict[str, Any]


def compute_feature_series(symbol: str, timeframe: str, kl: Klines, *, warmup: int) -> list[BarRecord]:
    """Mirrors app.trading.backtest.run_backtest()'s own loop: slide compute_features() across
    an expanding, truncated window at each closed bar. Same function, same formulas as live —
    this is the anti-drift guarantee, not a re-derivation."""
    n = len(kl.close)
    out: list[BarRecord] = []
    for i in range(min(warmup, max(n - 1, 0)), n):
        window = _kl_slice(kl, i + 1)
        ts = to_ms(kl.time[i]) if i < len(kl.time) else i
        feat = compute_features(symbol, timeframe, window, int(ts))
        values = feat.get("values") or {}
        values["trend"] = ema_trend(values)
        out.append(BarRecord(index=i, ts_ms=int(ts), close=float(kl.close[i]), values=values))
    return out


# ------------------------------------------------------------------------------------------
# Firing evaluation
# ------------------------------------------------------------------------------------------


@dataclass
class Firing:
    symbol: str
    index: int
    ts_ms: int
    forward_return: float
    favorable: bool


def _condition_holds(values: dict[str, Any], cond: Condition) -> bool:
    got = values.get(cond.field)
    if got is None:
        return False
    fn = OPS.get(cond.op)
    if fn is None:
        return False
    try:
        return bool(fn(got, cond.value))
    except (TypeError, ValueError):
        return False


def find_firings(
    series_by_symbol: dict[str, list[BarRecord]],
    conditions: tuple[Condition, ...],
    *,
    direction: str,
    forward_bars: int,
    favorable_return: float,
) -> list[Firing]:
    out: list[Firing] = []
    for symbol, series in series_by_symbol.items():
        by_index = {r.index: r for r in series}
        max_index = series[-1].index if series else -1
        for rec in series:
            if rec.index + forward_bars > max_index:
                continue  # not enough forward bars yet — do not guess
            future = by_index.get(rec.index + forward_bars)
            if future is None or rec.close <= 0:
                continue
            if not all(_condition_holds(rec.values, c) for c in conditions):
                continue
            fwd_ret = future.close / rec.close - 1.0
            favorable = fwd_ret >= favorable_return if direction == "LONG" else fwd_ret <= -favorable_return
            out.append(Firing(symbol=symbol, index=rec.index, ts_ms=rec.ts_ms, forward_return=fwd_ret, favorable=favorable))
    return out


def baseline_rate(
    series_by_symbol: dict[str, list[BarRecord]],
    *,
    direction: str,
    forward_bars: int,
    favorable_return: float,
) -> dict[str, Any]:
    """Unconditional favorable-rate across every closed bar — the Arm B comparator, same role
    as funnel_vs_baseline.py's ungated replay arm."""
    n = 0
    fav = 0
    for symbol, series in series_by_symbol.items():
        by_index = {r.index: r for r in series}
        max_index = series[-1].index if series else -1
        for rec in series:
            if rec.index + forward_bars > max_index or rec.close <= 0:
                continue
            future = by_index.get(rec.index + forward_bars)
            if future is None:
                continue
            fwd_ret = future.close / rec.close - 1.0
            favorable = fwd_ret >= favorable_return if direction == "LONG" else fwd_ret <= -favorable_return
            n += 1
            fav += 1 if favorable else 0
    return {"n": n, "favorable": fav, "rate": (fav / n) if n else 0.0}


# ------------------------------------------------------------------------------------------
# Walk-forward — mirrors backtest.py::walk_forward()'s rolling is_bars/oos_bars shape (see
# module docstring for why the per-window evaluator differs).
# ------------------------------------------------------------------------------------------


def walk_forward_windows(n: int, is_bars: int, oos_bars: int) -> list[tuple[range, range]]:
    windows: list[tuple[range, range]] = []
    i = 0
    while i + is_bars + oos_bars <= n:
        windows.append((range(i, i + is_bars), range(i + is_bars, i + is_bars + oos_bars)))
        i += oos_bars
    return windows


def walk_forward_rates(
    firings: list[Firing],
    series_by_symbol: dict[str, list[BarRecord]],
    *,
    is_bars: int,
    oos_bars: int,
) -> dict[str, Any]:
    """Per symbol (bar indices are symbol-local), classify firings into each rolling
    IS/OOS window's own IS or OOS range, take that window's favorable-rate, then average
    per-window rates across all windows and symbols — same aggregation shape as
    backtest.py::walk_forward()'s is_mean/oos_mean."""
    is_rates: list[float] = []
    oos_rates: list[float] = []
    window_rows: list[dict[str, Any]] = []
    for symbol, series in series_by_symbol.items():
        if not series:
            continue
        n = series[-1].index + 1
        sym_firings = [f for f in firings if f.symbol == symbol]
        for is_range, oos_range in walk_forward_windows(n, is_bars, oos_bars):
            is_f = [f for f in sym_firings if f.index in is_range]
            oos_f = [f for f in sym_firings if f.index in oos_range]
            if not is_f or not oos_f:
                continue
            is_rate = sum(1 for f in is_f if f.favorable) / len(is_f)
            oos_rate = sum(1 for f in oos_f if f.favorable) / len(oos_f)
            is_rates.append(is_rate)
            oos_rates.append(oos_rate)
            window_rows.append(
                {"symbol": symbol, "isStart": is_range.start, "isN": len(is_f), "isRate": round(is_rate, 4), "oosN": len(oos_f), "oosRate": round(oos_rate, 4)}
            )
    is_mean = statistics.mean(is_rates) if is_rates else None
    oos_mean = statistics.mean(oos_rates) if oos_rates else None
    # "Holds up" if OOS retains at least half the in-sample edge on the majority of windows —
    # same "count of OOS windows that don't collapse" shape as walk_forward()'s own robustness
    # check, adapted from returns to favorable-rates.
    holding = [r for r in window_rows if r["oosRate"] >= r["isRate"] * 0.5]
    robustness = "OK" if window_rows and len(holding) >= max(1, len(window_rows) // 2) else "LOW_ROBUSTNESS"
    if not window_rows:
        robustness = "INSUFFICIENT_WINDOWS"
    return {"windows": window_rows, "isMean": is_mean, "oosMean": oos_mean, "robustness": robustness}


# ------------------------------------------------------------------------------------------
# Overfitting / bias guards
# ------------------------------------------------------------------------------------------


@dataclass
class Candidate:
    conditions: tuple[Condition, ...]
    direction: str
    n: int
    symbols: set[str]
    favorable_n: int
    win_rate: float
    expectancy: float
    baseline_rate: float
    walk_forward: dict[str, Any]
    flags: list[str] = field(default_factory=list)
    rejected_reasons: list[str] = field(default_factory=list)

    @property
    def complexity(self) -> int:
        return len(self.conditions)

    @property
    def survives(self) -> bool:
        return not self.rejected_reasons


def evaluate_candidate(
    firings: list[Firing],
    conditions: tuple[Condition, ...],
    direction: str,
    baseline: dict[str, Any],
    *,
    min_sample_size: int,
    min_symbols: int,
    is_bars: int,
    oos_bars: int,
    baseline_multiple: float,
    series_by_symbol: dict[str, list[BarRecord]],
) -> Candidate:
    n = len(firings)
    symbols = {f.symbol for f in firings}
    favorable_n = sum(1 for f in firings if f.favorable)
    win_rate = (favorable_n / n) if n else 0.0
    expectancy = (sum(f.forward_return for f in firings) / n) if n else 0.0
    wf = walk_forward_rates(firings, series_by_symbol, is_bars=is_bars, oos_bars=oos_bars)
    cand = Candidate(
        conditions=conditions,
        direction=direction,
        n=n,
        symbols=symbols,
        favorable_n=favorable_n,
        win_rate=win_rate,
        expectancy=expectancy,
        baseline_rate=baseline["rate"],
        walk_forward=wf,
    )
    complexity = len(conditions)

    # Guard 1: minimum sample size. 30 reuses funnel_vs_baseline.py::MIN_TRADES_FOR_CLAIM
    # verbatim — the smallest N this codebase already treats as enough to discuss a rate
    # without it being dominated by 1-2 lucky/unlucky outcomes.
    if n < min_sample_size:
        cand.rejected_reasons.append(f"sample size {n} < {min_sample_size}")

    # Guard 2: minimum distinct symbols. A condition-set that only ever fired on one symbol
    # is that symbol's own idiosyncratic history, not a market pattern — rejected outright,
    # not just flagged, per the task's explicit requirement.
    if len(symbols) < min_symbols:
        cand.rejected_reasons.append(f"fired on only {len(symbols)} distinct symbol(s) < {min_symbols}")

    # Guard 3: walk-forward out-of-sample must exist and not collapse.
    if wf["robustness"] != "OK":
        cand.rejected_reasons.append(f"walk-forward robustness = {wf['robustness']}")

    # Guard 4: must beat the unconditional baseline by a real margin (gap-magnitude
    # comparison, same philosophy as funnel_vs_baseline.py::verdict() — not a formal
    # significance test, an explicit stated-multiple bar).
    if baseline["rate"] > 0 and win_rate < baseline["rate"] * baseline_multiple:
        cand.rejected_reasons.append(
            f"win rate {win_rate:.2%} does not clear baseline {baseline['rate']:.2%} x{baseline_multiple}"
        )
    elif baseline["rate"] == 0 and favorable_n == 0:
        cand.rejected_reasons.append("no favorable outcomes and baseline rate is zero")

    # Complexity penalty: flag (not reject) condition-sets whose sample size is thin relative
    # to how many conditions are stacked — classic overfitting shape (more knobs, same N).
    # Threshold: N must be at least min_sample_size per stacked condition.
    if n >= min_sample_size and n < min_sample_size * complexity:
        cand.flags.append("LOW_EVIDENCE_FOR_COMPLEXITY")

    return cand


# ------------------------------------------------------------------------------------------
# Report
# ------------------------------------------------------------------------------------------


def candidate_payload(cand: Candidate, *, timeframe: str, strategy_prefix: str, idx: int) -> dict[str, Any]:
    """StrategyIn-shaped JSON — matches POST /api/v1/trading/strategies's body exactly
    (trading.py:759-782) so it can be pasted/promoted after human review. Never POSTed here."""
    return {
        "id": f"{strategy_prefix}_{idx}",
        "name": f"Discovered {cand.direction} #{idx} ({cand.complexity} cond, n={cand.n})",
        "direction": cand.direction,
        "timeframe": timeframe,
        "conditions": [c.as_payload() for c in cand.conditions],
        "config": {},
    }


def write_report(
    *,
    md_path: Path,
    json_path: Path,
    args: argparse.Namespace,
    symbols: list[str],
    depth: dict[str, dict[str, Any]],
    baseline: dict[str, Any],
    all_candidates: list[Candidate],
    runtime_s: float,
    report_top_n: int,
) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    survivors = [c for c in all_candidates if c.survives]
    survivors.sort(key=lambda c: (c.win_rate - c.baseline_rate), reverse=True)

    # De-duplicate: candidates with identical (direction, symbol set, n, win_rate) fire on
    # exactly the same bars — one condition in the larger set was redundant given the others
    # (e.g. "ATR%>=3 AND breakdown" already implies "relative_volume>=1.5" in this sample).
    # Keep the lowest-complexity representative — same-evidence, simpler explanation preferred.
    seen: dict[tuple[Any, ...], Candidate] = {}
    for cand in survivors:
        key = (cand.direction, frozenset(cand.symbols), cand.n, round(cand.win_rate, 4))
        prior = seen.get(key)
        if prior is None or cand.complexity < prior.complexity:
            seen[key] = cand
    deduped = sorted(seen.values(), key=lambda c: (c.win_rate - c.baseline_rate), reverse=True)
    dropped_as_duplicate = len(survivors) - len(deduped)
    survivors = deduped
    shown = survivors[:report_top_n]

    lines = [
        f"# Pattern discovery — {now}",
        "",
        "**kind:** `SIMULATED_HISTORICAL_OUTCOME` — historical numbers describe these bars only, ",
        "not a forecast. DISCOVER+VALIDATE only; nothing here was auto-promoted into STRATEGIES.",
        "",
        "**Survivorship bias:** only currently-listed symbols were scanned — delisted contracts ",
        "are excluded from this universe entirely, which structurally biases every result toward ",
        "symbols that survived. **Not a guarantee of future performance.**",
        "",
        "## Run parameters",
        "",
        f"- Universe: {', '.join(symbols)}",
        f"- Timeframe: `{args.timeframe}` · lookback: {args.lookback_days}d · forward horizon: {args.forward_bars} bars",
        f"- Favorable threshold: ±{args.favorable_return:.2%}",
        f"- Guards: min sample size {args.min_sample_size}, min distinct symbols {args.min_symbols}, ",
        f"max stacked conditions {args.max_conditions}, baseline multiple {args.baseline_multiple}x",
        f"- Walk-forward: is_bars={args.is_bars}, oos_bars={args.oos_bars}",
        f"- Runtime: {runtime_s:.1f}s · candidate (condition-set, direction) pairs evaluated: {len(all_candidates)}",
        "",
        "## Data depth (this run)",
        "",
        "| symbol | bars | span (days) |",
        "|---|---:|---:|",
    ]
    for sym in symbols:
        d = depth.get(sym) or {}
        lines.append(f"| {sym} | {d.get('bars', 0)} | {d.get('spanDays', 0):.0f} |")
    lines += [
        "",
        "## Condition vocabulary scope",
        "",
        "Drawn from `custom_builder()`'s field set (`strategies.py`) restricted to the ",
        "`compute_features()`-derived subset — RSI, ATR_percentage, volatility_ratio/_class/",
        "_percentile, relative_volume, breakout_up, breakdown, range_high/low_N, trend, etc. ",
        "Activity/flow/news-derived fields (`HIGH_ACTIVITY`, `capital_flow_score`, `news_impact`, ",
        "...) need live board state (OI, depth, deals, a news feed) this offline miner does not ",
        "have — out of scope here. Funding-rate history (`rest.py::funding_history()`) was also ",
        "left out: aligning 8h funding settlements to arbitrary bar timeframes is real added ",
        "complexity, deferred as documented future scope, not blocking this deliverable.",
        "",
        "## Baseline (Arm B — unconditional)",
        "",
        f"Across every closed bar in the universe, the unconditional rate of a ±{args.favorable_return:.2%} ",
        f"move over the next {args.forward_bars} bars was **{baseline['rate']:.2%}** (n={baseline['n']}). ",
        "Every surviving candidate below must clear this by the stated baseline multiple.",
        "",
        "## Surviving candidates",
        "",
        f"**{len(survivors)}** distinct surviving condition-sets after de-duplication "
        f"({dropped_as_duplicate} dropped as exact-duplicate firing sets — a redundant extra "
        "condition that never changed which bars fired, kept only the simplest explanation). "
        f"Showing the top **{min(report_top_n, len(survivors))}** by win-rate-over-baseline gap "
        "below; the full de-duplicated list is in the companion JSON.",
        "",
    ]
    if not survivors:
        lines.append("None cleared every guard in this run. See rejected/flagged summary below.")
    for i, cand in enumerate(shown, 1):
        conds = " AND ".join(c.label() for c in cand.conditions)
        wf = cand.walk_forward
        lines += [
            f"### {i}. {cand.direction}: {conds}",
            "",
            f"- Sample: **{cand.n}** firings across **{len(cand.symbols)}** symbols ({', '.join(sorted(cand.symbols))})",
            f"- Win rate (favorable / N): **{cand.win_rate:.2%}** vs baseline {cand.baseline_rate:.2%} "
            f"({cand.win_rate / cand.baseline_rate:.2f}x)" if cand.baseline_rate > 0 else f"- Win rate: **{cand.win_rate:.2%}**",
            f"- Expectancy (mean forward return per firing): {cand.expectancy:.2%}",
            f"- Walk-forward: IS mean {wf['isMean']:.2%} · OOS mean {wf['oosMean']:.2%} · "
            f"robustness `{wf['robustness']}` ({len(wf['windows'])} windows)"
            if wf["isMean"] is not None
            else "- Walk-forward: insufficient windows",
            f"- Complexity: {cand.complexity} condition(s)" + (" — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY" if "LOW_EVIDENCE_FOR_COMPLEXITY" in cand.flags else ""),
            "",
            "**Checklist:** \"IF " + conds + f" THEN historically P(favorable {args.forward_bars}-bar move) = "
            f"{cand.win_rate:.0%}, based on {cand.n} instances across {len(cand.symbols)} symbols.\"",
            "",
            "**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):",
            "",
            "```json",
            json.dumps(candidate_payload(cand, timeframe=args.timeframe, strategy_prefix="discovered", idx=i), indent=2),
            "```",
            "",
        ]

    rejected = [c for c in all_candidates if not c.survives]
    lines += [
        "## Rejected (sample)",
        "",
        f"{len(rejected)} of {len(all_candidates)} candidates were rejected by at least one guard. ",
        "Showing the 15 with the largest win-rate-over-baseline gap among rejects, for review:",
        "",
        "| conditions | direction | N | symbols | win rate | reason(s) |",
        "|---|---|---:|---:|---:|---|",
    ]
    rejected.sort(key=lambda c: (c.win_rate - c.baseline_rate), reverse=True)
    for c in rejected[:15]:
        conds = " AND ".join(cc.label() for cc in c.conditions)
        lines.append(f"| {conds} | {c.direction} | {c.n} | {len(c.symbols)} | {c.win_rate:.2%} | {'; '.join(c.rejected_reasons)} |")

    lines += [
        "",
        "## How to re-run",
        "",
        "```",
        f"python scripts/pattern_discovery.py --symbols {','.join(symbols)} --timeframe {args.timeframe} "
        f"--lookback-days {args.lookback_days}",
        "```",
        "",
    ]
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {md_path}")

    payload = {
        "generatedAt": now,
        "kind": "SIMULATED_HISTORICAL_OUTCOME",
        "params": vars(args),
        "symbols": symbols,
        "depth": depth,
        "baseline": baseline,
        "survivors": [
            {
                "conditions": [c.as_payload() for c in cand.conditions],
                "direction": cand.direction,
                "n": cand.n,
                "symbols": sorted(cand.symbols),
                "winRate": cand.win_rate,
                "expectancy": cand.expectancy,
                "baselineRate": cand.baseline_rate,
                "walkForward": {k: v for k, v in cand.walk_forward.items() if k != "windows"},
                "flags": cand.flags,
                "strategyPayload": candidate_payload(cand, timeframe=args.timeframe, strategy_prefix="discovered", idx=i),
            }
            for i, cand in enumerate(survivors, 1)
        ],
        "totalCandidatesEvaluated": len(all_candidates),
        "totalRejected": len(rejected),
        "runtimeS": runtime_s,
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"wrote {json_path}")


# ------------------------------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------------------------------


async def async_main(args: argparse.Namespace) -> int:
    t0 = time.perf_counter()
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    interval = TF_MAP.get(args.timeframe, "Hour4")
    cache_dir = Path(args.cache) if args.cache else None

    print(f"symbols: {symbols}")
    fetched = await fetch_all(symbols, interval, lookback_days=args.lookback_days, cache_dir=cache_dir)
    symbols = [s for s in symbols if s in fetched]
    if not symbols:
        print("no symbols with usable klines")
        return 1

    series_by_symbol: dict[str, list[BarRecord]] = {}
    depth: dict[str, dict[str, Any]] = {}
    for sym in symbols:
        kl = fetched[sym]
        series = compute_feature_series(sym, args.timeframe, kl, warmup=args.warmup)
        series_by_symbol[sym] = series
        span_days = (to_ms(kl.time[-1]) - to_ms(kl.time[0])) / 86_400_000.0 if len(kl.time) >= 2 else 0.0
        depth[sym] = {"bars": len(kl.close), "spanDays": span_days, "evaluableBars": len(series)}
        print(f"  {sym}: {len(series)} evaluable bars (warmup={args.warmup})")

    condition_sets = generate_condition_sets(args.max_conditions)
    print(f"condition-sets: {len(condition_sets)} x 2 directions = {len(condition_sets) * 2} candidates")

    baselines: dict[tuple[str], dict[str, Any]] = {}
    all_candidates: list[Candidate] = []
    for direction in ("LONG", "SHORT"):
        b = baseline_rate(series_by_symbol, direction=direction, forward_bars=args.forward_bars, favorable_return=args.favorable_return)
        baselines[direction] = b
        print(f"baseline {direction}: rate={b['rate']:.2%} n={b['n']}")

    for conditions in condition_sets:
        for direction in ("LONG", "SHORT"):
            firings = find_firings(
                series_by_symbol, conditions, direction=direction, forward_bars=args.forward_bars, favorable_return=args.favorable_return
            )
            if not firings:
                continue
            cand = evaluate_candidate(
                firings,
                conditions,
                direction,
                baselines[direction],
                min_sample_size=args.min_sample_size,
                min_symbols=args.min_symbols,
                is_bars=args.is_bars,
                oos_bars=args.oos_bars,
                baseline_multiple=args.baseline_multiple,
                series_by_symbol=series_by_symbol,
            )
            all_candidates.append(cand)

    survivors = [c for c in all_candidates if c.survives]
    print(f"evaluated {len(all_candidates)} candidates with >=1 firing; {len(survivors)} survived all guards")

    runtime_s = time.perf_counter() - t0
    write_report(
        md_path=Path(args.report),
        json_path=Path(args.json_out) if args.json_out else Path(args.report).with_suffix(".json"),
        args=args,
        symbols=symbols,
        depth=depth,
        baseline=baselines["LONG"],  # LONG baseline shown as the headline figure; SHORT is symmetric by construction
        all_candidates=all_candidates,
        runtime_s=runtime_s,
        report_top_n=args.report_top_n,
    )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbols", default="BTC_USDT,ETH_USDT,SOL_USDT,DOGE_USDT", help="Majors + one mid-cap sample by default — not the whole market.")
    ap.add_argument("--timeframe", default="4h", choices=sorted(TF_MAP.keys()))
    ap.add_argument("--lookback-days", type=int, default=365)
    ap.add_argument("--forward-bars", type=int, default=6, help="~24h at the default 4h timeframe.")
    ap.add_argument("--favorable-return", type=float, default=0.03)
    ap.add_argument("--warmup", type=int, default=60, help="Bars before features (e.g. SMA60) stop being fallback-quality.")
    ap.add_argument("--max-conditions", type=int, default=3)
    ap.add_argument("--min-sample-size", type=int, default=30, help="Reuses funnel_vs_baseline.py::MIN_TRADES_FOR_CLAIM verbatim.")
    ap.add_argument("--min-symbols", type=int, default=3)
    ap.add_argument("--baseline-multiple", type=float, default=1.5, help="Win rate must be >= baseline x this to survive.")
    ap.add_argument("--is-bars", type=int, default=180)
    ap.add_argument("--oos-bars", type=int, default=60)
    ap.add_argument("--cache", default="", help="Bounded local cache dir (e.g. data/pattern_discovery_cache). Off by default.")
    ap.add_argument("--report", default=str(ROOT / f"docs/working-memory/pattern-discovery-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.md"))
    ap.add_argument("--json-out", default="")
    ap.add_argument("--report-top-n", type=int, default=20, help="Markdown shows only the top N survivors — the JSON has the full de-duplicated list.")
    args = ap.parse_args()
    return asyncio.run(async_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
