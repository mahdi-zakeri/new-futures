"""Live session / overlap analytics from intel + signals + backtests. No ML."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from app.trading.lifecycle import LIVE_UI
from app.trading.sessions import (
    OVERLAP_PAIRS,
    SESSION_ORDER,
    SESSION_WINDOWS,
    cash_session_status,
    hour_timeline,
    overlap_status,
    session_state,
)


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _intel_stats(rows: list[dict[str, Any]]) -> dict[str, float]:
    n = len(rows)

    def score(key: str) -> float:
        return _mean([float((r.get("scores") or {}).get(key) or 0) for r in rows])

    return {
        "symbols": float(n),
        "avgVolatility": round(score("volatility"), 1),
        "avgVolume": round(score("volume") or score("volumeAnomaly"), 1),
        "avgMomentum": round(score("momentum"), 1),
        "avgTrend": round(score("trend"), 1),
        "avgLiquidity": round(score("liquidity"), 1),
        "breakouts": float(sum(1 for r in rows if "BREAKOUT" in (r.get("tags") or []))),
        "avgChange": round(_mean([float(r.get("change24h") or 0) for r in rows]) * 100, 3) if n else 0.0,
    }


def _signal_stats(rows: list[dict[str, Any]]) -> dict[str, float]:
    n = len(rows)
    active = [s for s in rows if s.get("status") in LIVE_UI and s.get("status") != "CANDIDATE"]
    conf = [float(s.get("confidenceScore") or 0) for s in rows]
    longs = sum(1 for s in rows if s.get("direction") == "LONG")
    return {
        "signals": float(n),
        "activeSignals": float(len(active)),
        "avgConfidence": round(_mean(conf), 1),
        "longPct": round(100.0 * longs / n, 1) if n else 0.0,
        "invalidated": float(sum(1 for s in rows if s.get("status") == "INVALIDATED")),
        "candidates": float(sum(1 for s in rows if s.get("status") == "CANDIDATE")),
    }


def _bucket_signals(signals: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in signals:
        tags = list(s.get("sessions") or [])
        if s.get("session") and s.get("session") not in tags:
            tags.append(s["session"])
        if not tags:
            buckets["UNKNOWN"].append(s)
            continue
        for t in tags:
            buckets[t].append(s)
    return buckets


def _heatmap_from_signals(signals: list[dict[str, Any]], metric: str) -> dict[str, dict[str, float]]:
    grid: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for s in signals:
        sid = str(s.get("strategyId") or "unknown")
        tags = list(s.get("sessions") or ([s["session"]] if s.get("session") else ["UNKNOWN"]))
        conf = float(s.get("confidenceScore") or 0)
        active = 1.0 if s.get("status") in LIVE_UI and s.get("status") != "CANDIDATE" else 0.0
        for tag in tags:
            if metric == "confidence":
                grid[sid][tag].append(conf)
            elif metric == "active":
                grid[sid][tag].append(active)
            else:
                grid[sid][tag].append(1.0)
    out: dict[str, dict[str, float]] = {}
    for sid, row in grid.items():
        out[sid] = {}
        for tag, vals in row.items():
            if metric in ("confidence", "active"):
                out[sid][tag] = round(_mean(vals), 2)
            else:
                out[sid][tag] = float(len(vals))
    return out


def _heatmap_from_backtests(backtests: list[dict[str, Any]], metric: str) -> dict[str, dict[str, float]]:
    strategies: dict[str, dict[str, float]] = {}
    for b in backtests:
        sid = str(b.get("strategyId") or "unknown")
        row = strategies.setdefault(sid, {s: 0.0 for s in SESSION_ORDER})
        by = b.get("by_session") or {}
        for sess, stats in by.items():
            if sess not in row:
                row[sess] = 0.0
            if metric == "winRate":
                row[sess] += float(stats.get("winRate") or 0)
            elif metric == "count":
                row[sess] += float(stats.get("count") or 0)
            else:
                row[sess] += float(stats.get("net") or 0)
    return strategies


def build_dashboard(store: Any, metric: str = "count") -> dict[str, Any]:
    st = session_state()
    intel = list(store.intel or [])
    signals = list(store.signals or [])
    buckets = _bucket_signals(signals)
    live = _intel_stats(intel)
    markets = {}
    for name in SESSION_WINDOWS:
        markets[name] = {**cash_session_status(name, st.now_utc), **_signal_stats(buckets.get(name) or [])}
        if name in st.active:
            markets[name].update({k: live[k] for k in ("avgVolatility", "avgVolume", "avgMomentum", "breakouts", "avgChange")})
    overlaps = []
    for tag in OVERLAP_PAIRS:
        row = overlap_status(tag, st.now_utc)
        row.update(_signal_stats(buckets.get(tag) or []))
        if tag in st.active:
            row.update({k: live[k] for k in ("avgVolatility", "avgVolume", "avgMomentum", "breakouts", "avgChange")})
        overlaps.append(row)
        markets[tag] = {k: row.get(k) for k in ("signals", "activeSignals", "avgConfidence", "avgVolatility", "avgVolume", "breakouts")}

    overlap_sigs = buckets.get("LONDON_NEW_YORK") or []
    london_only = [s for s in buckets.get("LONDON") or [] if "NEW_YORK" not in (s.get("sessions") or [])]
    ny_only = [s for s in buckets.get("NEW_YORK") or [] if "LONDON" not in (s.get("sessions") or [])]
    asia_only = [s for s in buckets.get("ASIA") or [] if "LONDON" not in (s.get("sessions") or [])]

    hour_sig: dict[int, int] = defaultdict(int)
    for s in signals:
        ts = s.get("createdAt") or 0
        if ts > 1e12:
            ts = ts / 1000.0
        if ts:
            hour_sig[datetime.fromtimestamp(float(ts), tz=timezone.utc).hour] += 1
    timeline = hour_timeline(st.now_utc)
    for row in timeline:
        row["signalCount"] = hour_sig.get(int(row["hourUtc"]), 0)

    top = []
    for r in intel[:12]:
        top.append(
            {
                "symbol": r.get("symbol"),
                "last": r.get("last"),
                "change24h": r.get("change24h"),
                "scores": r.get("scores"),
                "tags": (r.get("tags") or [])[:4],
                "signal": next((s for s in signals if s.get("symbol") == r.get("symbol") and s.get("status") in LIVE_UI), None),
            }
        )

    live_ov = [x for x in overlaps if x.get("active")]
    live_ov.sort(key=lambda x: 0 if x.get("name") == "LONDON_NEW_YORK" else 1)
    waiting = [x for x in overlaps if not x.get("active")]
    waiting.sort(key=lambda x: int(x.get("untilStartSeconds") or 10**9))
    primary_ov = live_ov[0] if live_ov else (waiting[0] if waiting else None)
    return {
        "nowUtc": st.now_utc.isoformat(),
        "active": list(st.active),
        "overlap": st.overlap,
        "overlapsActive": list(st.overlaps),
        "next": st.next_session,
        "countdownSeconds": st.seconds_to_next,
        "overlapLive": bool(st.overlap),
        "primaryOverlap": primary_ov,
        "windows": [cash_session_status(n, st.now_utc) for n in SESSION_WINDOWS],
        "overlaps": overlaps,
        "markets": markets,
        "live": live,
        "universe": len(store.tickers or intel),
        "scored": len(intel),
        "compare": {
            "LONDON_NEW_YORK": _signal_stats(overlap_sigs),
            "LONDON_ONLY": _signal_stats(london_only),
            "NEW_YORK_ONLY": _signal_stats(ny_only),
            "ASIA_ONLY": _signal_stats(asia_only),
            "ASIA_LONDON": _signal_stats(buckets.get("ASIA_LONDON") or []),
        },
        "timeline": timeline,
        "heatmapSignals": _heatmap_from_signals(signals, metric if metric in ("count", "confidence", "active") else "count"),
        "heatmapBacktests": _heatmap_from_backtests(list(store.backtests or []), metric if metric in ("net", "winRate", "count") else "net"),
        "heatmapSessions": list(SESSION_ORDER),
        "topSymbols": top,
        "overlapSignals": [
            {
                "id": s.get("id"),
                "symbol": s.get("symbol"),
                "direction": s.get("direction"),
                "strategy": s.get("strategy"),
                "status": s.get("status"),
                "confidenceScore": s.get("confidenceScore"),
                "session": s.get("session"),
                "sessions": s.get("sessions"),
            }
            for s in (overlap_sigs or buckets.get("ASIA_LONDON") or [])[:40]
        ],
    }
