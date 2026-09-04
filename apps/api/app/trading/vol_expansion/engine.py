"""Refresh STORE.vol_expansion from closed Ourbit klines. Compute-only — no live fetch."""

from __future__ import annotations

import time
from typing import Any

from app.analytics.engine import Klines
from app.config import get_settings
from app.trading.features import compute_features
from app.trading.mtf import slice_completed
from app.trading.vol_expansion import metrics as M
from app.trading.vol_expansion.leverage import leverage_meta_for, parse_kv_table
from app.trading.vol_expansion.schema import EXCHANGE, PRIMARY_TFS, band_of
from app.trading.vol_expansion.score import classify_direction, classify_state, score_breakdown

# Bars on Min15 for window lengths (15m per bar)
_MIN15_BARS = {
    "1h": 4,
    "6h": 24,
    "12h": 48,
    "24h": 96,
    "3D": 288,
    "7D": 672,
    "30D": 2880,
}

# Bars on Min60
_MIN60_BARS = {
    "1h": 1,
    "6h": 6,
    "12h": 12,
    "24h": 24,
    "3D": 72,
    "7D": 168,
    "30D": 720,
}


def _kl(store: Any, symbol: str, ourbit_iv: str, ts_ms: int) -> Klines | None:
    raw = (store.klines.get(symbol) or {}).get(ourbit_iv)
    if not raw:
        return None
    kl = raw if isinstance(raw, Klines) else Klines.from_api(ourbit_iv, raw)
    closed = slice_completed({ourbit_iv: kl}, ts_ms).get(ourbit_iv)
    return closed if closed and closed.close else None


def _tf_change_pack(kl: Klines | None) -> dict[str, Any]:
    if not kl or len(kl.close) < 2:
        return {
            "signedChange": None,
            "absoluteChange": None,
            "rangePct": None,
            "avgAbsoluteChange": None,
            "status": "UNAVAILABLE",
        }
    o, c = float(kl.open[-1] or 0), float(kl.close[-1] or 0)
    h, low = float(kl.high[-1] or 0), float(kl.low[-1] or 0)
    return {
        "signedChange": M.bar_signed_change(o, c),
        "absoluteChange": M.bar_abs_change(o, c),
        "rangePct": M.bar_range_pct(o, h, low),
        "avgAbsoluteChange": M.avg_absolute_change(kl, 20),
        "status": "AVAILABLE",
    }


def _horizon_vols(kl15: Klines | None, kl60: Klines | None) -> dict[str, float | None]:
    """Average absolute bar change over calendar windows. Prefer Min15, fall back Min60."""
    out: dict[str, float | None] = {k: None for k in _MIN15_BARS}
    abs15 = M.abs_changes(kl15) if kl15 else []
    abs60 = M.abs_changes(kl60) if kl60 else []
    for name, n15 in _MIN15_BARS.items():
        v = M.window_avg_abs_from_series(abs15, n15)
        if v is None:
            n60 = _MIN60_BARS.get(name)
            if n60:
                v = M.window_avg_abs_from_series(abs60, n60)
        out[name] = v
    return out


