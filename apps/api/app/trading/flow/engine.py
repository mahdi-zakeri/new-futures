"""Refresh STORE.flow from closed klines. Reuses activity OI prev; never peeks future bars."""

from __future__ import annotations

import time
from typing import Any

from app.analytics.engine import Klines
from app.trading.features import TF_MAP
from app.trading.flow.schema import FLOW_TFS, normalize_weights
from app.trading.flow.score import score_flow
from app.trading.mtf import slice_completed


def refresh_flow(
    store: Any,
    *,
    symbols: list[str] | None = None,
    timeframes: tuple[str, ...] | None = None,
    now_ms: int | None = None,
) -> list[dict[str, Any]]:
    tfs = timeframes or FLOW_TFS
    ts = now_ms if now_ms is not None else int(time.time() * 1000)
    weights = normalize_weights(getattr(store, "flow_weights", None) or None)
    wanted = symbols or list(store.klines.keys())
    updated: list[dict[str, Any]] = []
    for sym in wanted:
        raw_map = store.klines.get(sym) or {}
        intel = next((r for r in store.intel if r.get("symbol") == sym), None) or {}
        ticker = store.tickers.get(sym) or {}
        depth = store.depths.get(sym)
        deals = store.deals.get(sym)
        oi = intel.get("openInterest")
        if oi is None:
            oi = ticker.get("holdVol")
        oi_prev = (getattr(store, "flow_oi_prev", {}) or {}).get(sym)
        funding = intel.get("fundingRate")
        if funding is None:
            funding = ticker.get("fundingRate")
        funding_prev = (getattr(store, "flow_funding_prev", {}) or {}).get(sym)
        activity_row = ((store.activity.get(sym) or {}).get("15m") or {})
        for tf in tfs:
            ourbit = TF_MAP.get(tf, tf)
            raw = raw_map.get(ourbit)
            if not raw:
                continue
            kl = raw if isinstance(raw, Klines) else Klines.from_api(ourbit, raw)
            closed = slice_completed({ourbit: kl}, ts).get(ourbit)
            if not closed or not closed.close:
                continue
            prev = ((store.flow.get(sym) or {}).get(tf) or {})
            row = score_flow(
                sym,
                tf,
                closed,
                ts,
                weights=weights,
                depth=depth,
                deals=deals,
                oi=float(oi) if oi is not None else None,
                oi_prev=float(oi_prev) if oi_prev is not None else None,
                funding=float(funding) if funding is not None else None,
                funding_prev=float(funding_prev) if funding_prev is not None else None,
                index_price=intel.get("indexPrice") or ticker.get("indexPrice"),
                fair_price=intel.get("fairPrice") or ticker.get("fairPrice"),
                activity_score=activity_row.get("activityScore"),
                last_score=prev.get("capitalFlowScore"),
            )
            if not row:
                continue
            store.flow.setdefault(sym, {})[tf] = row
            if row.get("capitalFlowScore") is not None:
                hist = list((store.flow_history.get(sym) or {}).get(tf) or [])
                hist.append(
                    {
                        "ts": ts,
                        "score": row["capitalFlowScore"],
                        "state": row.get("flowState"),
                        "bias": row.get("flowBias"),
                    }
                )
                del hist[-240:]
                store.flow_history.setdefault(sym, {})[tf] = hist
            updated.append(row)
        if funding is not None:
            store.flow_funding_prev[sym] = float(funding)
        if oi is not None:
            store.flow_oi_prev[sym] = float(oi)
        _stamp_mtf(store, sym)
    return updated


def _stamp_mtf(store: Any, symbol: str) -> None:
    per = store.flow.get(symbol) or {}
    biases = [per[tf].get("flowBias") for tf in ("4h", "1h", "15m", "5m") if per.get(tf)]
    if not biases:
        return
    agree = len(set(biases)) == 1 and biases[0] not in (None, "NEUTRAL")
    for row in per.values():
        row["mtfAgree"] = agree
        row["mtfSummary"] = {tf: (per[tf].get("flowState") if per.get(tf) else None) for tf in FLOW_TFS}


def get_row(store: Any, symbol: str, timeframe: str) -> dict[str, Any] | None:
    return (store.flow.get(symbol) or {}).get(timeframe)


def matrix_for(store: Any, symbols: list[str] | None = None) -> list[dict[str, Any]]:
    keys = symbols or list(store.flow.keys())
    out = []
    for sym in keys:
        per = store.flow.get(sym) or {}
        row: dict[str, Any] = {"symbol": sym, "mtfAgree": False}
        for tf in FLOW_TFS:
            cell = per.get(tf)
            row[tf] = (
                {
                    "capitalFlowScore": cell.get("capitalFlowScore"),
                    "flowState": cell.get("flowState"),
                    "flowBias": cell.get("flowBias"),
                    "confidence": cell.get("confidence"),
                    "leveragePressure": cell.get("leveragePressure"),
                }
                if cell
                else None
            )
        row["mtfAgree"] = any(bool(c and (store.flow.get(sym) or {}).get(tf, {}).get("mtfAgree")) for tf, c in [(t, row[t]) for t in FLOW_TFS])
        out.append(row)
    return out


def timeline_for(store: Any, symbol: str, timeframe: str = "15m") -> list[dict[str, Any]]:
    return list((store.flow_history.get(symbol) or {}).get(timeframe) or [])[-80:]
