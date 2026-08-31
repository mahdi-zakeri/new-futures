"""Refresh STORE.activity from closed klines. Incremental per symbol×TF, not N×M on every tick."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

from app.analytics.engine import Klines
from app.config import get_settings
from app.trading.activity.schema import ACTIVITY_TFS, normalize_weights
from app.trading.activity.score import detect_pattern, score_timeframe
from app.trading.features import TF_MAP
from app.trading.mtf import slice_completed
from app.trading.sessions import active_sessions

log = logging.getLogger("ourbit.activity")

ZSET_TTL_SECONDS = 600

# Activity's daily TF key ("1d") differs from vol_expansion's ("24h") for the same Day1 interval
# — only label mismatch between the two packages, not a data gap.
_VOL_EXPANSION_TF_LABEL = {"1d": "24h"}


def refresh_activity(
    store: Any,
    *,
    symbols: list[str] | None = None,
    timeframes: tuple[str, ...] | None = None,
    now_ms: int | None = None,
) -> list[dict[str, Any]]:
    settings = get_settings()
    tfs = timeframes or ACTIVITY_TFS
    ts = now_ms if now_ms is not None else int(time.time() * 1000)
    weights = normalize_weights(store.activity_weights or None)
    wanted = symbols or list(store.klines.keys())
    updated: list[dict[str, Any]] = []
    for sym in wanted:
        raw_map = store.klines.get(sym) or {}
        intel = next((r for r in store.intel if r.get("symbol") == sym), None) or {}
        depth = store.depths.get(sym)
        deals = store.deals.get(sym)
        deal_n = len(deals) if deals else None
        ewma = store.activity_trade_ewma.get(sym)
        oi = intel.get("openInterest")
        if oi is None:
            t = store.tickers.get(sym) or {}
            oi = t.get("holdVol")
        oi_prev = store.activity_oi_prev.get(sym)
        spread = intel.get("spreadBps")
        notional = intel.get("amount24h") or intel.get("turnover24h")
        liq_ok = ((intel.get("flags") or {}).get("liquidityOk"))
        sessions = active_sessions(datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc))
        sess_key = sessions[0] if sessions else "OFF"
        sess_hist = (store.activity_session_rvol.get(sym) or {}).get(sess_key) or []
        sess_base = sum(sess_hist) / len(sess_hist) if len(sess_hist) >= 8 else None

        for tf in tfs:
            ourbit = TF_MAP.get(tf, tf)
            raw = raw_map.get(ourbit)
            if not raw:
                continue
            kl = raw if isinstance(raw, Klines) else Klines.from_api(ourbit, raw)
            closed = slice_completed({ourbit: kl}, ts).get(ourbit)
            if not closed or not closed.close:
                continue
            kl = closed
            prev = ((store.activity.get(sym) or {}).get(tf) or {})
            last_score = prev.get("activityScore")
            hist = list((store.activity_history.get(sym) or {}).get(tf) or [])
            row = score_timeframe(
                sym,
                tf,
                kl,
                ts,
                weights=weights,
                depth=depth,
                deal_count=deal_n,
                deal_ewma=ewma,
                oi=float(oi) if oi is not None else None,
                oi_prev=float(oi_prev) if oi_prev is not None else None,
                session_rvol_baseline=sess_base,
                last_score=float(last_score) if last_score is not None else None,
                history=hist,
                accel_delta=settings.activity_accel_delta,
                breakout_pct=settings.activity_breakout_percentile,
                min_weight_mass=settings.activity_min_weight_mass,
                spread_bps=float(spread) if spread is not None else None,
                notional_24h=float(notional) if notional is not None else None,
                min_24h_notional=settings.activity_min_24h_notional,
                max_spread_bps=settings.activity_max_spread_bps,
                liquidity_ok=bool(liq_ok) if liq_ok is not None else None,
            )
            if not row:
                continue
            ve_tf = _VOL_EXPANSION_TF_LABEL.get(tf, tf)
            ve_row = (store.vol_expansion.get(sym) or {}).get(ve_tf) or {}
            vr, volr = ve_row.get("volatilityRatio"), ve_row.get("volumeRatio")
            row["weight"] = min(vr, volr) if vr is not None and volr is not None else None
            store.activity.setdefault(sym, {})[tf] = row
            if row.get("activityScore") is not None:
                hist.append(float(row["activityScore"]))
                del hist[: -settings.activity_history_bars]
                store.activity_history.setdefault(sym, {})[tf] = hist
            if row.get("relativeVolume") is not None:
                bucket = store.activity_session_rvol.setdefault(sym, {}).setdefault(sess_key, [])
                bucket.append(float(row["relativeVolume"]))
                del bucket[:-40]
            updated.append(row)
        if deal_n:
            prev_e = store.activity_trade_ewma.get(sym)
            store.activity_trade_ewma[sym] = (0.7 * prev_e + 0.3 * deal_n) if prev_e else float(deal_n)
        if oi is not None:
            store.activity_oi_prev[sym] = float(oi)

    _stamp_patterns(store)
    return updated


def _stamp_patterns(store: Any) -> None:
    for sym, per in (store.activity or {}).items():
        matrix = {tf: row for tf, row in per.items()}
        pat = detect_pattern(matrix)
        for row in per.values():
            row["pattern"] = pat


def get_row(store: Any, symbol: str, timeframe: str) -> dict[str, Any] | None:
    return (store.activity.get(symbol) or {}).get(timeframe)


async def sync_weight_zsets(redis: Any, rows: list[dict[str, Any]]) -> None:
    """Push each scored (symbol, timeframe, weight) into a per-TF ZSET plus a cross-TF `best`
    ZSET, for O(log N) top-N ranking. No-op if redis is unavailable (mirrors Persistence's own
    fallback). Called once per refresh_activity() cycle, from the async caller in ingest.py —
    kept out of refresh_activity() itself since that stays a plain sync scoring function."""
    if redis is None or not rows:
        return
    by_tf: dict[str, dict[str, float]] = {}
    best: dict[str, float] = {}
    for row in rows:
        w = row.get("weight")
        if w is None:
            continue
        sym, tf = row.get("symbol"), row.get("timeframe")
        if not sym or not tf:
            continue
        by_tf.setdefault(tf, {})[sym] = float(w)
        best[sym] = max(best.get(sym, float("-inf")), float(w))
    try:
        for tf, mapping in by_tf.items():
            await _sync_one_zset(redis, f"activity:weight:{tf}", mapping)
        if best:
            await _sync_one_zset(redis, "activity:weight:best", best)
    except Exception:
        log.debug("activity zset sync skipped", exc_info=True)


async def _sync_one_zset(redis: Any, key: str, mapping: dict[str, float]) -> None:
    """Prune against Redis's actual current membership, not an in-process cache — a cache
    would start empty on every restart while the ZSET itself persists in Redis, letting
    pre-restart stale members linger forever (found live: a symbol dropped from STORE.activity
    hours ago was still ranking, because the fresh process had no memory of it existing)."""
    if mapping:
        await redis.zadd(key, mapping)
    current = set(await redis.zrange(key, 0, -1))
    stale = current - set(mapping)
    if stale:
        await redis.zrem(key, *stale)
    await redis.expire(key, ZSET_TTL_SECONDS)


def matrix_for(store: Any, symbols: list[str] | None = None) -> list[dict[str, Any]]:
    keys = symbols or list(store.activity.keys())
    out = []
    for sym in keys:
        per = store.activity.get(sym) or {}
        row: dict[str, Any] = {"symbol": sym, "pattern": None, "bestWeight": None}
        best_weight: float | None = None
        for tf in ACTIVITY_TFS:
            cell = per.get(tf)
            if not cell:
                row[tf] = None
                continue
            weight = cell.get("weight")
            if weight is not None:
                best_weight = weight if best_weight is None else max(best_weight, weight)
            row[tf] = {
                "activityScore": cell.get("activityScore"),
                "category": cell.get("category"),
                "state": cell.get("state"),
                "direction": cell.get("direction"),
                "activityAcceleration": cell.get("activityAcceleration"),
                "regimeType": cell.get("regimeType"),
                "weight": weight,
            }
        row["bestWeight"] = best_weight
        row["pattern"] = detect_pattern(row)
        out.append(row)
    return out