def score_symbol(
    store: Any,
    symbol: str,
    *,
    timeframe: str = "15m",
    ts_ms: int | None = None,
) -> dict[str, Any] | None:
    ts = ts_ms if ts_ms is not None else int(time.time() * 1000)
    ticker = store.tickers.get(symbol) or {}
    intel = next((r for r in (store.intel or []) if r.get("symbol") == symbol), None) or {}

    packs: dict[str, dict[str, Any]] = {}
    signed_votes: dict[str, float | None] = {}
    # Native TFs
    for tf, ourbit in (("5m", "Min5"), ("15m", "Min15"), ("1h", "Min60"), ("4h", "Hour4"), ("24h", "Day1")):
        kl = _kl(store, symbol, ourbit, ts)
        packs[tf] = _tf_change_pack(kl)
        packs[tf]["source"] = "native"
        signed_votes[tf] = packs[tf].get("signedChange")

    # 12h derived from last 12× Min60 closes
    kl60 = _kl(store, symbol, "Min60", ts)
    if kl60 and len(kl60.close) >= 13:
        ch = M.price_change_across(kl60, 12)
        rng = M.hl_range_across(kl60, 12)
        packs["12h"] = {
            "signedChange": ch,
            "absoluteChange": abs(ch) if ch is not None else None,
            "rangePct": rng,
            "avgAbsoluteChange": M.avg_absolute_change(kl60, 12),
            "status": "AVAILABLE" if ch is not None else "UNAVAILABLE",
            "source": "derived_min60",
        }
        signed_votes["12h"] = ch
    else:
        packs["12h"] = {
            "signedChange": None,
            "absoluteChange": None,
            "rangePct": None,
            "avgAbsoluteChange": None,
            "status": "UNAVAILABLE",
            "source": "derived_min60",
            "note": "Need ≥13 Min60 bars; Hour12 not ingested",
        }

    kl15 = _kl(store, symbol, "Min15", ts)
    primary_tf = timeframe if timeframe in PRIMARY_TFS else "15m"
    primary_kl = {
        "5m": _kl(store, symbol, "Min5", ts),
        "15m": kl15,
        "1h": kl60,
        "4h": _kl(store, symbol, "Hour4", ts),
        "12h": kl60,
        "24h": _kl(store, symbol, "Day1", ts),
    }.get(primary_tf) or kl15 or kl60

    if not primary_kl or len(primary_kl.close) < 3:
        return None
    bootstrap = len(primary_kl.close) < 8

    horizons = _horizon_vols(kl15, kl60)
    current_vol = horizons.get("1h") or packs.get(primary_tf, {}).get("avgAbsoluteChange") or M.avg_absolute_change(primary_kl, 12)
    baseline_7d = horizons.get("7D")
    baseline_30d = horizons.get("30D")
    vol_ratio = M.volatility_ratio(current_vol, baseline_7d)
    settings = get_settings()
    decay = parse_kv_table(settings.vol_expansion_tf_decay_weights) or None
    ladder = M.acceleration_ladder(horizons, weights=decay)
    lev = leverage_meta_for(store, symbol, settings=settings)
    current_range_pct = (float(current_vol) * 100.0) if current_vol is not None else None
    eff = M.directional_efficiency(primary_kl, n=24 if primary_tf in ("5m", "15m") else 20)
    # relative-volume ratio/zscore: read from compute_features() (the same field strategy
    # gates/replay/funnel already use) instead of a local manual SMA, so this page's number
    # matches everywhere else. Gate on USDT-notional bar count ourselves (this module's own
    # "fail closed on missing data" contract) rather than trusting compute_features()'s
    # neutral 1.0/0.0 fallback for <20 bars — matches the old volume_stats()'s exact
    # lookback+1 threshold. Input is kl.amount (USDT), not kl.vol (contracts).
    feat_vals = compute_features(symbol, primary_tf, primary_kl, ts).get("values") or {}
    amt = primary_kl.amount or []
    vol_bars = len(amt)
    last_amt = amt[-1] if vol_bars else None
    if vol_bars >= 21 and last_amt is not None and float(last_amt) > 0:
        cur_vol = float(last_amt)
        avg_vol = feat_vals.get("volume_sma")
        volume_ratio_val = feat_vals.get("relative_volume")
        volume_z_val = feat_vals.get("volume_zscore")
    else:
        cur_vol = avg_vol = volume_ratio_val = volume_z_val = None
    mtf = M.mtf_direction_agreement(signed_votes)

    oi = intel.get("openInterest")
    if oi is None:
        oi = ticker.get("holdVol")
    oi_prev = getattr(store, "vol_exp_oi_prev", {}).get(symbol)
    oi_chg = None
    if oi is not None and oi_prev is not None and float(oi_prev) > 0:
        oi_chg = (float(oi) - float(oi_prev)) / float(oi_prev)

    # Multi-horizon OI only if we stored history
    oi_hist = (getattr(store, "vol_exp_oi_hist", {}).get(symbol) or [])
    oi_changes = _oi_changes_from_hist(oi_hist, float(oi) if oi is not None else None, ts)

    price_1h = packs.get("1h", {}).get("signedChange")
    oi_reg = M.oi_regime(price_1h, oi_chg)

    liq_ok = ((intel.get("flags") or {}).get("liquidityOk"))
    spread = intel.get("spreadBps")

    br = score_breakdown(
        vol_ratio=vol_ratio,
        accelerating=bool(ladder.get("accelerating")),
        accel_value=ladder.get("acceleration"),
        mtf_agreement=mtf.get("agreement"),
        mtf_bias=mtf.get("bias"),
        efficiency=eff.get("efficiency"),
        volume_ratio=volume_ratio_val,
        oi_change=oi_chg,
        liquidity_ok=bool(liq_ok) if liq_ok is not None else None,
        spread_bps=float(spread) if spread is not None else None,
        acceleration_composite=ladder.get("composite"),
        leverage_tier=lev.get("leverageTier"),
        min_relevant_range_pct=lev.get("minRelevantRangePct"),
        current_range_pct=current_range_pct,
        symbol=symbol,
        suppress_warn_points=float(settings.vol_expansion_leverage_suppress_warn_points),
    )

    prev_row = ((store.vol_expansion.get(symbol) or {}).get(primary_tf) or {})
    prev_state = prev_row.get("signalState")
    direction = classify_direction(
        mtf_bias=mtf.get("bias"),
        efficiency=eff.get("efficiency"),
        signed_primary=packs.get(primary_tf, {}).get("signedChange"),
    )
    state = classify_state(
        prev=prev_state,
        vol_ratio=vol_ratio,
        accelerating=bool(ladder.get("accelerating")),
        efficiency=eff.get("efficiency"),
        score=float(br["score"]),
        volume_ratio=volume_ratio_val,
    )

    last = float(ticker.get("lastPrice") or ticker.get("fairPrice") or primary_kl.close[-1] or 0)
    ch24 = None
    if ticker.get("riseFallRate") is not None:
        try:
            ch24 = float(ticker["riseFallRate"])
        except (TypeError, ValueError):
            ch24 = packs.get("24h", {}).get("signedChange")
    else:
        ch24 = packs.get("24h", {}).get("signedChange")

    key_ma_test = feat_vals.get("key_ma_test")

    # Pre-breakout compression warning — always on 1h bars (kl60, the worker's already-cached
    # local kline window — no live Ourbit call in this per-tick path), independent of
    # primary_tf. Separate call path from classify_state()/score_breakdown(): does not read or
    # write `state`/`score`, purely additive. Graceful None/"unknown" (not a guessed False) when
    # kl60 is absent or too short — see metrics.compression_signal for the definition.
    compression = (
        M.compression_signal(
            kl60,
            lookback_bars=settings.compression_lookback_bars,
            below_avg_factor=settings.compression_below_avg_factor,
            trend_down_factor=settings.compression_trend_down_factor,
        )
        if kl60
        else {"active": None, "ratio": None}
    )

    coverage = "FULL"
    if bootstrap:
        coverage = "BOOTSTRAP"
    elif packs["12h"]["status"] != "AVAILABLE" or baseline_7d is None:
        coverage = "PARTIAL"
    if current_vol is None or vol_ratio is None:
        coverage = "SPARSE" if coverage != "BOOTSTRAP" else "BOOTSTRAP"

    row = {
        "symbol": symbol,
        "exchange": EXCHANGE,
        "timeframe": primary_tf,
        "timestamp": ts,
        "price": last,
        "change24h": ch24,
        "mtfChanges": packs,
        "avgAbsoluteChange": current_vol,
        "historicalBaseline7d": baseline_7d,
        "historicalBaseline30d": baseline_30d,
        "volatilityRatio": vol_ratio,
        "volatilityBand": band_of(vol_ratio),
        "volatilityZscore": _z_vs_baseline(current_vol, baseline_7d, horizons),
        "volatilityAcceleration": ladder.get("acceleration"),
        "volatilityAccelerating": ladder.get("accelerating"),
        "accelerationComposite": ladder.get("composite"),
        "momentumFlowPct": M.momentum_flow_pct(ladder.get("composite")),
        "maxLeverage": lev.get("maxLeverage"),
        "minLeverage": lev.get("minLeverage"),
        "leverageTier": lev.get("leverageTier"),
        "minRelevantRangePct": lev.get("minRelevantRangePct"),
        "horizonVolatility": horizons,
        "accelerationLadder": ladder,
        "directionalEfficiency": eff.get("efficiency"),
        "directionalNet": eff.get("net"),
        "directionalTotal": eff.get("total"),
        "mtfDirection": mtf,
        "volume": cur_vol,
        "avgVolume": avg_vol,
        "volumeRatio": volume_ratio_val,
        "volumeZscore": volume_z_val,
        "atrPercentage": feat_vals.get("ATR_percentage"),
        "openInterest": float(oi) if oi is not None else None,
        "oiChange": oi_chg,
        "oiChanges": oi_changes,
        "oiRegime": oi_reg,
        # key_ma_test: filterable/sortable dimension only (see app/trading/features.py) —
        # deliberately not read by scoring/gates. keyMaTestAtr is the flattened |distance_atr|
        # sort key (SORT_KEYS in rank.py); null when nothing is currently being tested.
        "keyMaTest": key_ma_test,
        "keyMaTestAtr": abs(key_ma_test["distance_atr"]) if key_ma_test else None,
        "keyMaTestRole": key_ma_test["role"] if key_ma_test else None,
        # compressionWarning: direction-agnostic pre-breakout annotation — ATR% narrowing over
        # the last `compression_lookback_bars` 1h bars. NOT read by classify_state()/score_
        # breakdown() and not a strategy gate — filterable/sortable dimension only, same
        # treatment as keyMaTest above. null (not False) when there's too little local kline
        # history to evaluate (e.g. a recently-listed contract) — graceful unknown, not a guess.
        "compressionWarning": compression["active"],
        "compressionRatio": compression["ratio"],
        "signalScore": br["score"],
        "scoreBreakdown": br["breakdown"],
        "signalState": state,
        "direction": direction,
        "coverage": coverage,
        "dataFreshness": _freshness(store, ts),
        "lastUpdate": ts,
    }
    return row


