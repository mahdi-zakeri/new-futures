"""Symbol drill-down funnel: on-demand, read-only orchestration over already-existing modules.

Eligibility (Admission scope) -> Activity screening -> cross-TF coherence -> strategy routing
-> live gate evaluation. Every stage composes an existing, already-tested function; no gate
threshold, activity score, or ranking formula is reimplemented here. Never called from the
ingest cycle — always request-triggered.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from app.trading.activity.schema import ACTIVITY_TFS
from app.trading.features import TF_MAP
from app.trading.funnel.schema import (
    DEFAULT_COHERENT_PATTERNS,
    GATE_DESCRIPTORS,
    RSI_BAND_CONFIG_KEYS,
    get_path,
)
from app.trading.mtf import slice_completed
from app.trading.pipeline import build_snapshot, klines_map
from app.trading.replay import required_intervals
from app.trading.strategies import STRATEGIES, evaluate_all

log = logging.getLogger("ourbit.funnel")

DEFAULT_TOP_K = 50
DEFAULT_MAX_STAGE5_PAIRS = 60
DEFAULT_ELIMINATED_SAMPLE = 15


def _timed(name: str, timings: dict[str, float]):
    class _T:
        def __enter__(self):
            self._t0 = time.perf_counter()
            return self

        def __exit__(self, *exc):
            timings[name] = round((time.perf_counter() - self._t0) * 1000.0, 2)

    return _T()


# ---- Stage 1 ---------------------------------------------------------------


def stage1_eligibility(store: Any) -> list[str]:
    """The admitted/Tier-1 scope Activity/vol_expansion already operate on, read from
    STORE.activity rather than STORE.klines: the API process never receives the worker's raw
    kline dict (only summary/derived fields cross the Persistence cache — confirmed live,
    STORE.klines is empty in the API process outside of this funnel's own on-demand Stage 5
    fetches), while STORE.activity IS synced via the existing hydrate_store()/intel:trading
    cache path and reflects exactly which symbols the worker found eligible-and-scored. Note:
    that cache trims to `redis_cache_max_activity_symbols` (default 80) in insertion order —
    an existing, pre-this-task limit on how much of the true admitted set the API process can
    see at once, not something this funnel changes."""
    return sorted(store.activity.keys())


# ---- Stage 2 ----------------------------------------------------------------


async def _weight_ranking(store: Any, redis: Any, timeframe: str) -> list[tuple[str, float]]:
    """Same ZSET-then-memory-fallback pattern as GET /activity/weight-ranking. Returns
    (symbol, weight) pairs sorted descending. Reads only; never mutates activity state."""
    if redis is not None:
        try:
            raw = await redis.zrevrange(f"activity:weight:{timeframe}", 0, -1, withscores=True)
            if raw:
                return [(sym, float(score)) for sym, score in raw]
        except Exception:
            log.debug("funnel: zset read failed, falling back to memory", exc_info=True)
    rows: list[tuple[str, float]] = []
    for sym, per in (store.activity or {}).items():
        cell = per.get(timeframe) or {}
        w = cell.get("weight")
        if w is not None:
            rows.append((sym, float(w)))
    rows.sort(key=lambda kv: kv[1], reverse=True)
    return rows


async def stage2_activity(
    store: Any,
    redis: Any,
    eligible: list[str],
    *,
    timeframe: str,
    top_k: int,
    min_activity_score: float | None,
    min_weight: float | None,
    eliminated_sample: int,
) -> dict[str, Any]:
    eligible_set = set(eligible)
    ranked = [(sym, w) for sym, w in await _weight_ranking(store, redis, timeframe) if sym in eligible_set]

    def activity_score(sym: str) -> float | None:
        cell = (store.activity.get(sym) or {}).get(timeframe) or {}
        return cell.get("activityScore")

    kept: list[dict[str, Any]] = []
    eliminated: list[dict[str, Any]] = []
    for sym, weight in ranked:
        score = activity_score(sym)
        if min_weight is not None and weight < min_weight:
            eliminated.append({"symbol": sym, "weight": weight, "activityScore": score, "reason": f"weight {weight:.3f} below min_weight {min_weight:.3f}"})
            continue
        if min_activity_score is not None and (score or 0) < min_activity_score:
            eliminated.append({"symbol": sym, "weight": weight, "activityScore": score, "reason": f"activityScore {score} below min_activity_score {min_activity_score}"})
            continue
        kept.append({"symbol": sym, "weight": weight, "activityScore": score})

    overflow = kept[top_k:]
    kept = kept[:top_k]
    for row in overflow:
        eliminated.append({**row, "reason": f"ranked below top_k={top_k}"})

    # Symbols with no weight at all (e.g. this timeframe not tracked by vol_expansion yet).
    ranked_syms = {sym for sym, _ in ranked}
    for sym in eligible:
        if sym not in ranked_syms:
            eliminated.append({"symbol": sym, "weight": None, "activityScore": activity_score(sym), "reason": "no weight computed for this timeframe yet"})

    return {
        "survivors": kept,
        "eliminatedSample": eliminated[:eliminated_sample],
        "eliminatedTotal": len(eliminated),
    }


# ---- Stage 3 ----------------------------------------------------------------


def stage3_coherence(
    store: Any,
    survivors: list[dict[str, Any]],
    *,
    patterns: tuple[str, ...],
    eliminated_sample: int,
) -> dict[str, Any]:
    kept: list[dict[str, Any]] = []
    eliminated: list[dict[str, Any]] = []
    for row in survivors:
        sym = row["symbol"]
        per = store.activity.get(sym) or {}
        pattern = next((cell.get("pattern") for cell in per.values() if cell and cell.get("pattern")), None)
        if pattern in patterns:
            kept.append({**row, "pattern": pattern})
        else:
            eliminated.append({**row, "pattern": pattern, "reason": f"pattern {pattern!r} not in coherent set {patterns}"})
    return {"survivors": kept, "eliminatedSample": eliminated[:eliminated_sample], "eliminatedTotal": len(eliminated)}


# ---- Stage 4 ----------------------------------------------------------------


def _candidate_strategies(regime_type: str | None) -> list[str]:
    """Routing derived from each strategy's own existing `direction`/`kind` catalog fields —
    no new per-symbol or per-strategy threshold table."""
    out: list[str] = []
    for sid, spec in STRATEGIES.items():
        direction, kind = spec.get("direction"), spec.get("kind")
        if regime_type == "TREND_UP" and direction in ("LONG", "BOTH") and kind != "mean_reversion":
            out.append(sid)
        elif regime_type == "TREND_DOWN" and direction in ("SHORT", "BOTH") and kind != "mean_reversion":
            out.append(sid)
        elif regime_type == "RANGE" and kind == "mean_reversion":
            out.append(sid)
    return out


def stage4_routing(
    store: Any,
    survivors: list[dict[str, Any]],
    *,
    entry_timeframe: str,
    eliminated_sample: int,
) -> dict[str, Any]:
    kept: list[dict[str, Any]] = []
    eliminated: list[dict[str, Any]] = []
    for row in survivors:
        sym = row["symbol"]
        cell = (store.activity.get(sym) or {}).get(entry_timeframe) or {}
        regime_type = cell.get("regimeType")
        candidates = _candidate_strategies(regime_type)
        if candidates:
            kept.append({**row, "regimeType": regime_type, "candidateStrategies": candidates})
        else:
            eliminated.append({**row, "regimeType": regime_type, "reason": f"no strategy declares direction/kind compatible with regime {regime_type!r}"})
    return {"survivors": kept, "eliminatedSample": eliminated[:eliminated_sample], "eliminatedTotal": len(eliminated)}


# ---- Stage 5 ----------------------------------------------------------------


def _near_miss(snap: dict[str, Any], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Independently re-derive actual-vs-threshold for a documented, bounded set of
    single-number gates, reading the threshold live from `cfg` every time — never a second
    hardcoded copy. Presentation/diagnostic only; `row["pass"]` from evaluate_all() remains the
    sole authority on pass/fail."""
    out: list[dict[str, Any]] = []
    for desc in GATE_DESCRIPTORS:
        threshold = None
        for k in desc["config_keys"]:
            if k in cfg and cfg[k] is not None:
                threshold = cfg[k]
                break
        if threshold is None:
            continue
        actual = get_path(snap, desc["snap_path"])
        if actual is None:
            continue
        try:
            actual_f, threshold_f = float(actual), float(threshold)
        except (TypeError, ValueError):
            continue
        ok = actual_f >= threshold_f if desc["comparator"] == ">=" else actual_f <= threshold_f
        missed_by = (threshold_f - actual_f) if desc["comparator"] == ">=" else (actual_f - threshold_f)
        out.append(
            {
                "gate": desc["gate"],
                "actual": round(actual_f, 6),
                "threshold": round(threshold_f, 6),
                "comparator": desc["comparator"],
                "pass": ok,
                "missedBy": round(missed_by, 6) if not ok else 0.0,
            }
        )
    rsi = get_path(snap, ("values", "RSI"))
    if rsi is not None:
        for lo_key, hi_key in RSI_BAND_CONFIG_KEYS:
            if lo_key in cfg and hi_key in cfg and cfg[lo_key] is not None and cfg[hi_key] is not None:
                lo, hi, rsi_f = float(cfg[lo_key]), float(cfg[hi_key]), float(rsi)
                if rsi_f < lo:
                    out.append({"gate": "rsi_band", "actual": rsi_f, "threshold": lo, "comparator": ">=", "pass": False, "missedBy": round(lo - rsi_f, 4)})
                elif rsi_f > hi:
                    out.append({"gate": "rsi_band", "actual": rsi_f, "threshold": hi, "comparator": "<=", "pass": False, "missedBy": round(rsi_f - hi, 4)})
                else:
                    out.append({"gate": "rsi_band", "actual": rsi_f, "threshold": [lo, hi], "comparator": "band", "pass": True, "missedBy": 0.0})
                break
    return out


