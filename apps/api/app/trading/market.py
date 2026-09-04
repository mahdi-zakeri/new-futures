"""Unified market board: composes the already-computed Activity / Vol-Expansion / Flow rows
by symbol into one row. No scoring/threshold logic lives here — every field is read straight
from each lens's own rank.py::_universe() (already-cached, already-scored output); nothing is
recomputed. Vol-Expansion's fields are kept unprefixed (unchanged shape, it's the base this
merge extends). Activity/Flow contribute only their lens-unique fields — relativeVolume /
volatilityRatio / oiChange are the same canonical compute_features() numbers under all three
lenses and are shown once, under Vol-Expansion, not duplicated per lens.
"""

from __future__ import annotations

from typing import Any, Literal

from app.trading.activity.rank import _universe as _activity_universe
from app.trading.flow.rank import _universe as _flow_universe
from app.trading.vol_expansion.rank import _universe as _ve_universe
from app.trading.vol_expansion.rank import flatten as _ve_flatten

SORT_KEYS = {
    # Vol-Expansion — unprefixed, same names/semantics as vol_expansion.rank.SORT_KEYS.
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
    # Activity — lens-unique fields only.
    "activityScore",
    # Flow — lens-unique fields only.
    "capitalFlowScore",
    "flowConfidence",
}


def _row_for(per: dict[str, Any] | None, timeframe: str) -> dict[str, Any] | None:
    if not per:
        return None
    return per.get(timeframe) or per.get("15m")


def _merge_row(symbol: str, ve: dict[str, Any] | None, act: dict[str, Any] | None, fl: dict[str, Any] | None) -> dict[str, Any]:
    row: dict[str, Any] = {"symbol": symbol}
    if ve:
        row.update(_ve_flatten(ve))
    if act:
        row["activityScore"] = act.get("activityScore")
        row["activityState"] = act.get("state")
        row["activityDirection"] = act.get("direction")
        row["activityCategory"] = act.get("category")
        row["activityAcceleration"] = act.get("activityAcceleration")
        row["activityBreakout"] = act.get("activityBreakout")
        row["pattern"] = act.get("pattern")
    if fl:
        row["capitalFlowScore"] = fl.get("capitalFlowScore")
        row["flowConfidence"] = fl.get("confidence")
        row["flowState"] = fl.get("flowState")
        row["flowBias"] = fl.get("flowBias")
        row["flowLeveragePressure"] = fl.get("leveragePressure")
        row["flowDataQuality"] = fl.get("dataQuality")
        row["flowChaseRisk"] = fl.get("chaseRisk")
        row["flowHypothesis"] = fl.get("priceOiHypothesis")
    row["symbol"] = symbol
    row["hasVolExpansion"] = ve is not None
    row["hasActivity"] = act is not None
    row["hasFlow"] = fl is not None
    return row


def build_rows(store: Any, timeframe: str = "15m") -> list[dict[str, Any]]:
    """Every symbol seen by any of the three lenses, merged one row per symbol. Unfiltered,
    unsorted — callers filter/sort/limit (see filter_rows/sort_rows below)."""
    ve_by_sym = {sym: _row_for(per, timeframe) for sym, per in _ve_universe(store)}
    act_by_sym = {sym: _row_for(per, timeframe) for sym, per in _activity_universe(store)}
    flow_by_sym = {sym: _row_for(per, timeframe) for sym, per in _flow_universe(store)}
    all_symbols = set(ve_by_sym) | set(act_by_sym) | set(flow_by_sym)
    rows: list[dict[str, Any]] = []
    for sym in all_symbols:
        ve, act, fl = ve_by_sym.get(sym), act_by_sym.get(sym), flow_by_sym.get(sym)
        if not (ve or act or fl):
            continue
        rows.append(_merge_row(sym, ve, act, fl))
    return rows


def filter_rows(
    rows: list[dict[str, Any]],
    *,
    q: str | None = None,
    min_score: float | None = None,
    min_vol_ratio: float | None = None,
    min_volume_ratio: float | None = None,
    min_oi_change: float | None = None,
    direction: str | None = None,
    state: str | None = None,
) -> list[dict[str, Any]]:
    """Same filter semantics as vol_expansion.rank.rank_board() — applied here to the merged
    row instead of duplicated per-lens, since these are the base (Vol-Expansion) fields.

    Missing numeric fields are treated as 0 (same as min_score): a positive threshold excludes
    activity-only / flow-only rows that have no Vol-Expansion lens. oiChange uses abs(), matching
    rank_board() and sort_rows().
    """
    out = rows
    if q:
        u = q.upper()
        out = [r for r in out if u in str(r.get("symbol") or "").upper()]
    if min_score is not None:
        out = [r for r in out if float(r.get("signalScore") or 0) >= min_score]
    if min_vol_ratio is not None:
        out = [r for r in out if float(r.get("volatilityRatio") or 0) >= min_vol_ratio]
    if min_volume_ratio is not None:
        out = [r for r in out if float(r.get("volumeRatio") or 0) >= min_volume_ratio]
    if min_oi_change is not None:
        out = [r for r in out if abs(float(r.get("oiChange") or 0)) >= min_oi_change]
    if direction:
        d = direction.upper()
        out = [r for r in out if r.get("direction") == d]
    if state:
        s = state.upper()
        out = [r for r in out if r.get("signalState") == s]
    return out


def sort_rows(rows: list[dict[str, Any]], *, sort: str, dir: Literal["asc", "desc"] = "desc") -> list[dict[str, Any]]:
    key = sort if sort in SORT_KEYS else "signalScore"

    def sort_val(r: dict[str, Any]) -> float:
        if key == "oiChange":
            return abs(float(r.get("oiChange") or 0))
        return float(r.get(key) or 0)

    rows.sort(key=sort_val, reverse=(dir != "asc"))
    return rows