def _z_vs_baseline(cur: float | None, base: float | None, horizons: dict[str, float | None]) -> float | None:
    if cur is None:
        return None
    xs = [v for v in horizons.values() if v is not None]
    if len(xs) < 3:
        if base and base > 0 and cur is not None:
            return (cur - base) / base
        return None
    from app.analytics.engine import mean, stdev

    m, s = mean(xs), stdev(xs)
    if s <= 0:
        return None
    return (cur - m) / s


def _oi_changes_from_hist(hist: list[dict[str, Any]], oi_now: float | None, ts: int) -> dict[str, float | None]:
    """Approximate OI change over horizons from sparse samples (same-process snapshots)."""
    out = {"15m": None, "1h": None, "4h": None, "24h": None}
    if oi_now is None or not hist:
        return out
    targets = {"15m": 15 * 60_000, "1h": 60 * 60_000, "4h": 4 * 3600_000, "24h": 24 * 3600_000}
    for name, delta in targets.items():
        want = ts - delta
        best = None
        best_d = 10**18
        for h in hist:
            d = abs(int(h.get("ts") or 0) - want)
            if d < best_d and h.get("oi") is not None:
                best_d = d
                best = float(h["oi"])
        if best and best > 0 and best_d < delta * 0.75:
            out[name] = (oi_now - best) / best
    return out


