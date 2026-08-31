"""Multi-timeframe alignment. Missing TFs skipped unless coarser bars can be aggregated from finer ones."""

from __future__ import annotations

from typing import Any

from app.analytics.engine import Klines
from app.trading.features import OURBIT_TO_TF, compute_features
from app.trading.regime import ema_trend

TF_SECONDS: dict[str, int] = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "1h": 3600,
    "4h": 14400,
    "8h": 28800,
    "1d": 86400,
}


def to_ms(ts: float | int) -> int:
    """Ourbit sends kline time in seconds; events and fixtures use ms."""
    t = float(ts)
    return int(t * 1000) if t < 1e11 else int(t)


def bar_ms(kl: Klines) -> int:
    """Bar duration taken from the series itself, falling back to the nominal interval."""
    times = [to_ms(t) for t in kl.time[-13:]]
    diffs = sorted(b - a for a, b in zip(times, times[1:]) if b > a)
    if diffs:
        return diffs[len(diffs) // 2]
    tf = OURBIT_TO_TF.get(kl.interval, kl.interval)
    return int(TF_SECONDS.get(tf, 900) * 1000)


def bar_close_ms(kl: Klines, i: int, step: int | None = None) -> int:
    """`time[i]` is the bar OPEN: the bar is only knowable at open + duration."""
    return to_ms(kl.time[i]) + (step if step is not None else bar_ms(kl))


def completed_count(kl: Klines, ts_ms: int, step: int | None = None) -> int:
    """How many leading bars had already CLOSED at ts_ms. Times must be ascending."""
    step = step if step is not None else bar_ms(kl)
    lo, hi = 0, len(kl.time)
    while lo < hi:
        mid = (lo + hi) // 2
        if to_ms(kl.time[mid]) + step <= ts_ms:
            lo = mid + 1
        else:
            hi = mid
    return lo


def head(kl: Klines, n: int) -> Klines:
    return Klines(
        interval=kl.interval,
        time=kl.time[:n],
        open=kl.open[:n],
        high=kl.high[:n],
        low=kl.low[:n],
        close=kl.close[:n],
        vol=kl.vol[:n],
        amount=kl.amount[:n],
    )


def slice_completed(klines: dict[str, Klines], ts_ms: int) -> dict[str, Klines]:
    """Drop every bar that had not closed by ts_ms, on every timeframe.

    Call this before compute_features / enrich_klines when replaying history: a bar that is
    still forming at ts_ms carries future highs, lows, closes and volume.
    """
    out: dict[str, Klines] = {}
    for iv, kl in (klines or {}).items():
        if not kl or not kl.time:
            continue
        n = completed_count(kl, ts_ms)
        if n:
            out[iv] = head(kl, n)
    return out


# Closed-bar aggregation only (no partial last group → no lookahead).
AGG_RULES = (
    ("Min1", "Min5", 5),
    ("Min5", "Min15", 3),
    ("Min15", "Min60", 4),
    ("Min60", "Hour4", 4),
    ("Hour4", "Hour8", 2),
    ("Hour4", "Day1", 6),
)


def aggregate(kl: Klines, factor: int, interval: str) -> Klines:
    n = len(kl.close)
    end = n - (n % factor)
    times: list[int] = []
    o: list[float] = []
    h: list[float] = []
    low: list[float] = []
    c: list[float] = []
    v: list[float] = []
    a: list[float] = []
    for i in range(0, end, factor):
        j = i + factor
        times.append(kl.time[j - 1] if kl.time else j)
        o.append(kl.open[i])
        h.append(max(kl.high[i:j]))
        low.append(min(kl.low[i:j]))
        c.append(kl.close[j - 1])
        v.append(sum(kl.vol[i:j]))
        if kl.amount:
            a.append(sum(kl.amount[i:j]))
        else:
            a.append(0.0)
    return Klines(interval, times, o, h, low, c, v, a)


def enrich_klines(klines: dict[str, Klines]) -> dict[str, Klines]:
    out = dict(klines)
    for src, dst, factor in AGG_RULES:
        if dst in out:
            continue
        src_kl = out.get(src)
        if not src_kl or len(src_kl.close) < factor * 10:
            continue
        out[dst] = aggregate(src_kl, factor, dst)
    return out


# Small numeric subset kept per timeframe so strategies can read a higher TF without
# recomputing features. Keep this list short: it is stored on every signal.
CARRY_VALUES = (
    "close",
    "EMA21",
    "EMA50",
    "EMA200",
    "EMA_slope",
    "RSI",
    "RSI_slope",
    "ATR",
    "relative_volume",
)


def analyze_timeframes(
    symbol: str,
    klines: dict[str, Klines],
    ts_ms: int,
    funding: float = 0.0,
    depth: dict[str, Any] | None = None,
) -> dict[str, Any]:
    klines = enrich_klines(klines)
    per: dict[str, str] = {}
    per_values: dict[str, dict[str, float]] = {}
    for ourbit, kl in klines.items():
        tf = OURBIT_TO_TF.get(ourbit, ourbit)
        if not kl.close or len(kl.close) < 10:
            continue
        snap = compute_features(symbol, tf, kl, ts_ms, funding=funding, depth=depth)
        per[tf] = ema_trend(snap["values"])
        vals = snap["values"]
        per_values[tf] = {k: float(vals.get(k) or 0.0) for k in CARRY_VALUES}
    bull = sum(1 for v in per.values() if v == "TREND_UP")
    bear = sum(1 for v in per.values() if v == "TREND_DOWN")
    n = len(per) or 1
    if bull >= bear:
        score = 100.0 * bull / n
        bias = "UP"
    else:
        score = 100.0 * bear / n
        bias = "DOWN"
    return {
        "symbol": symbol,
        "perTimeframe": per,
        "perTimeframeValues": per_values,
        "alignmentScore": round(score, 1),
        "bias": bias,
        "count": len(per),
    }


def confirmed(entry_tf: str, confirm_tf: str, per: dict[str, str], direction: str) -> bool:
    want = "TREND_UP" if direction == "LONG" else "TREND_DOWN"
    a = per.get(entry_tf)
    b = per.get(confirm_tf)
    if a is None or b is None:
        return False
    return a == want and b == want
