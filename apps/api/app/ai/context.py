"""Compact JSON context for analysts. Never dumps raw 2000-bar series or secrets."""

from __future__ import annotations

from typing import Any

from app.ai.cache import context_hash
from app.trading.mtf import to_ms

TF_ORDER = ("Min5", "Min15", "Min60", "Hour4", "Day1")
BAR_CAP = 40


def compact_ohlc(klines: dict[str, Any] | None, tfs: tuple[str, ...] = TF_ORDER, n: int = BAR_CAP) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for tf in tfs:
        series = (klines or {}).get(tf)
        bars = _last_bars(series, n)
        if bars:
            out[tf] = bars
    return out


def _last_bars(series: Any, n: int) -> list[dict[str, Any]]:
    if series is None:
        return []
    times = opens = highs = lows = closes = vols = None
    if hasattr(series, "time") and hasattr(series, "close"):
        times, opens, highs, lows, closes, vols = series.time, series.open, series.high, series.low, series.close, series.vol
    elif isinstance(series, dict):
        if series.get("time") and series.get("close"):
            times = series["time"]
            opens = series.get("open") or []
            highs = series.get("high") or []
            lows = series.get("low") or []
            closes = series["close"]
            vols = series.get("vol") or []
        elif isinstance(series.get("rows"), list):
            rows = series["rows"][-n:]
            compact = []
            for r in rows:
                if not isinstance(r, (list, tuple)) or len(r) < 5:
                    continue
                compact.append(
                    {
                        "t": to_ms(r[0]),
                        "o": _f(r[1]),
                        "h": _f(r[2]),
                        "l": _f(r[3]),
                        "c": _f(r[4]),
                        "v": _f(r[5]) if len(r) > 5 else None,
                    }
                )
            return compact
    if not times or not closes:
        return []
    start = max(0, len(closes) - n)
    compact = []
    for i in range(start, len(closes)):
        compact.append(
            {
                "t": to_ms(times[i]) if i < len(times) else None,
                "o": _f(opens[i]) if opens and i < len(opens) else None,
                "h": _f(highs[i]) if highs and i < len(highs) else None,
                "l": _f(lows[i]) if lows and i < len(lows) else None,
                "c": _f(closes[i]),
                "v": _f(vols[i]) if vols and i < len(vols) else None,
            }
        )
    return compact


def build(
    *,
    symbol: str,
    intel: dict[str, Any] | None,
    klines: dict[str, Any] | None,
    depth: dict[str, Any] | None,
    features: dict[str, Any] | None,
    signal: dict[str, Any] | None,
    news: list[dict[str, Any]] | None,
    btc: dict[str, Any] | None,
    as_of_ts: float | None = None,
) -> dict[str, Any]:
    flags = ((intel or {}).get("flags") or {}) if intel else {}
    scores = ((intel or {}).get("scores") or {}) if intel else {}
    snap = {
        k: (intel or {}).get(k)
        for k in ("last", "change24h", "volume24h", "turnover24h", "fundingRate", "openInterest", "fairPrice", "indexPrice")
        if intel and (intel.get(k) is not None)
    }
    ctx = {
        "symbol": symbol,
        "asOfTs": as_of_ts,
        "intel": {**snap, "flags": flags, "scores": scores, "regime": (intel or {}).get("regime") or (intel or {}).get("marketRegime")},
        "ohlc": compact_ohlc(klines),
        "features": _feature_snapshot(features),
        "depth": _depth_summary(depth),
        "btc": {k: (btc or {}).get(k) for k in ("symbol", "last", "change24h", "fundingRate") if btc},
        "newsIds": [n.get("id") for n in (news or [])[:8] if n.get("id")],
        "news": [
            {
                "id": n.get("id"),
                "eventType": n.get("eventType"),
                "direction": n.get("direction"),
                "impact": n.get("impactNow") or n.get("impact"),
                "publishedAt": n.get("publishedAt"),
            }
            for n in (news or [])[:6]
        ],
        "signal": _signal_slice(signal),
        "activity": None,
    }
    try:
        from app.trading.activity.engine import get_row
        from app.trading.activity.rank import ai_context
        from app.storage.memory import STORE

        ctx["activity"] = ai_context(get_row(STORE, symbol, "15m"))
    except Exception:
        pass
    ctx["contextHash"] = context_hash({k: v for k, v in ctx.items() if k != "contextHash"})
    return ctx


def _feature_snapshot(features: dict[str, Any] | None) -> dict[str, Any]:
    if not features:
        return {}
    values = features.get("values") if isinstance(features.get("values"), dict) else features
    keep = (
        "rsi",
        "RSI",
        "atr",
        "ATR",
        "ema_fast",
        "EMA21",
        "ema_slow",
        "EMA50",
        "vwap",
        "macd_hist",
        "adx",
        "ADX",
        "bb_pct",
        "breakout_level",
        "swing_high",
        "swing_low",
        "regime",
        "session",
        "ret_1",
        "ret_5",
        "vol_z",
        "relative_volume",
    )
    return {k: values.get(k) for k in keep if values.get(k) is not None}


def _depth_summary(depth: dict[str, Any] | None) -> dict[str, Any]:
    if not depth:
        return {}
    bids = depth.get("bids") or []
    asks = depth.get("asks") or []
    return {
        "bidN": len(bids),
        "askN": len(asks),
        "bestBid": _lvl(bids, 0),
        "bestAsk": _lvl(asks, 0),
        "imbalance": depth.get("imbalance"),
    }


def _lvl(side: list[Any], i: int) -> float | None:
    if i >= len(side):
        return None
    row = side[i]
    if isinstance(row, (list, tuple)) and row:
        return _f(row[0])
    if isinstance(row, dict):
        return _f(row.get("price") or row.get("p"))
    return None


def _signal_slice(sig: dict[str, Any] | None) -> dict[str, Any] | None:
    if not sig:
        return None
    return {
        "id": sig.get("id"),
        "direction": sig.get("direction"),
        "status": sig.get("status"),
        "strategyId": sig.get("strategyId") or sig.get("strategy"),
        "ruleScore": sig.get("confidenceScore") or sig.get("ruleScore"),
        "reasons": (sig.get("reasons") or [])[:8] if isinstance(sig.get("reasons"), list) else sig.get("reasons"),
        "conditions": (sig.get("conditions") or [])[:12] if isinstance(sig.get("conditions"), list) else sig.get("conditions"),
        "entry": sig.get("entry"),
        "stopLoss": sig.get("stopLoss"),
        "timeframe": sig.get("timeframe"),
        "setup": sig.get("setup"),
    }


def _f(x: Any) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None
