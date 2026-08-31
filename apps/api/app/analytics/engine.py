from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable

EPS = 1e-12


def _f(x: Any, default: float = 0.0) -> float:
    try:
        if x is None:
            return default
        return float(x)
    except (TypeError, ValueError):
        return default


def clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def tanh01(x: float, scale: float) -> float:
    return 0.5 + 0.5 * math.tanh(x / max(scale, EPS))


def z_to_score(z: float) -> float:
    return clip(50.0 + 12.5 * clip(z, -4.0, 4.0), 0.0, 100.0)


def percentile_ranks(values: list[float]) -> list[float]:
    n = len(values)
    if n == 0:
        return []
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0
        score = 100.0 * avg / max(n - 1, 1)
        for k in range(i, j + 1):
            ranks[order[k]] = score
        i = j + 1
    return ranks


def mean(xs: Iterable[float]) -> float:
    seq = list(xs)
    return sum(seq) / len(seq) if seq else 0.0


def stdev(xs: Iterable[float]) -> float:
    seq = list(xs)
    if len(seq) < 2:
        return 0.0
    m = mean(seq)
    return math.sqrt(sum((x - m) ** 2 for x in seq) / (len(seq) - 1))


def log_returns(closes: list[float]) -> list[float]:
    out: list[float] = []
    for a, b in zip(closes, closes[1:]):
        if a > 0 and b > 0:
            out.append(math.log(b / a))
    return out


def realized_vol(closes: list[float], periods_per_year: float) -> float:
    rs = log_returns(closes)
    if len(rs) < 2:
        return 0.0
    return stdev(rs) * math.sqrt(periods_per_year)


def parkinson_vol(highs: list[float], lows: list[float], periods_per_year: float) -> float:
    terms: list[float] = []
    for h, low in zip(highs, lows):
        if h > 0 and low > 0 and h >= low:
            terms.append(math.log(h / low) ** 2)
    n = len(terms)
    if n == 0:
        return 0.0
    return math.sqrt(sum(terms) / (4.0 * n * math.log(2.0))) * math.sqrt(periods_per_year)


def ema(values: list[float], span: int) -> list[float]:
    if not values:
        return []
    alpha = 2.0 / (span + 1.0)
    out = [values[0]]
    for x in values[1:]:
        out.append(alpha * x + (1.0 - alpha) * out[-1])
    return out


def roc(closes: list[float], bars: int) -> float:
    if len(closes) <= bars or closes[-1 - bars] <= 0:
        return 0.0
    return closes[-1] / closes[-1 - bars] - 1.0


def rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0
    gains: list[float] = []
    losses: list[float] = []
    for a, b in zip(closes[-(period + 1) : -1], closes[-period:]):
        d = b - a
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_gain = mean(gains)
    avg_loss = mean(losses)
    if avg_loss <= EPS:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return clip(100.0 - 100.0 / (1.0 + rs), 0.0, 100.0)


