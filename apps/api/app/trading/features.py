"""Deterministic OHLC/volume/order-flow features. Reuses analytics.engine indicators."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.analytics.engine import (
    Klines,
    atr_pct,
    ema,
    mean,
    percentile_ranks,
    roc,
    rsi,
    stdev,
    _f,
)
from app.trading.versions import FEATURE_VERSION

TF_MAP = {
    "1m": "Min1",
    "5m": "Min5",
    "15m": "Min15",
    "30m": "Min30",
    "1h": "Min60",
    "4h": "Hour4",
    "8h": "Hour8",
    "1d": "Day1",
}
OURBIT_TO_TF = {v: k for k, v in TF_MAP.items()}

VOLUME_RULES = {"normal": 1.5, "elevated": 2.0, "high": 3.0}
RANGE_LOOKBACKS = (10, 20, 50)


@dataclass
class Feature:
    name: str
    value: float
    timestamp: int
    symbol: str
    timeframe: str
    calculation_version: str = FEATURE_VERSION


def sma(values: list[float], n: int) -> float:
    if len(values) < n or n <= 0:
        return 0.0
    return mean(values[-n:])


def atr_abs(highs: list[float], lows: list[float], closes: list[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 0.0
    trs: list[float] = []
    for i in range(1, len(closes)):
        trs.append(
            max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        )
    return mean(trs[-period:])


def classify_vol(ratio: float) -> str:
    if ratio >= 2.0:
        return "EXTREME"
    if ratio >= 1.4:
        return "HIGH"
    if ratio >= 0.7:
        return "NORMAL"
    return "LOW"


def classify_volume(rel: float, rules: dict[str, float] | None = None) -> str:
    r = rules or VOLUME_RULES
    if rel > r["high"]:
        return "EXTREME"
    if rel >= r["elevated"]:
        return "HIGH"
    if rel >= r["normal"]:
        return "ELEVATED"
    return "NORMAL"


def classify_funding(rate: float) -> str:
    a = abs(rate)
    if a >= 0.0015:
        return "POSITIVE_EXTREME" if rate > 0 else "NEGATIVE_EXTREME"
    if a >= 0.0004:
        return "POSITIVE" if rate > 0 else "NEGATIVE"
    return "NEUTRAL"


def classify_flow(imbalance: float) -> str:
    if imbalance >= 0.25:
        return "STRONG_BUY"
    if imbalance >= 0.08:
        return "BUY"
    if imbalance <= -0.25:
        return "STRONG_SELL"
    if imbalance <= -0.08:
        return "SELL"
    return "NEUTRAL"


def classify_liquidity(spread_pct: float, depth: float) -> str:
    if spread_pct > 0.25 or depth <= 0:
        return "LOW"
    if spread_pct < 0.04 and depth > 0:
        return "HIGH"
    return "NORMAL"


def wick_pcts(o: float, h: float, low: float, c: float) -> tuple[float, float, float]:
    rng = h - low
    if rng <= 0:
        return 0.0, 0.0, 0.0
    body = abs(c - o)
    upper = h - max(c, o)
    lower = min(c, o) - low
    return body / rng, upper / rng, lower / rng


def notional_series(kl: Klines) -> list[float] | None:
    """USDT notional per bar (`kl.amount`), or None when the series is unusable.

    Fail closed — never substitute `kl.vol` (contract count). Requires `amount` at
    least as long as `close`, and a strictly positive last bar.
    """
    n = len(kl.close)
    amt = kl.amount or []
    if n == 0 or len(amt) < n:
        return None
    series = amt[-n:]
    last = series[-1]
    if last is None or float(last) <= 0:
        return None
    return [0.0 if x is None else float(x) for x in series]


def compute_features(
    symbol: str,
    timeframe: str,
    kl: Klines,
    ts_ms: int,
    *,
    funding: float = 0.0,
    depth: dict[str, Any] | None = None,
    volume_rules: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Return a strategy-ready feature snapshot plus Feature records."""
    c, h, low, o, v = kl.close, kl.high, kl.low, kl.open, kl.vol
    n = len(c)
    last = c[-1] if n else 0.0
    records: list[Feature] = []

    def add(name: str, value: float) -> None:
        records.append(Feature(name, float(value), ts_ms, symbol, timeframe))

    bars_map = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240, "8h": 480, "1d": 1440}
    tf_key = timeframe if timeframe in bars_map else OURBIT_TO_TF.get(timeframe, timeframe)
    add("return_1m", roc(c, 1) if n > 1 else 0.0)
    add("return_5m", roc(c, min(5, max(n - 1, 1))) if n > 5 else (roc(c, 1) if n > 1 else 0.0))
    add("return_15m", roc(c, 15) if n > 15 else 0.0)
    add("return_30m", roc(c, 30) if n > 30 else 0.0)
    h1 = bars_map.get(tf_key, 1)
    add("return_1h", roc(c, max(1, 60 // max(h1, 1))) if n > 4 else roc(c, 1) if n > 1 else 0.0)
    add("return_4h", roc(c, 4) if n > 4 else 0.0)
    add("return_24h", roc(c, min(n - 1, max(1, 24 if "m" in str(timeframe).lower() or "Min" in str(timeframe) else 1))))
    add("price_change", (c[-1] - c[-2]) if n > 1 else 0.0)
    r1 = roc(c, 1) if n > 1 else 0.0
    r2 = roc(c, 2) if n > 2 else r1
    add("price_acceleration", r1 - r2)

    hi = max(h[-20:]) if n >= 2 else last
    lo_ = min(low[-20:]) if n >= 2 else last
    add("distance_from_high", (last / hi - 1.0) if hi else 0.0)
    add("distance_from_low", (last / lo_ - 1.0) if lo_ else 0.0)
    rng = (hi - lo_) / last if last else 0.0
    add("range_percentage", rng)
    body, uw, lw = wick_pcts(o[-1], h[-1], low[-1], c[-1]) if n else (0.0, 0.0, 0.0)
    add("candle_body_percentage", body)
    add("upper_wick_percentage", uw)
    add("lower_wick_percentage", lw)

    atr = atr_abs(h, low, c)
    atrp = atr_pct(h, low, c)
    atr_avg = atr_abs(h[:-14], low[:-14], c[:-14]) if n > 40 else atr
    ratio = (atr / atr_avg) if atr_avg > 0 else 1.0
    rets = [(c[i] / c[i - 1] - 1.0) for i in range(1, n) if c[i - 1] > 0]
    add("ATR", atr)
    add("ATR_percentage", atrp)
    add("rolling_stdev", stdev(c[-20:]) if n >= 20 else 0.0)
    add("rolling_return_volatility", stdev(rets[-20:]) if len(rets) >= 5 else 0.0)
    vol_series = [atr_pct(h[: i + 1], low[: i + 1], c[: i + 1]) for i in range(max(15, n - 40), n)]
    pct = percentile_ranks(vol_series)
    add("volatility_percentile", pct[-1] if pct else 50.0)
    add("volatility_ratio", ratio)

    # Volume ratios/classes are USDT notional (`kl.amount`), not contract count (`kl.vol`).
    # `v` (contracts) stays only for volume_to_liquidity vs order-book qty. Never fall back
    # from missing/zero amount to vol — fail closed so callers see UNAVAILABLE, not a proxy.
    amt = notional_series(kl)
    rel: float | None = None
    if amt is not None:
        na = len(amt)
        vsma = sma(amt, 20)
        vema = ema(amt, 20)[-1] if amt else 0.0
        rel = (amt[-1] / vsma) if vsma > 0 else 1.0
        add("volume_sma", vsma)
        add("volume_ema", vema)
        add("relative_volume", rel)
        add("volume_ratio", rel)
        add("volume_change", (amt[-1] / amt[-2] - 1.0) if na > 1 and amt[-2] else 0.0)
        add("volume_acceleration", (amt[-1] - 2 * amt[-2] + amt[-3]) if na > 3 else 0.0)
        add("volume_rel_prev", (amt[-2] / vsma) if na > 1 and vsma > 0 else rel)
        vp = percentile_ranks(amt[-60:] if na >= 10 else amt)
        add("volume_percentile", vp[-1] if vp else 50.0)
        vz = 0.0
        if na >= 20:
            m, s = mean(amt[-20:]), stdev(amt[-20:])
            vz = (amt[-1] - m) / s if s > 1e-12 else 0.0
        add("volume_zscore", vz)

    rsi_now = rsi(c)
    add("RSI", rsi_now)
    add("RSI_slope", (rsi_now - rsi(c[:-3])) if n > 18 else 0.0)
    add("ROC", roc(c, 10) if n > 10 else r1)
    add("momentum", last - c[-10] if n > 10 else 0.0)
    e9 = ema(c, 9)
    e21 = ema(c, 21)
    e50 = ema(c, 50)
    e200 = ema(c, 200)
    add("EMA9", e9[-1] if e9 else last)
    add("EMA21", e21[-1] if e21 else last)
    add("EMA50", e50[-1] if e50 else last)
    add("EMA200", e200[-1] if e200 else last)
    slope = 0.0
    if len(e21) >= 5 and last:
        slope = (e21[-1] - e21[-5]) / last
    add("EMA_slope", slope)
    mid = sma(c, 20)
    sd = stdev(c[-20:]) if n >= 20 else 0.0
    add("bollinger_mid", mid)
    add("bollinger_upper", mid + 2 * sd)
    add("bollinger_lower", mid - 2 * sd)
    add("bollinger_pct_b", ((last - (mid - 2 * sd)) / (4 * sd)) if sd > 0 else 0.5)

    n_break = 20
    hh = max(h[-n_break - 1 : -1]) if n > n_break + 1 else hi
    ll = min(low[-n_break - 1 : -1]) if n > n_break + 1 else lo_
    closed_up = n >= 2 and c[-1] > o[-1]
    closed_dn = n >= 2 and c[-1] < o[-1]
    add("breakout_level", hh)
    add("breakdown_level", ll)
    rel_ok = rel is not None and rel >= 1.5
    add("breakout_up", 1.0 if last > hh and rel_ok and closed_up else 0.0)
    add("breakdown", 1.0 if last < ll and rel_ok and closed_dn else 0.0)

    # Closed-bar extremes excluding the current bar, so a strategy can pick its lookback.
    for span in RANGE_LOOKBACKS:
        if n > span + 1:
            add(f"range_high_{span}", max(h[-span - 1 : -1]))
            add(f"range_low_{span}", min(low[-span - 1 : -1]))
        else:
            add(f"range_high_{span}", hi)
            add(f"range_low_{span}", lo_)

    bids = (depth or {}).get("bids") or []
    asks = (depth or {}).get("asks") or []
    bid_v = sum(_f(x[1]) for x in bids[:10])
    ask_v = sum(_f(x[1]) for x in asks[:10])
    tot = bid_v + ask_v
    imb = (bid_v - ask_v) / tot if tot else 0.0
    bid1 = _f(bids[0][0]) if bids else last
    ask1 = _f(asks[0][0]) if asks else last
    midpx = (bid1 + ask1) / 2.0 if bid1 and ask1 else last
    spread = ((ask1 - bid1) / midpx) if midpx else 0.0
    spread_pct = spread * 100.0
    add("bid_volume", bid_v)
    add("ask_volume", ask_v)
    add("bid_ask_ratio", (bid_v / ask_v) if ask_v else 1.0)
    add("orderbook_imbalance", imb)
    add("spread", spread)
    add("spread_percentage", spread_pct)
    add("depth", tot)
    add("top_bid_liquidity", bid_v)
    add("top_ask_liquidity", ask_v)
    add("depth_imbalance", imb)
    add("volume_to_liquidity", (v[-1] / tot) if tot else 0.0)
    add("current_funding", funding)
    add("funding_average", funding)
    add("funding_change", 0.0)
    add("funding_percentile", 50.0)
    add("funding_extreme", 1.0 if abs(funding) >= 0.0015 else 0.0)

    values = {f.name: f.value for f in records}
    if rel is None:
        for key in (
            "volume_sma",
            "volume_ema",
            "relative_volume",
            "volume_ratio",
            "volume_change",
            "volume_acceleration",
            "volume_rel_prev",
            "volume_percentile",
            "volume_zscore",
        ):
            values.setdefault(key, None)
    values.update(
        {
            "volatility_class": classify_vol(ratio),
            "volume_class": classify_volume(rel, volume_rules) if rel is not None else None,
            "funding_class": classify_funding(funding),
            "flow_class": classify_flow(imb),
            "liquidity_class": classify_liquidity(spread_pct, tot),
            "close": last,
            "open": o[-1] if o else last,
            "high": h[-1] if h else last,
            "low": low[-1] if low else last,
            "bars": float(n),
        }
    )
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "timestamp": ts_ms,
        "calculation_version": FEATURE_VERSION,
        "values": values,
        "records": [asdict(x) for x in records],
    }