def _freshness(store: Any, ts: int) -> str:
    age = time.time() - float(getattr(store, "updated_at", 0) or 0)
    if age < 15:
        return "LIVE"
    if age < 90:
        return "DELAYED"
    if age < 600:
        return "STALE"
    return "NO_DATA" if not store.tickers else "STALE"


def refresh_vol_expansion(
    store: Any,
    *,
    symbols: list[str] | None = None,
    timeframes: tuple[str, ...] | None = None,
    now_ms: int | None = None,
) -> list[dict[str, Any]]:
    ts = now_ms if now_ms is not None else int(time.time() * 1000)
    tfs = timeframes or ("15m", "5m", "1h", "4h", "24h")
    wanted = symbols or list(store.klines.keys())
    updated: list[dict[str, Any]] = []
    if not hasattr(store, "vol_expansion"):
        store.vol_expansion = {}
    if not hasattr(store, "vol_exp_oi_prev"):
        store.vol_exp_oi_prev = {}
    if not hasattr(store, "vol_exp_oi_hist"):
        store.vol_exp_oi_hist = {}
    if not hasattr(store, "vol_exp_timeline"):
        store.vol_exp_timeline = {}
    if not hasattr(store, "vol_exp_events"):
        store.vol_exp_events = []

    for sym in wanted:
        for tf in tfs:
            if tf == "12h":
                continue  # 12h only as derived MTF pack inside rows
            row = score_symbol(store, sym, timeframe=tf, ts_ms=ts)
            if not row:
                continue
            store_tf = row["timeframe"]
            prev = ((store.vol_expansion.get(sym) or {}).get(store_tf) or {})
            prev_state = prev.get("signalState")
            store.vol_expansion.setdefault(sym, {})[store_tf] = row
            if prev_state and prev_state != row["signalState"]:
                ev = {
                    "kind": "VOL_EXPANSION_STATE",
                    "symbol": sym,
                    "timeframe": store_tf,
                    "from": prev_state,
                    "to": row["signalState"],
                    "ts": ts,
                    "score": row["signalScore"],
                    "direction": row["direction"],
                    "volatilityRatio": row["volatilityRatio"],
                    "volumeRatio": row["volumeRatio"],
                    "oiChange": row["oiChange"],
                }
                store.vol_exp_events.insert(0, ev)
                del store.vol_exp_events[500:]
            tl = store.vol_exp_timeline.setdefault(sym, {}).setdefault(store_tf, [])
            sample = {
                "ts": ts,
                "state": row["signalState"],
                "score": row["signalScore"],
                "momentumFlowPct": row.get("momentumFlowPct"),
                "accelerationComposite": row.get("accelerationComposite"),
            }
            last = tl[-1] if tl else None
            same_tick = last and last.get("ts") == ts and last.get("state") == sample["state"]
            if not same_tick:
                tl.append(sample)
                del tl[:-80]
            updated.append(row)

        ticker = store.tickers.get(sym) or {}
        oi = ticker.get("holdVol")
        intel = next((r for r in (store.intel or []) if r.get("symbol") == sym), None) or {}
        if oi is None:
            oi = intel.get("openInterest")
        if oi is not None:
            store.vol_exp_oi_prev[sym] = float(oi)
            hist = store.vol_exp_oi_hist.setdefault(sym, [])
            hist.append({"ts": ts, "oi": float(oi)})
            del hist[:-200]
    return updated