def atr_pct(highs: list[float], lows: list[float], closes: list[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 0.0
    trs: list[float] = []
    for i in range(1, len(closes)):
        trs.append(
            max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            )
        )
    atr = mean(trs[-period:])
    last = closes[-1]
    return (atr / last * 100.0) if last > 0 else 0.0


def macd_hist(closes: list[float]) -> float:
    if len(closes) < 35:
        return 0.0
    line = [a - b for a, b in zip(ema(closes, 12), ema(closes, 26))]
    signal = ema(line, 9)
    return line[-1] - signal[-1]


def structure_swings(highs: list[float], lows: list[float]) -> str:
    if len(highs) < 6:
        return "unknown"
    hh = highs[-1] > highs[-3] > highs[-5]
    hl = lows[-1] > lows[-3] > lows[-5]
    lh = highs[-1] < highs[-3] < highs[-5]
    ll = lows[-1] < lows[-3] < lows[-5]
    if hh and hl:
        return "higher_high_higher_low"
    if lh and ll:
        return "lower_high_lower_low"
    return "mixed"


DEFAULT_WEIGHTS: dict[str, float] = {
    "volatility": 0.20,
    "volume": 0.20,
    "momentum": 0.15,
    "trend": 0.15,
    "orderflow": 0.10,
    "liquidity": 0.10,
    "funding": 0.05,
    "anomaly": 0.05,
}


def normalize_weights(weights: dict[str, float] | None) -> dict[str, float]:
    src = dict(DEFAULT_WEIGHTS)
    if weights:
        src.update({k: float(v) for k, v in weights.items() if k in src})
    total = sum(src.values()) or 1.0
    return {k: v / total for k, v in src.items()}


def adx_like(highs: list[float], lows: list[float], closes: list[float], period: int = 14) -> float:
    if len(closes) < period + 2:
        return 0.0
    plus: list[float] = []
    minus: list[float] = []
    trs: list[float] = []
    for i in range(1, len(closes)):
        up = highs[i] - highs[i - 1]
        dn = lows[i - 1] - lows[i]
        plus.append(up if up > dn and up > 0 else 0.0)
        minus.append(dn if dn > up and dn > 0 else 0.0)
        trs.append(
            max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            )
        )
    if len(trs) < period:
        return 0.0
    atr = mean(trs[-period:])
    if atr <= EPS:
        return 0.0
    di_p = 100.0 * mean(plus[-period:]) / atr
    di_m = 100.0 * mean(minus[-period:]) / atr
    s = di_p + di_m
    if s <= EPS:
        return 0.0
    dx = 100.0 * abs(di_p - di_m) / s
    return clip(dx, 0.0, 100.0)


PERIODS_YEAR = {
    "Min1": 365 * 24 * 60,
    "Min5": 365 * 24 * 12,
    "Min15": 365 * 24 * 4,
    "Min30": 365 * 24 * 2,
    "Min60": 365 * 24,
    "Hour4": 365 * 6,
    "Hour8": 365 * 3,
    "Day1": 365.0,
}


@dataclass
class Klines:
    interval: str
    time: list[int] = field(default_factory=list)
    open: list[float] = field(default_factory=list)
    high: list[float] = field(default_factory=list)
    low: list[float] = field(default_factory=list)
    close: list[float] = field(default_factory=list)
    vol: list[float] = field(default_factory=list)
    amount: list[float] = field(default_factory=list)

    @classmethod
    def from_api(cls, interval: str, data: dict[str, Any] | None) -> "Klines":
        data = data or {}
        return cls(
            interval=interval,
            time=[int(x) for x in data.get("time") or []],
            open=[_f(x) for x in data.get("open") or []],
            high=[_f(x) for x in data.get("high") or []],
            low=[_f(x) for x in data.get("low") or []],
            close=[_f(x) for x in data.get("close") or []],
            vol=[_f(x) for x in data.get("vol") or []],
            amount=[_f(x) for x in data.get("amount") or []],
        )


@dataclass
class DepthFeat:
    spread_bps: float = 0.0
    mid: float = 0.0
    bid_notional_near: float = 0.0
    ask_notional_near: float = 0.0
    imbalance: float = 0.5


def depth_features(book: dict[str, Any] | None, near_frac: float = 0.005) -> DepthFeat:
    if not book:
        return DepthFeat()
    bids = book.get("bids") or []
    asks = book.get("asks") or []
    if not bids or not asks:
        return DepthFeat()
    bid = _f(bids[0][0])
    ask = _f(asks[0][0])
    mid = (bid + ask) / 2.0 if bid > 0 and ask > 0 else 0.0
    spread_bps = ((ask - bid) / mid * 1e4) if mid > 0 else 0.0
    lo, hi = mid * (1 - near_frac), mid * (1 + near_frac)
    bn = sum(_f(p) * _f(v) for p, v, *_ in bids if _f(p) >= lo)
    an = sum(_f(p) * _f(v) for p, v, *_ in asks if _f(p) <= hi)
    tot = bn + an
    imb = bn / tot if tot > 0 else 0.5
    return DepthFeat(spread_bps, mid, bn, an, imb)


@dataclass
class FlowFeat:
    buy_share: float = 0.5
    trade_count: int = 0
    notional: float = 0.0