async def _ensure_klines(store: Any, client: Any, symbol: str, intervals: list[str]) -> None:
    """Fetch whichever native intervals are missing — same on-demand pattern already used by
    GET /activity/{symbol}/rolling and GET /markets/{symbol}/candles. Degrades gracefully."""
    from app.online.exceptions import OnlineDeniedError
    from app.online.scope import online_scope
    from app.ourbit.rest import OurbitHttpError
    from app.storage.memory import STORE as _STORE  # noqa: N811  (local alias, same singleton)

    have = _STORE.klines.get(symbol) or {}
    for interval in intervals:
        if interval in have and have[interval]:
            continue
        try:
            with online_scope("api_candles", data_type="candles", symbol=symbol, timeframe=interval, refresh="on_demand"):
                data = await client.kline(symbol, interval)
        except (OnlineDeniedError, OurbitHttpError):
            continue
        if isinstance(data, dict) and data:
            _STORE.put_kline(symbol, interval, data)


async def stage5_gates(
    store: Any,
    client: Any,
    pairs: list[tuple[str, str]],
    *,
    now_ms: int,
    eliminated_sample: int,
) -> dict[str, Any]:
    kept: list[dict[str, Any]] = []
    eliminated: list[dict[str, Any]] = []
    for symbol, strategy_id in pairs:
        spec = STRATEGIES.get(strategy_id)
        if not spec:
            eliminated.append({"symbol": symbol, "strategyId": strategy_id, "reason": "unknown strategy id"})
            continue
        cfg = spec.get("config") or {}
        entry_tf = cfg.get("timeframe", "15m")
        intervals = required_intervals(strategy_id, entry_tf)
        if client is not None:
            await _ensure_klines(store, client, symbol, intervals)
        raw = store.klines.get(symbol) or {}
        if not raw:
            eliminated.append({"symbol": symbol, "strategyId": strategy_id, "reason": "insufficient data: no candles available"})
            continue
        # No-look-ahead: drop any bar not yet closed at now_ms, on every timeframe, before this
        # symbol's data reaches feature computation — the same guard replay.py's ReplaySession
        # applies via slice_completed(); build_snapshot() itself does not do this for a caller.
        klines = slice_completed(klines_map(raw), now_ms)
        intel = next((r for r in (store.intel or []) if r.get("symbol") == symbol), None)
        depth = (store.depths or {}).get(symbol)
        snap = build_snapshot(symbol, klines, intel, depth, now_ms, entry_tf=entry_tf)
        if not snap:
            eliminated.append({"symbol": symbol, "strategyId": strategy_id, "reason": "insufficient data: not enough closed bars for features"})
            continue
        rows = evaluate_all(snap, only_ids=[strategy_id])
        row = rows[0] if rows else None
        if not row:
            eliminated.append({"symbol": symbol, "strategyId": strategy_id, "reason": "strategy evaluation produced no row"})
            continue
        near_miss = _near_miss(snap, cfg)
        item = {
            "symbol": symbol,
            "strategyId": strategy_id,
            "strategyVersion": spec.get("version"),
            "pass": bool(row.get("pass")),
            "direction": row.get("direction"),
            "ruleScore": row.get("ruleScore"),
            "confidence": row.get("confidence"),
            "groupScores": row.get("groupScores"),
            "conditions": row.get("conditions"),
            "reasons": row.get("reasons"),
            "nearMiss": [nm for nm in near_miss if not nm["pass"]],
        }
        if item["pass"]:
            kept.append(item)
        else:
            eliminated.append(item)
    return {"survivors": kept, "eliminatedSample": eliminated[:eliminated_sample], "eliminatedTotal": len(eliminated)}


