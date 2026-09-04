"""Scanner rankings and filters for volatility expansion."""

from __future__ import annotations

from typing import Any, Literal

from app.trading.vol_expansion.schema import PRIMARY_TFS

SORT_KEYS = {
    "signalScore",
    "volatilityRatio",
    "volatilityAcceleration",
    "directionalEfficiency",
    "volumeRatio",
    "atrPercentage",
    "oiChange",
    "price",
    "change24h",
    "change5m",
    "change15m",
    "change1h",
    "change4h",
    "change24hMtf",
    "avgAbs5m",
    "avgAbs1h",
    "keyMaTestAtr",
    "compressionRatio",
}


def _mtf(row: dict[str, Any], tf: str, field: str) -> float | None:
    pack = (row.get("mtfChanges") or {}).get(tf) or {}
    v = pack.get(field)
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


# Flattened key -> (mtfChanges timeframe, field) source for detailed rows.
_FLATTEN_SOURCE = {
    "change5m": ("5m", "signedChange"),
    "change15m": ("15m", "signedChange"),
    "change1h": ("1h", "signedChange"),
    "change4h": ("4h", "signedChange"),
    "change12h": ("12h", "signedChange"),
    "change24hMtf": ("24h", "signedChange"),
    "avgAbs5m": ("5m", "avgAbsoluteChange"),
    "avgAbs1h": ("1h", "avgAbsoluteChange"),
}


def flatten(row: dict[str, Any]) -> dict[str, Any]:
    """Derive per-timeframe change fields from mtfChanges.

    Skip-if-present: the lean full-universe scan tier (see persist._vol_expansion_payload)
    already carries these fields pre-flattened and has no mtfChanges to derive from — passing
    it through here must not clobber them with None.
    """
    out = dict(row)
    for key, (tf, field) in _FLATTEN_SOURCE.items():
        if out.get(key) is None:
            out[key] = _mtf(row, tf, field)
    return out


def _universe(store: Any) -> list[tuple[str, dict[str, Any]]]:
    """Full scan universe: the detailed top-N board plus the lightweight full-coverage scan
    tier for everything the detailed board's Redis trim leaves out (see persist.py). Prefers
    the detailed row when a symbol has both, so existing detailed-tier consumers of rank_board
    output see no change. Falls back cleanly to detailed-only if the scan tier is absent
    (older cached payload, or a process that hasn't hydrated it yet)."""
    detailed = store.vol_expansion or {}
    scan = getattr(store, "vol_expansion_scan", None) or {}
    if not scan:
        return list(detailed.items())
    out = list(detailed.items())
    out.extend((sym, per) for sym, per in scan.items() if sym not in detailed)
    return out


def rank_board(
    store: Any,
    *,
    timeframe: str = "15m",
    sort: str = "signalScore",
    dir: Literal["asc", "desc"] = "desc",
    min_score: float | None = None,
    min_vol_ratio: float | None = None,
    min_volume_ratio: float | None = None,
    min_oi_change: float | None = None,
    direction: str | None = None,
    state: str | None = None,
    q: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    tf = timeframe if timeframe in PRIMARY_TFS or timeframe in ("5m", "15m", "1h", "4h", "24h") else "15m"
    rows: list[dict[str, Any]] = []
    for sym, per in _universe(store):
        row = per.get(tf) or per.get("15m")
        if not row:
            continue
        if q and q.upper() not in str(sym).upper():
            continue
        if min_score is not None and float(row.get("signalScore") or 0) < min_score:
            continue
        if min_vol_ratio is not None and (row.get("volatilityRatio") is None or float(row["volatilityRatio"]) < min_vol_ratio):
            continue
        if min_volume_ratio is not None and (row.get("volumeRatio") is None or float(row["volumeRatio"]) < min_volume_ratio):
            continue
        if min_oi_change is not None and (row.get("oiChange") is None or abs(float(row["oiChange"])) < min_oi_change):
            continue
        if direction and row.get("direction") != direction.upper():
            continue
        if state and row.get("signalState") != state.upper():
            continue
        rows.append(flatten(row))

    key = sort if sort in SORT_KEYS else "signalScore"

    def sort_val(r: dict[str, Any]) -> float:
        if key == "oiChange":
            return abs(float(r.get("oiChange") or 0))
        if key == "volatilityAcceleration":
            return float(r.get("volatilityAcceleration") or 0)
        return float(r.get(key) or 0)

    rows.sort(key=sort_val, reverse=(dir != "asc"))
    for i, r in enumerate(rows[:limit], 1):
        r["rank"] = i
    return rows[:limit]