def deal_features(deals: list[dict[str, Any]] | None) -> FlowFeat:
    if not deals:
        return FlowFeat()
    buy = sell = 0.0
    notion = 0.0
    for d in deals:
        px, qty = _f(d.get("p")), _f(d.get("v"))
        notion += px * qty
        if int(d.get("T") or 0) == 1:
            buy += qty
        else:
            sell += qty
    tot = buy + sell
    return FlowFeat(buy / tot if tot > 0 else 0.5, len(deals), notion)


@dataclass
class SymbolIntel:
    symbol: str
    last: float
    change_24h: float
    range_24h: float
    volume_24h: float
    amount_24h: float
    hold_vol: float
    funding_rate: float
    index_price: float
    fair_price: float
    r7: float
    r30: float
    spread_bps: float
    volatility_score: float
    momentum_score: float
    volume_anomaly_score: float
    liquidity_score: float
    trend_score: float
    order_flow_score: float
    funding_score: float
    persistence_score: float
    opportunity_score: float
    trend_direction: str
    market_regime: str
    vol_increasing: bool
    unusual_vol: bool
    volume_increasing: bool
    price_accelerating: bool
    momentum_increasing: bool
    volume_confirms: bool
    flow_bias: str
    liquidity_ok: bool
    funding_extreme: bool
    trend_persistent: bool
    coverage: str
    answers: dict[str, str]
    rank: int = 0
    tags: list[str] = field(default_factory=list)
    reasons: dict[str, list[str]] = field(default_factory=dict)
    features: dict[str, float] = field(default_factory=dict)
    anomaly_score: float = 0.0
    volume_score: float = 0.0
    overall_score: float = 0.0


def _rr(ticker: dict[str, Any], key: str) -> float:
    rr = ticker.get("riseFallRates") or {}
    return _f(rr.get(key))


def ticker_range_pct(t: dict[str, Any]) -> float:
    last = _f(t.get("lastPrice"))
    if last <= 0:
        return 0.0
    return (_f(t.get("high24Price")) - _f(t.get("lower24Price"))) / last


def consecutive_high_range(kl: Klines | None) -> tuple[float, int]:
    if not kl or len(kl.close) < 12:
        return 0.0, 0
    ranges = [(h - low) / c if c > 0 else 0.0 for h, low, c in zip(kl.high, kl.low, kl.close)]
    cut = sorted(ranges)[int(0.9 * (len(ranges) - 1))]
    n = 0
    for x in reversed(ranges):
        if x >= cut and cut > 0:
            n += 1
        else:
            break
    return clip(100.0 * n / 18.0, 0.0, 100.0), n


def classify_regime(
    vol: float,
    trend: float,
    mom: float,
    direction: str,
    volume_confirms: bool,
    funding_extreme: bool,
    flow_bias: str,
    range_expanding: bool,
) -> str:
    high_vol = vol >= 75
    strong_trend = trend >= 65
    if high_vol and strong_trend and volume_confirms:
        if funding_extreme and flow_bias not in ("neutral", direction):
            return "reversal"
        return "breakout" if range_expanding else "continuation"
    if high_vol and not strong_trend:
        return "high_vol_chop" if mom < 55 else "noise"
    if not high_vol and strong_trend:
        return "low_vol_trend"
    if not high_vol:
        return "low_vol_chop"
    return "high_vol_trend"