def board_symbols(store: Any) -> list[str]:
    """Symbols to score: klines first, else intel universe."""
    syms = list(getattr(store, "klines", None) or {})
    if syms:
        return syms
    return [str(r.get("symbol")) for r in (getattr(store, "intel", None) or []) if r.get("symbol")]


def ensure_vol_expansion(
    store: Any,
    *,
    timeframe: str = "15m",
    limit: int = 80,
    min_board: int = 3,
    symbols: list[str] | None = None,
) -> int:
    """Fill STORE.vol_expansion from cached klines when board is empty or thin."""
    board = getattr(store, "vol_expansion", None) or {}
    if symbols:
        refresh_vol_expansion(store, symbols=[s.upper() for s in symbols], timeframes=(timeframe, "15m"))
        return len(getattr(store, "vol_expansion", None) or {})
    if len(board) >= min_board:
        return len(board)
    wanted = board_symbols(store)[:limit]
    if not wanted:
        return len(board)
    tfs = tuple(dict.fromkeys(x for x in (timeframe, "15m", "5m", "1h") if x in {"5m", "15m", "1h", "4h", "24h"}))
    refresh_vol_expansion(store, symbols=wanted, timeframes=tfs or ("15m",))
    return len(getattr(store, "vol_expansion", None) or {})