# ---- Orchestration -----------------------------------------------------------


async def run_funnel(
    store: Any,
    client: Any,
    redis: Any = None,
    *,
    timeframe: str = "15m",
    top_k: int = DEFAULT_TOP_K,
    min_activity_score: float | None = None,
    min_weight: float | None = None,
    patterns: tuple[str, ...] = DEFAULT_COHERENT_PATTERNS,
    max_stage5_pairs: int = DEFAULT_MAX_STAGE5_PAIRS,
    eliminated_sample: int = DEFAULT_ELIMINATED_SAMPLE,
) -> dict[str, Any]:
    if timeframe not in ACTIVITY_TFS:
        timeframe = "15m"
    timings: dict[str, float] = {}
    now_ms = int(time.time() * 1000)

    with _timed("stage1", timings):
        eligible = stage1_eligibility(store)

    with _timed("stage2", timings):
        s2 = await stage2_activity(
            store, redis, eligible, timeframe=timeframe, top_k=top_k, min_activity_score=min_activity_score, min_weight=min_weight, eliminated_sample=eliminated_sample
        )

    with _timed("stage3", timings):
        s3 = stage3_coherence(store, s2["survivors"], patterns=patterns, eliminated_sample=eliminated_sample)

    with _timed("stage4", timings):
        s4 = stage4_routing(store, s3["survivors"], entry_timeframe=timeframe, eliminated_sample=eliminated_sample)

    pairs: list[tuple[str, str]] = []
    for row in s4["survivors"]:
        for sid in row["candidateStrategies"]:
            pairs.append((row["symbol"], sid))
    truncated_pairs = pairs[:max_stage5_pairs]

    with _timed("stage5", timings):
        s5 = await stage5_gates(store, client, truncated_pairs, now_ms=now_ms, eliminated_sample=eliminated_sample)

    timings["total"] = round(sum(timings.values()), 2)
    log.info(
        "funnel stage1=%d stage2=%d stage3=%d stage4_pairs=%d stage5_pass=%d timings_ms=%s",
        len(eligible),
        len(s2["survivors"]),
        len(s3["survivors"]),
        len(pairs),
        len(s5["survivors"]),
        timings,
    )

    stages = [
        {"stage": 1, "name": "Eligibility", "inputCount": len(store.activity), "outputCount": len(eligible), "survivors": eligible, "eliminatedSample": [], "eliminatedTotal": 0},
        {"stage": 2, "name": "Activity screening", "inputCount": len(eligible), "outputCount": len(s2["survivors"]), **s2},
        {"stage": 3, "name": "Cross-timeframe coherence", "inputCount": len(s2["survivors"]), "outputCount": len(s3["survivors"]), **s3},
        {"stage": 4, "name": "Strategy routing", "inputCount": len(s3["survivors"]), "outputCount": len(s4["survivors"]), **s4},
        {
            "stage": 5,
            "name": "Live gate evaluation",
            "inputCount": len(pairs),
            "outputCount": len(s5["survivors"]),
            **s5,
            "truncatedPairs": max(0, len(pairs) - len(truncated_pairs)),
        },
    ]
    return {
        "generatedAt": now_ms,
        "config": {
            "timeframe": timeframe,
            "topK": top_k,
            "minActivityScore": min_activity_score,
            "minWeight": min_weight,
            "patterns": list(patterns),
            "maxStage5Pairs": max_stage5_pairs,
            "eliminatedSample": eliminated_sample,
        },
        "stages": stages,
        "timingsMs": timings,
    }