def score_universe(
    tickers: list[dict[str, Any]],
    klines: dict[str, dict[str, Klines]] | None = None,
    depths: dict[str, DepthFeat] | None = None,
    flows: dict[str, FlowFeat] | None = None,
    funding_hist_std: dict[str, tuple[float, float]] | None = None,
    weights: dict[str, float] | None = None,
) -> list[SymbolIntel]:
    klines = klines or {}
    depths = depths or {}
    flows = flows or {}
    funding_hist_std = funding_hist_std or {}
    w = normalize_weights(weights)

    n = len(tickers)
    ranges = [ticker_range_pct(t) for t in tickers]
    abs_ret = [abs(_f(t.get("riseFallRate"))) for t in tickers]
    vols = [_f(t.get("volume24")) for t in tickers]
    amounts = [_f(t.get("amount24")) for t in tickers]
    abs_fund = [abs(_f(t.get("fundingRate"))) for t in tickers]
    abs_r7 = [abs(_rr(t, "r7")) for t in tickers]
    abs_r30 = [abs(_rr(t, "r30")) for t in tickers]
    spreads_proxy = []
    for t in tickers:
        last = _f(t.get("lastPrice"))
        bid, ask = _f(t.get("bid1")), _f(t.get("ask1"))
        mid = (bid + ask) / 2.0 if bid and ask else last
        spreads_proxy.append(((ask - bid) / mid * 1e4) if mid > 0 and ask >= bid else 0.0)

    p_range = percentile_ranks(ranges)
    p_ret = percentile_ranks(abs_ret)
    p_vol = percentile_ranks(vols)
    p_amt = percentile_ranks(amounts)
    p_fund = percentile_ranks(abs_fund)
    p_r7 = percentile_ranks(abs_r7)
    p_r30 = percentile_ranks(abs_r30)
    p_spread = percentile_ranks(spreads_proxy)

    out: list[SymbolIntel] = []
    for i, t in enumerate(tickers):
        symbol = str(t.get("symbol") or "")
        last = _f(t.get("lastPrice"))
        chg = _f(t.get("riseFallRate"))
        r7, r30 = _rr(t, "r7"), _rr(t, "r30")
        fund = _f(t.get("fundingRate"))
        kl_map = klines.get(symbol) or {}
        hour4 = kl_map.get("Hour4")
        day1 = kl_map.get("Day1")
        min60 = kl_map.get("Min60")
        min15 = kl_map.get("Min15")

        rv = 0.0
        pk = 0.0
        vol_increasing = False
        range_expanding = False
        if hour4 and len(hour4.close) >= 20:
            py = PERIODS_YEAR["Hour4"]
            rv = realized_vol(hour4.close, py)
            pk = parkinson_vol(hour4.high, hour4.low, py)
            if len(hour4.close) >= 40:
                rv_short = realized_vol(hour4.close[-20:], py)
                rv_long = realized_vol(hour4.close[-40:], py)
                vol_increasing = rv_short > rv_long * 1.15
                r_short = mean(
                    [
                        (h - low) / c
                        for h, low, c in zip(hour4.high[-12:], hour4.low[-12:], hour4.close[-12:])
                        if c > 0
                    ]
                )
                r_long = mean(
                    [
                        (h - low) / c
                        for h, low, c in zip(hour4.high[-36:], hour4.low[-36:], hour4.close[-36:])
                        if c > 0
                    ]
                )
                range_expanding = r_short > r_long * 1.2
        persist_score, persist_bars = consecutive_high_range(hour4) if hour4 else (0.0, 0)
        if persist_bars == 0 and day1 and len(day1.close) >= 5:
            persist_score, persist_bars = consecutive_high_range(day1)

        vol_score = clip(
            0.40 * p_range[i]
            + 0.20 * p_ret[i]
            + 0.15 * p_r7[i]
            + 0.15 * p_r30[i]
            + 0.10 * persist_score,
            0,
            100,
        )
        if rv > 0:
            # mix in annualized RV via tanh; 200% vol ~ high
            vol_score = clip(0.7 * vol_score + 0.3 * 100.0 * tanh01(max(rv, pk), 1.5), 0, 100)

        roc_1h = roc(min60.close, 1) if min60 else chg / 24.0
        roc_4h = roc(hour4.close, 1) if hour4 else chg / 6.0
        roc_1d = roc(day1.close, 1) if day1 else chg
        accel = roc_1h - roc_4h
        mom_mag = 100.0 * tanh01(abs(roc_1h) * 4 + abs(roc_4h) + abs(roc_1d) * 0.5, 0.8)
        mom_score = clip(0.55 * mom_mag + 0.25 * p_ret[i] + 0.20 * 100.0 * tanh01(abs(accel), 0.15), 0, 100)
        momentum_increasing = abs(roc_1h) > abs(roc_4h) * 1.1
        price_accelerating = abs(accel) > 0.01 and (roc_1h * chg >= 0)

        vol_anom = clip(0.6 * p_vol[i] + 0.4 * p_amt[i], 0, 100)
        volume_increasing = False
        if min60 and len(min60.vol) >= 20:
            sma = mean(min60.vol[-20:])
            volume_increasing = min60.vol[-1] > sma * 1.3
            if sma > 0:
                vol_anom = clip(0.5 * vol_anom + 0.5 * 100.0 * tanh01(min60.vol[-1] / sma - 1.0, 1.0), 0, 100)

        dfeat = depths.get(symbol) or DepthFeat(spread_bps=spreads_proxy[i])
        spread = dfeat.spread_bps if dfeat.spread_bps > 0 else spreads_proxy[i]
        depth_notional = dfeat.bid_notional_near + dfeat.ask_notional_near
        liq = clip(
            0.55 * (100.0 - p_spread[i])
            + 0.45 * 100.0 * tanh01(math.log1p(depth_notional), 12.0 if depth_notional else 1.0),
            0,
            100,
        )
        if depth_notional == 0:
            liq = clip(100.0 - p_spread[i], 0, 100)
        liquidity_ok = spread < 25.0 or dfeat.spread_bps == 0 and spreads_proxy[i] < 15

        ffeat = flows.get(symbol) or FlowFeat()
        flow_score = clip(50.0 + (ffeat.buy_share - 0.5) * 160.0, 0, 100)
        if ffeat.trade_count == 0 and dfeat.mid > 0:
            flow_score = clip(50.0 + (dfeat.imbalance - 0.5) * 140.0, 0, 100)
        if ffeat.buy_share > 0.58 or dfeat.imbalance > 0.58:
            flow_bias = "bullish"
        elif ffeat.buy_share < 0.42 or dfeat.imbalance < 0.42:
            flow_bias = "bearish"
        else:
            flow_bias = "neutral"

        mu_f, sd_f = funding_hist_std.get(symbol, (0.0, 0.0))
        z_f = (fund - mu_f) / sd_f if sd_f > EPS else fund / 0.0005
        fund_score = clip(0.5 * p_fund[i] + 0.5 * z_to_score(abs(z_f) if sd_f else fund / 0.0003), 0, 100)
        funding_extreme = abs(fund) >= 0.001 or abs(z_f) >= 2.5

        trend_raw = 0.0
        direction = "flat"
        if hour4 and len(hour4.close) >= 30:
            e12 = ema(hour4.close, 12)[-1]
            e26 = ema(hour4.close, 26)[-1]
            e50 = ema(hour4.close, 50)[-1] if len(hour4.close) >= 50 else e26
            slope = (e12 - e26) / last if last else 0.0
            adx = adx_like(hour4.high, hour4.low, hour4.close)
            aligned = 1.0 if (e12 > e26 > e50) or (e12 < e26 < e50) else 0.35
            trend_raw = clip(0.5 * adx + 0.5 * 100.0 * tanh01(abs(slope) * 80, 1.0) * aligned, 0, 100)
            if e12 > e26 and roc_4h > 0:
                direction = "up"
            elif e12 < e26 and roc_4h < 0:
                direction = "down"
        else:
            if chg > 0.02:
                direction = "up"
            elif chg < -0.02:
                direction = "down"
            trend_raw = clip(abs(chg) * 200.0, 0, 100)
        signs = []
        series = hour4.close if hour4 else []
        for a, b in zip(series[-12:], series[-11:]):
            signs.append(1 if b >= a else -1)
        persist_dir = abs(sum(signs)) / len(signs) if signs else abs(chg) / max(abs(chg), 0.05)
        trend_persistent = persist_dir >= 0.66 or persist_bars >= 6
        trend_score = clip(0.7 * trend_raw + 0.3 * persist_dir * 100.0, 0, 100)

        volume_confirms = (chg >= 0 and ffeat.buy_share >= 0.5) or (chg < 0 and ffeat.buy_share <= 0.5)
        if ffeat.trade_count == 0:
            volume_confirms = volume_increasing or p_vol[i] >= 60

        coverage = "ticker"
        if hour4:
            coverage = "ticker+kline"
        if symbol in depths or symbol in flows:
            coverage = "full" if hour4 else "ticker+micro"

        unusual = p_range[i] >= 95 or vol_score >= 85 or persist_bars >= 6
        anomaly_score = clip(0.5 * vol_score + 0.3 * persist_score + 0.2 * (100.0 if unusual else 0.0), 0, 100)
        volume_score = vol_anom
        opp = clip(
            w["volatility"] * vol_score
            + w["volume"] * volume_score
            + w["momentum"] * mom_score
            + w["trend"] * trend_score
            + w["orderflow"] * flow_score
            + w["liquidity"] * liq
            + w["funding"] * fund_score
            + w["anomaly"] * anomaly_score,
            0,
            100,
        )

        regime = classify_regime(
            vol_score,
            trend_score,
            mom_score,
            direction,
            volume_confirms,
            funding_extreme,
            flow_bias,
            range_expanding,
        )
        tags: list[str] = []
        if direction == "up" and trend_score >= 55:
            tags.append("TRENDING_UP")
        if direction == "down" and trend_score >= 55:
            tags.append("TRENDING_DOWN")
        if trend_score < 40:
            tags.append("RANGING")
        if vol_score >= 75:
            tags.append("HIGH_VOLATILITY")
        elif vol_score < 35:
            tags.append("LOW_VOLATILITY")
        if regime == "breakout" or (range_expanding and direction == "up" and volume_confirms):
            tags.append("BREAKOUT")
        if range_expanding and direction == "down" and volume_confirms:
            tags.append("BREAKDOWN")
        if regime == "reversal":
            tags.append("REVERSAL")
        if mom_score >= 70:
            tags.append("MOMENTUM")
        if volume_score >= 70 or volume_increasing:
            tags.append("VOLUME_ANOMALY")
        if not tags:
            tags.append("UNKNOWN")

        src_kl = min15 or min60 or hour4
        rsi_v = rsi(src_kl.close) if src_kl else 50.0
        atr_v = atr_pct(src_kl.high, src_kl.low, src_kl.close) if src_kl else ranges[i] * 100.0
        macd_v = macd_hist(src_kl.close) if src_kl else 0.0
        swing = structure_swings(src_kl.high, src_kl.low) if src_kl else "unknown"
        dist_high = (last / _f(t.get("high24Price")) - 1.0) if _f(t.get("high24Price")) else 0.0
        dist_low = (last / _f(t.get("lower24Price")) - 1.0) if _f(t.get("lower24Price")) else 0.0

        pos: list[str] = []
        neg: list[str] = []
        pos.append(f"Volatility {p_range[i]:.0f}th percentile of universe (24h range {ranges[i]*100:.1f}%)")
        if volume_increasing or volume_score >= 65:
            pos.append(f"Volume anomaly score {volume_score:.0f}")
        if mom_score >= 60:
            pos.append(f"Momentum score {mom_score:.0f}; acceleration {'yes' if price_accelerating else 'no'}")
        if flow_bias != "neutral":
            pos.append(f"Order flow {flow_bias} (score {flow_score:.0f})")
        if trend_persistent:
            pos.append(f"Trend persistent ({direction})")
        if not liquidity_ok:
            neg.append(f"Liquidity thin vs universe (spread {spread:.1f} bps)")
        if funding_extreme:
            neg.append(f"Funding elevated at {fund:.6f}")
        if vol_score < 40:
            neg.append("Volatility quiet vs peers")
        if not pos:
            pos.append("No strong positive factor vs universe")

        answers = {
            "vol_increasing": "yes" if vol_increasing else "no" if hour4 else "unknown (need klines)",
            "vol_unusual": f"{p_range[i]:.0f}th percentile 24h range; score {vol_score:.0f}",
            "volume_increasing": "yes" if volume_increasing else "no" if min60 else "unknown",
            "price_accelerating": "yes" if price_accelerating else "no",
            "momentum_increasing": "yes" if momentum_increasing else "no",
            "volume_supported": "yes" if volume_confirms else "no",
            "order_flow": flow_bias,
            "liquidity_sufficient": "yes" if liquidity_ok else "thin",
            "funding_extreme": "yes" if funding_extreme else "no",
            "trend_persistent": "yes" if trend_persistent else "no",
            "structure": regime,
            "vs_universe": f"24h range rank {p_range[i]:.0f}/100, |24h return| rank {p_ret[i]:.0f}/100",
            "tags": ",".join(tags),
            "rsi": f"{rsi_v:.1f}",
            "atr_pct": f"{atr_v:.3f}",
            "swing": swing,
        }

        out.append(
            SymbolIntel(
                symbol=symbol,
                last=last,
                change_24h=chg,
                range_24h=ranges[i],
                volume_24h=_f(t.get("volume24")),
                amount_24h=_f(t.get("amount24")),
                hold_vol=_f(t.get("holdVol")),
                funding_rate=fund,
                index_price=_f(t.get("indexPrice")),
                fair_price=_f(t.get("fairPrice")),
                r7=r7,
                r30=r30,
                spread_bps=spread,
                volatility_score=round(vol_score, 2),
                momentum_score=round(mom_score, 2),
                volume_anomaly_score=round(vol_anom, 2),
                liquidity_score=round(liq, 2),
                trend_score=round(trend_score, 2),
                order_flow_score=round(flow_score, 2),
                funding_score=round(fund_score, 2),
                persistence_score=round(persist_score, 2),
                opportunity_score=round(opp, 2),
                trend_direction=direction,
                market_regime=regime,
                vol_increasing=vol_increasing,
                unusual_vol=unusual,
                volume_increasing=volume_increasing,
                price_accelerating=price_accelerating,
                momentum_increasing=momentum_increasing,
                volume_confirms=volume_confirms,
                flow_bias=flow_bias,
                liquidity_ok=liquidity_ok,
                funding_extreme=funding_extreme,
                trend_persistent=trend_persistent,
                coverage=coverage,
                answers=answers,
                tags=tags,
                reasons={"positive": pos, "negative": neg},
                features={
                    "rsi": round(rsi_v, 2),
                    "atrPct": round(atr_v, 4),
                    "macdHist": round(macd_v, 6),
                    "roc1h": round(roc_1h, 6),
                    "roc4h": round(roc_4h, 6),
                    "roc1d": round(roc_1d, 6),
                    "accel": round(accel, 6),
                    "distHigh24": round(dist_high, 6),
                    "distLow24": round(dist_low, 6),
                    "rangePctile": round(p_range[i], 2),
                    "volumePctile": round(p_vol[i], 2),
                },
                anomaly_score=round(anomaly_score, 2),
                volume_score=round(volume_score, 2),
                overall_score=round(opp, 2),
            )
        )

    out.sort(key=lambda x: x.opportunity_score, reverse=True)
    for i, row in enumerate(out, start=1):
        row.rank = i
    return out


