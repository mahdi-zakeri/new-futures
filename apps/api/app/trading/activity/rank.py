"""Cross-market activity boards. Separate rankings — not one blended number."""

from __future__ import annotations

from typing import Any, Literal

from app.trading.activity.schema import ACTIVITY_TFS, BOARDS

BOARD_KEY = {
    "activity": "activityScore",
    "price_movement": None,  # component score
    "volatility": None,
    "volume_anomaly": None,
    "momentum": None,
    "oi_activity": None,
    "liquidation_activity": None,
}

COMP_FOR_BOARD = {
    "price_movement": "price_movement",
    "volatility": "relative_volatility",
    "volume_anomaly": "relative_volume",
    "momentum": "momentum",
    "oi_activity": "oi_activity",
    "liquidation_activity": "liquidation_activity",
}


def _comp_score(row: dict[str, Any], board: str) -> float | None:
    if board == "activity":
        return row.get("activityScore")
    key = COMP_FOR_BOARD.get(board)
    if not key:
        return None
    c = (row.get("components") or {}).get(key) or {}
    if c.get("status") != "AVAILABLE":
        return None
    return c.get("score")


def _universe(store: Any) -> list[tuple[str, dict[str, Any]]]:
    """Full scan universe: the detailed top-N board plus the lightweight full-coverage scan
    tier for everything the detailed board's Redis trim leaves out — same pattern as
    app/trading/vol_expansion/rank.py::_universe(). Prefers the detailed row when a symbol has
    both, so existing detailed-tier consumers see no change."""
    detailed = store.activity or {}
    scan = getattr(store, "activity_scan", None) or {}
    if not scan:
        return list(detailed.items())
    out = list(detailed.items())
    out.extend((sym, per) for sym, per in scan.items() if sym not in detailed)
    return out


def liquid_enough(row: dict[str, Any], preset: str) -> bool:
    if preset in ("", "ALL", "all"):
        return True
    if row.get("highActivityHighRisk") and preset in ("LIQUID", "HIGH_LIQUIDITY", "LIQUID_MARKETS_ONLY"):
        return False
    if preset in ("HIGH_LIQUIDITY", "HIGH_LIQUIDITY_ONLY"):
        return bool(row.get("liquidityOk")) and not row.get("highActivityHighRisk")
    return bool(row.get("liquidityOk"))


def rank_board(
    store: Any,
    *,
    timeframe: str = "15m",
    board: str = "activity",
    liquidity: str = "ALL",
    min_score: float | None = None,
    direction: str | None = None,
    state: str | None = None,
    session: str | None = None,
    sort: str | None = None,
    dir: Literal["asc", "desc"] = "desc",
    limit: int = 80,
) -> list[dict[str, Any]]:
    tf = timeframe if timeframe in ACTIVITY_TFS else "15m"
    board = board if board in BOARDS else "activity"
    rows: list[dict[str, Any]] = []
    for _sym, per in _universe(store):
        row = per.get(tf)
        if not row:
            continue
        if not liquid_enough(row, liquidity):
            continue
        if direction and row.get("direction") != direction.upper() and direction.upper() not in ("ALL", ""):
            continue
        if state and row.get("state") != state.upper():
            continue
        if session and session not in (row.get("sessions") or []):
            continue
        score = _comp_score(row, board)
        if score is None:
            continue
        if min_score is not None and (row.get("activityScore") or 0) < min_score:
            continue
        rows.append(row)
    key = sort or board
    def sort_val(r: dict[str, Any]) -> float:
        if key in ("activityScore", "activity", "", None):
            return float(r.get("activityScore") or 0)
        if key in ("priceChange", "movementPct"):
            return abs(float(r.get("movementPct") or 0))
        if key in ("relativeVolume", "rvol"):
            return float(r.get("relativeVolume") or 0)
        if key in ("volatility", "volatilityRatio"):
            return float(r.get("volatilityRatio") or 0)
        if key == "momentum":
            return float(((r.get("components") or {}).get("momentum") or {}).get("score") or 0)
        if key in ("oiChange", "oi"):
            return abs(float(r.get("oiChange") or 0))
        if key == "volume":
            return float(r.get("relativeVolume") or 0)
        if key == "liquidity":
            return 1.0 if r.get("liquidityOk") else 0.0
        return float(_comp_score(r, board) or r.get("activityScore") or 0)

    rows.sort(key=sort_val, reverse=(dir != "asc"))
    out = []
    for i, r in enumerate(rows[:limit], start=1):
        item = dict(r)
        item["rank"] = i
        item["boardScore"] = _comp_score(r, board)
        out.append(item)
    return out


def history_as_of(store: Any, symbol: str, timeframe: str, as_of_ts: float | None) -> list[float]:
    hist = list((store.activity_history.get(symbol) or {}).get(timeframe) or [])
    # Ring is scores in time order; as-of for live cache is "already computed at T". Replay uses score_timeframe.
    return hist


def ai_context(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    return {
        "symbol": row.get("symbol"),
        "timeframe": row.get("timeframe"),
        "activity_score": row.get("activityScore"),
        "activity_state": row.get("state"),
        "direction": row.get("direction"),
        "relative_volume": row.get("relativeVolume"),
        "volatility_percentile": row.get("relativePercentile"),
        "activity_acceleration": row.get("activityAcceleration"),
        "oi_change": row.get("oiChange"),
        "activity_breakout": row.get("activityBreakout"),
        "category": row.get("category"),
        "coverage": row.get("coverage"),
    }
