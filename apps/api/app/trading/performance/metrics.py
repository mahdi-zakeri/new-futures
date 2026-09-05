"""Core trader performance metrics. Deterministic; expose sample size always."""

from __future__ import annotations

import math
from typing import Any


def _avg(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def _med(xs: list[float]) -> float | None:
    if not xs:
        return None
    ys = sorted(xs)
    return ys[len(ys) // 2]


def _stdev(xs: list[float]) -> float | None:
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    v = sum((x - m) ** 2 for x in xs) / (len(xs) - 1)
    return math.sqrt(v) if v >= 0 else None


def _percentile(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    ys = sorted(xs)
    k = (len(ys) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return ys[int(k)]
    return ys[f] * (c - k) + ys[c] * (k - f)


def equity_curve(trades: list[dict[str, Any]], initial: float = 10_000.0) -> list[dict[str, Any]]:
    eq = float(initial)
    peak = eq
    series: list[dict[str, Any]] = [{"t": None, "equity": eq, "peak": peak, "drawdown": 0.0, "pnl": 0.0}]
    for t in trades:
        pnl = float(t.get("netPnl") or 0)
        eq += pnl
        peak = max(peak, eq)
        dd = (peak - eq) / peak if peak > 0 else 0.0
        series.append(
            {
                "t": t.get("exitTime"),
                "equity": eq,
                "peak": peak,
                "drawdown": dd,
                "pnl": pnl,
                "tradeId": t.get("id"),
                "symbol": t.get("symbol"),
            }
        )
    return series


def drawdown_stats(curve: list[dict[str, Any]]) -> dict[str, Any]:
    if len(curve) < 2:
        return {
            "currentDrawdown": 0.0,
            "maxDrawdown": 0.0,
            "avgDrawdown": None,
            "deepest": [],
            "recoveryFactor": None,
            "sampleSize": 0,
        }
    dds = [float(p["drawdown"]) for p in curve]
    current = dds[-1]
    max_dd = max(dds)
    # deepest 5 distinct peaks of local max DD
    deepest = sorted({round(d, 6) for d in dds if d > 0}, reverse=True)[:5]
    net = float(curve[-1]["equity"]) - float(curve[0]["equity"])
    recovery = (net / (max_dd * float(curve[0]["equity"]))) if max_dd > 1e-12 else None
    return {
        "currentDrawdown": current,
        "maxDrawdown": max_dd,
        "avgDrawdown": _avg([d for d in dds if d > 0]),
        "deepest": deepest,
        "recoveryFactor": recovery,
        "sampleSize": len(curve) - 1,
        "formula": "drawdown = (peak - equity) / peak; max over equity series after each closed trade",
    }


def sharpe_from_pnls(pnls: list[float], periods_per_year: float = 252.0) -> float | None:
    if len(pnls) < 5:
        return None
    m = _avg(pnls)
    s = _stdev(pnls)
    if m is None or s is None or s < 1e-12:
        return None
    return (m / s) * math.sqrt(periods_per_year)


def sortino_from_pnls(pnls: list[float], periods_per_year: float = 252.0) -> float | None:
    if len(pnls) < 5:
        return None
    m = _avg(pnls)
    downs = [x for x in pnls if x < 0]
    if m is None or len(downs) < 2:
        return None
    ds = _stdev(downs)
    if ds is None or ds < 1e-12:
        return None
    return (m / ds) * math.sqrt(periods_per_year)


def streaks(wins: list[bool]) -> dict[str, Any]:
    cur = 0
    cur_sign = 0
    max_win = 0
    max_loss = 0
    w = 0
    l = 0
    for x in wins:
        if x:
            w += 1
            l = 0
            max_win = max(max_win, w)
            if cur_sign >= 0:
                cur = cur + 1 if cur_sign > 0 else 1
            else:
                cur = 1
            cur_sign = 1
        else:
            l += 1
            w = 0
            max_loss = max(max_loss, l)
            if cur_sign <= 0:
                cur = cur - 1 if cur_sign < 0 else -1
            else:
                cur = -1
            cur_sign = -1
    return {"currentStreak": cur, "maxWinningStreak": max_win, "maxLosingStreak": max_loss}


NO_BASIS_DRAWDOWN: dict[str, Any] = {
    "currentDrawdown": None,
    "maxDrawdown": None,
    "avgDrawdown": None,
    "deepest": [],
    "recoveryFactor": None,
    "sampleSize": 0,
    "formula": None,
}


def core_metrics(trades: list[dict[str, Any]], initial: float | None = 10_000.0) -> dict[str, Any]:
    """initial=None means no real capital basis exists (see engine.py's capital-basis chain) —
    every capital-relative field (roi, calmar, drawdown.*, equityCurve, initialCapital,
    finalEquity) becomes None rather than being computed against an invented number.
    equity_curve()/drawdown_stats() are only ever called with a real float; they're unchanged."""
    n = len(trades)
    if n == 0:
        return {
            "sampleSize": 0,
            "netPnl": 0.0,
            "grossPnl": 0.0,
            "fees": 0.0,
            "funding": 0.0,
            "roi": 0.0,
            "winRate": None,
            "lossRate": None,
            "profitFactor": None,
            "expectancy": None,
            "expectancyR": None,
            "averageWin": None,
            "averageLoss": None,
            "averageR": None,
            "medianR": None,
            "largestWin": None,
            "largestLoss": None,
            "averageDurationSec": None,
            "sharpe": None,
            "sortino": None,
            "calmar": None,
            "formulas": _formulas(),
            "note": "No closed paper trades yet.",
        }

    nets = [float(t["netPnl"]) for t in trades if t.get("netPnl") is not None]
    grosses = [float(t["grossPnl"]) for t in trades if t.get("grossPnl") is not None]
    fees = sum(float(t.get("fees") or 0) for t in trades)
    funding = sum(float(t.get("funding") or 0) for t in trades)
    net = sum(nets) if nets else 0.0
    gross = sum(grosses) if grosses else net + fees + funding
    wins = [t for t in trades if t.get("win") is True]
    losses = [t for t in trades if t.get("win") is False]
    win_pnls = [float(t["netPnl"]) for t in wins if t.get("netPnl") is not None]
    loss_pnls = [float(t["netPnl"]) for t in losses if t.get("netPnl") is not None]
    rs = [float(t["realizedR"]) for t in trades if t.get("realizedR") is not None]
    win_rs = [float(t["realizedR"]) for t in wins if t.get("realizedR") is not None]
    loss_rs = [float(t["realizedR"]) for t in losses if t.get("realizedR") is not None]
    durs = [float(t["durationSec"]) for t in trades if t.get("durationSec") is not None]

    wr = len(wins) / n if n else None
    lr = len(losses) / n if n else None
    avg_w = _avg(win_pnls)
    avg_l = _avg(loss_pnls)
    avg_wr = _avg(win_rs)
    avg_lr = _avg(loss_rs)

    gp = sum(x for x in nets if x > 0)
    gl = abs(sum(x for x in nets if x < 0))
    pf = (gp / gl) if gl > 1e-12 else (None if gp <= 0 else float("inf"))

    expectancy = None
    if wr is not None and avg_w is not None and lr is not None and avg_l is not None:
        expectancy = wr * avg_w + lr * avg_l  # avg_l negative
    expectancy_r = None
    if wr is not None and avg_wr is not None and lr is not None and avg_lr is not None:
        expectancy_r = wr * avg_wr + lr * avg_lr

    if initial is None:
        curve = []
        dd = dict(NO_BASIS_DRAWDOWN)
        calmar = None
        roi = None
        initial_out = None
        final_equity = None
    else:
        curve = equity_curve(trades, initial)
        dd = drawdown_stats(curve)
        max_dd = float(dd["maxDrawdown"] or 0)
        calmar = (net / initial / max_dd) if max_dd > 1e-12 and initial > 0 else None
        roi = net / initial if initial else None
        initial_out = initial
        final_equity = curve[-1]["equity"]

    win_flags = [bool(t.get("win")) for t in trades if t.get("win") is not None]
    sk = streaks(win_flags)

    return {
        "sampleSize": n,
        "winningTrades": len(wins),
        "losingTrades": len(losses),
        "flatTrades": n - len(wins) - len(losses),
        "netPnl": net,
        "grossPnl": gross,
        "fees": fees,
        "funding": funding,
        "roi": roi,
        "winRate": wr,
        "lossRate": lr,
        "profitFactor": pf if pf != float("inf") else None,
        "profitFactorInfinite": pf == float("inf"),
        "expectancy": expectancy,
        "expectancyR": expectancy_r,
        "averageWin": avg_w,
        "averageLoss": avg_l,
        "averageR": _avg(rs),
        "medianR": _med(rs),
        "averageWinR": avg_wr,
        "averageLossR": avg_lr,
        "largestWin": max(nets) if nets else None,
        "largestLoss": min(nets) if nets else None,
        "averageDurationSec": _avg(durs),
        "medianDurationSec": _med(durs),
        "pnlStdev": _stdev(nets),
        "pnlMedian": _med(nets),
        "pnlP10": _percentile(nets, 0.1),
        "pnlP90": _percentile(nets, 0.9),
        "sharpe": sharpe_from_pnls(nets),
        "sortino": sortino_from_pnls(nets),
        "calmar": calmar,
        "drawdown": dd,
        "equityCurve": curve,
        "streaks": sk,
        "initialCapital": initial_out,
        "finalEquity": final_equity,
        "formulas": _formulas(),
    }


def _formulas() -> dict[str, str]:
    return {
        "netPnl": "Σ (grossPnl - fees - funding) per closed trade",
        "winRate": "winningTrades / closedTrades",
        "profitFactor": "Σ winning net / |Σ losing net|",
        "expectancy": "(winRate × avgWin) + (lossRate × avgLoss)  [avgLoss ≤ 0]",
        "expectancyR": "(winRate × avgWinR) + (lossRate × avgLossR)",
        "realizedR": "(exit - entry) / |entry - stop|  [sign by direction]",
        "sharpe": "(mean trade PnL / stdev) × √252  [trade-based approx]",
        "sortino": "(mean / downside stdev) × √252",
        "calmar": "(net ROI) / maxDrawdown",
        "drawdown": "(peak equity - equity) / peak",
    }


def group_metrics(trades: list[dict[str, Any]], key_fn, initial: float | None = 10_000.0, min_sample: int = 5) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for t in trades:
        k = key_fn(t)
        if k is None:
            continue
        buckets.setdefault(str(k), []).append(t)
    rows = []
    for k, xs in buckets.items():
        m = core_metrics(xs, initial)
        rows.append(
            {
                "key": k,
                "sampleSize": m["sampleSize"],
                "netPnl": m["netPnl"],
                "winRate": m["winRate"],
                "profitFactor": m["profitFactor"],
                "expectancy": m["expectancy"],
                "expectancyR": m["expectancyR"],
                "averageR": m["averageR"],
                "insufficientSample": m["sampleSize"] < min_sample,
            }
        )
    rows.sort(key=lambda r: float(r.get("netPnl") or 0), reverse=True)
    return rows