def intel_to_dict(row: SymbolIntel) -> dict[str, Any]:
    return {
        "rank": row.rank,
        "symbol": row.symbol,
        "last": row.last,
        "change24h": row.change_24h,
        "range24h": row.range_24h,
        "volume24h": row.volume_24h,
        "amount24h": row.amount_24h,
        "openInterest": row.hold_vol,
        "fundingRate": row.funding_rate,
        "indexPrice": row.index_price,
        "fairPrice": row.fair_price,
        "r7": row.r7,
        "r30": row.r30,
        "spreadBps": row.spread_bps,
        "scores": {
            "volatility": row.volatility_score,
            "momentum": row.momentum_score,
            "volume": row.volume_score,
            "volumeAnomaly": row.volume_anomaly_score,
            "liquidity": row.liquidity_score,
            "trend": row.trend_score,
            "orderFlow": row.order_flow_score,
            "funding": row.funding_score,
            "persistence": row.persistence_score,
            "anomaly": row.anomaly_score,
            "opportunity": row.opportunity_score,
            "overall": row.overall_score,
        },
        "trendDirection": row.trend_direction,
        "marketRegime": row.market_regime,
        "tags": row.tags,
        "reasons": row.reasons,
        "features": row.features,
        "flags": {
            "volIncreasing": row.vol_increasing,
            "unusualVol": row.unusual_vol,
            "volumeIncreasing": row.volume_increasing,
            "priceAccelerating": row.price_accelerating,
            "momentumIncreasing": row.momentum_increasing,
            "volumeConfirms": row.volume_confirms,
            "flowBias": row.flow_bias,
            "liquidityOk": row.liquidity_ok,
            "fundingExtreme": row.funding_extreme,
            "trendPersistent": row.trend_persistent,
        },
        "coverage": row.coverage,
        "answers": row.answers,
    }