def ingest_meta(store: Any) -> dict[str, Any]:
    board = getattr(store, "vol_expansion", None) or {}
    scan = getattr(store, "vol_expansion_scan", None) or {}
    klines = getattr(store, "klines", None) or {}
    rows = 0
    for per in board.values():
        rows += len(per or {})
    return {
        "klineSymbols": len(klines),
        "boardSymbols": len(board),
        "boardRows": rows,
        # Full sortable/scannable universe: detailed board ∪ lightweight scan tier. boardSymbols
        # stays as-is (bootstrap-progress meaning the frontend already relies on) — this is the
        # separate "how much of the market can rank_board() actually see" figure.
        "universeSize": len(set(board) | set(scan)),
        "updatedAt": getattr(store, "updated_at", None),
    }


def get_row(store: Any, symbol: str, timeframe: str = "15m") -> dict[str, Any] | None:
    return (store.vol_expansion.get(symbol) or {}).get(timeframe)


def matrix_for(store: Any, symbols: list[str] | None = None, limit: int = 40) -> list[dict[str, Any]]:
    """Heatmap rows: symbol → volatilityRatio per TF."""
    out: list[dict[str, Any]] = []
    syms = symbols or list(store.vol_expansion.keys())
    for sym in syms[:limit]:
        per = store.vol_expansion.get(sym) or {}
        cell: dict[str, Any] = {"symbol": sym}
        for tf in PRIMARY_TFS:
            # 12h/24h may only exist inside mtfChanges of 15m row
            row = per.get(tf) or per.get("15m")
            if row and tf in (row.get("mtfChanges") or {}):
                # Prefer dedicated row vol ratio; else use abs change as weak proxy? No — use horizon or skip
                if per.get(tf):
                    cell[tf] = per[tf].get("volatilityRatio")
                else:
                    # Recompute display from mtf avg abs / 7d baseline on 15m row
                    base = (per.get("15m") or {}).get("historicalBaseline7d")
                    avg = ((per.get("15m") or {}).get("mtfChanges") or {}).get(tf, {}).get("avgAbsoluteChange")
                    cell[tf] = M.volatility_ratio(avg, base) if avg and base else None
            elif per.get(tf):
                cell[tf] = per[tf].get("volatilityRatio")
            else:
                cell[tf] = None
        # Prefer 15m score for ranking heatmaps
        cell["signalScore"] = (per.get("15m") or per.get("1h") or {}).get("signalScore")
        out.append(cell)
    out.sort(key=lambda r: float(r.get("signalScore") or 0), reverse=True)
    return out


def timeline_for(store: Any, symbol: str, timeframe: str = "15m") -> list[dict[str, Any]]:
    return list((store.vol_exp_timeline.get(symbol) or {}).get(timeframe) or [])


def momentum_flow_series(store: Any, symbol: str, timeframe: str = "15m") -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for sample in timeline_for(store, symbol, timeframe):
        out.append(
            {
                "timestamp": sample.get("ts"),
                "momentumFlowPct": sample.get("momentumFlowPct"),
                "state": sample.get("state"),
            }
        )
    return out


ATR_DISPLAY_TFS = ("5m", "15m", "1h", "4h", "24h")
_ATR_TF_TO_OURBIT = {
    "5m": "Min5",
    "15m": "Min15",
    "1h": "Min60",
    "4h": "Hour4",
    "24h": "Day1",
}


