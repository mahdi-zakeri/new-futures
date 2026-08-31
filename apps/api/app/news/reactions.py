"""Market reaction snapshots around news. Filled from closed klines only."""

from __future__ import annotations

from typing import Any

HORIZONS_MS = {
    "1m": 60_000,
    "5m": 300_000,
    "15m": 900_000,
    "30m": 1_800_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
    "24h": 86_400_000,
}


def _at(kl: Any, ts_ms: int) -> dict[str, float] | None:
    times = getattr(kl, "time", None) or []
    if not times:
        return None
    idx = None
    for i, t in enumerate(times):
        if int(t) <= ts_ms:
            idx = i
        else:
            break
    if idx is None:
        return None
    close = float(kl.close[idx])
    vol = float(kl.vol[idx]) if getattr(kl, "vol", None) else 0.0
    return {"ts": float(times[idx]), "close": close, "vol": vol, "index": float(idx)}


def reaction_for_event(event: dict[str, Any], klines_by_symbol: dict[str, Any]) -> dict[str, Any] | None:
    assets = [str(a).upper() for a in (event.get("assets") or [])]
    if not assets:
        return None
    ts = float(event.get("publishedTs") or event.get("discovered_at") or 0)
    if ts < 1e11:
        ts_ms = int(ts * 1000)
    else:
        ts_ms = int(ts)
    after: dict[str, Any] = {}
    before: dict[str, Any] = {}
    for sym in assets[:3]:
        kl = klines_by_symbol.get(sym)
        if kl is None:
            continue
        b = _at(kl, ts_ms)
        if not b:
            continue
        before[sym] = b
        row: dict[str, Any] = {}
        for name, delta in HORIZONS_MS.items():
            a = _at(kl, ts_ms + delta)
            if not a:
                continue
            ch = (a["close"] - b["close"]) / b["close"] if b["close"] else 0.0
            row[name] = {
                "priceChange": round(ch, 6),
                "volumeChange": round((a["vol"] - b["vol"]) / b["vol"], 6) if b["vol"] else None,
            }
        if row:
            after[sym] = row
    if not after:
        return None
    return {
        "eventId": event.get("id"),
        "event_time": ts_ms,
        "published_at": event.get("publishedTs"),
        "discovered_at": event.get("discovered_at"),
        "price_before": {s: v["close"] for s, v in before.items()},
        "volume_before": {s: v["vol"] for s, v in before.items()},
        "after": after,
        "oi_before": None,
        "oi_after": None,
        "note": "OI/funding filled when ticker history exists; never uses future bars beyond as-of.",
    }
