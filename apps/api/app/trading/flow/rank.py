"""Scanner boards for capital-flow hypotheses. Separate from activity rankings."""

from __future__ import annotations

from typing import Any

from app.trading.flow.schema import BOARDS, FLOW_TFS


def rank_board(
    store: Any,
    *,
    timeframe: str = "15m",
    board: str = "flow",
    limit: int = 80,
) -> list[dict[str, Any]]:
    tf = timeframe if timeframe in FLOW_TFS else "15m"
    board = board if board in BOARDS else "flow"
    rows: list[dict[str, Any]] = []
    for _sym, per in (store.flow or {}).items():
        row = per.get(tf)
        if not row or row.get("capitalFlowScore") is None:
            continue
        if board == "inflow" and row.get("flowBias") != "INFLOW":
            continue
        if board == "outflow" and row.get("flowBias") != "OUTFLOW":
            continue
        if board == "divergence" and row.get("flowState") != "FLOW_DIVERGENCE":
            continue
        if board == "leverage" and row.get("leveragePressure") not in ("ELEVATED", "HIGH", "EXTREME"):
            continue
        if board == "covering" and row.get("flowState") not in (
            "SHORT_COVERING_HYPOTHESIS",
            "LONG_CLOSING_HYPOTHESIS",
            "SHORT_SQUEEZE",
            "LONG_SQUEEZE",
        ):
            continue
        if board == "oi_anomaly" and (row.get("oiChange") is None or abs(float(row["oiChange"])) < 0.02):
            continue
        if board == "volume_anomaly" and float(row.get("relativeVolume") or 0) < 2.0:
            continue
        rows.append(row)

    def key(r: dict[str, Any]) -> float:
        if board == "leverage":
            return float(r.get("leverageScore") or 0)
        if board == "oi_anomaly":
            return abs(float(r.get("oiChange") or 0))
        if board == "volume_anomaly":
            return float(r.get("relativeVolume") or 0)
        if board in ("inflow", "outflow", "flow"):
            return float(r.get("capitalFlowScore") or 0)
        return float(r.get("confidence") or 0)

    rows.sort(key=key, reverse=True)
    out = []
    for i, r in enumerate(rows[:limit], start=1):
        item = dict(r)
        item["rank"] = i
        out.append(item)
    return out