def atr_by_timeframe(store: Any, symbol: str, ts_ms: int | None = None) -> dict[str, dict[str, Any]]:
    """ATR / ATR% per display timeframe from the same compute_features() the rest of the stack uses.

    Klines come from STORE (already cached). No extra exchange fetch. Missing series → UNAVAILABLE.
    """
    ts = ts_ms if ts_ms is not None else int(time.time() * 1000)
    out: dict[str, dict[str, Any]] = {}
    for tf in ATR_DISPLAY_TFS:
        ourbit = _ATR_TF_TO_OURBIT[tf]
        kl = _kl(store, symbol, ourbit, ts)
        if not kl or len(kl.close) < 15:
            out[tf] = {"atr": None, "atrPercentage": None, "status": "UNAVAILABLE"}
            continue
        feat_tf = tf if tf != "24h" else "1d"
        vals = compute_features(symbol, feat_tf, kl, ts).get("values") or {}
        out[tf] = {
            "atr": vals.get("ATR"),
            "atrPercentage": vals.get("ATR_percentage"),
            "status": "AVAILABLE",
        }
    return out


def analysis_payload(store: Any, symbol: str, timeframe: str = "15m") -> dict[str, Any] | None:
    row = get_row(store, symbol, timeframe) or get_row(store, symbol, "15m")
    if not row:
        # try compute once
        row = score_symbol(store, symbol, timeframe=timeframe)
        if row:
            store.vol_expansion.setdefault(symbol, {})[row["timeframe"]] = row
    if not row:
        return None
    # Entry overlay from live signals if any
    entries = []
    for s in store.signals or []:
        if str(s.get("symbol") or "").upper() != symbol.upper():
            continue
        entries.append(
            {
                "id": s.get("id"),
                "status": s.get("status"),
                "direction": s.get("direction"),
                "entry": s.get("entry"),
                "stopLoss": s.get("stopLoss"),
                "takeProfit": s.get("takeProfit") or s.get("takeProfitFinal"),
                "createdAt": s.get("createdAt") or s.get("generatedAt"),
                "setup": s.get("setup") or s.get("strategy"),
            }
        )
    ts = int(row.get("timestamp") or row.get("lastUpdate") or time.time() * 1000)
    return {
        **row,
        "timeline": timeline_for(store, symbol, row["timeframe"]),
        "entryOverlay": entries[:10],
        "performance": performance_stub(store, symbol),
        "alertQuality": alert_quality_stub(store, symbol, row["timeframe"]),
        "atrByTimeframe": atr_by_timeframe(store, symbol, ts),
    }


def performance_stub(store: Any, symbol: str | None = None) -> dict[str, Any]:
    """No dedicated vol-expansion backtest store yet — honest empty metrics."""
    return {
        "status": "UNAVAILABLE",
        "note": "No vol-expansion strategy outcomes persisted yet. Use research/backtests when a strategy is wired.",
        "totalSignals": 0,
        "winRate": None,
        "byScoreBucket": [],
    }


def alert_quality_stub(store: Any, symbol: str, timeframe: str) -> dict[str, Any]:
    tl = timeline_for(store, symbol, timeframe)
    early = next((x for x in tl if x.get("state") == "EARLY_EXPANSION"), None)
    extreme = next((x for x in reversed(tl) if x.get("state") == "EXTREME"), None)
    confirmed = next((x for x in tl if x.get("state") == "CONFIRMED_EXPANSION"), None)
    early_to_peak_ms = None
    if early and extreme and early.get("ts") and extreme.get("ts"):
        early_to_peak_ms = int(extreme["ts"]) - int(early["ts"])
    return {
        "status": "PARTIAL" if early else "UNAVAILABLE",
        "earlyToPeakMs": early_to_peak_ms,
        "earlyTs": early.get("ts") if early else None,
        "confirmedTs": confirmed.get("ts") if confirmed else None,
        "extremeTs": extreme.get("ts") if extreme else None,
        "note": "MFE/MAE and false/late rates require outcome linkage; timeline transitions only.",
    }
