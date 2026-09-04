"""Discipline tab analytics: stop-loss counterfactual, volatility-based reference stop, and
near-miss (large-drawdown-then-win) trades. Diagnostic/retrospective only — read-only history
and public kline data, never touches live orders or lifecycle/strategy logic.

No pre-existing "discipline-adjusted-counterfactual" capping logic was found anywhere in this
codebase (searched lifecycle.py, rr.py, capital_risk.py, docs/working-memory/) despite the
task brief assuming one existed from a companion prompt — this module is a fresh design, built
once here as the single source of truth for both the reference stop and the counterfactual cap
that's derived from it (see reference_stop_distance / counterfactual_loss below).

Every number here carries an explicit basis field, matching capital_risk.py's own
basis/equityBasis transparency convention — never an unexplained figure.
"""

from __future__ import annotations

import logging
from typing import Any

from app.analytics.engine import Klines
from app.online.scope import online_scope
from app.trading.features import compute_features

log = logging.getLogger("ourbit.perf.discipline")

REF_STOP_ATR_PERIOD = 14
REF_STOP_LOOKBACK_BARS = 60
REF_STOP_INTERVAL = "Min60"

REF_STOP_DISCLAIMER = (
    "Illustrative reference point only — a volatility-normalized stop distance for this "
    "symbol at this time, derived from its own historical ATR. Not a recommendation for any "
    "specific future trade."
)

NO_HISTORY = "no_historical_candles"
INSUFFICIENT_BARS = "insufficient_bars_for_atr"
COMPUTED = "atr_percentage_at_entry"


async def _fetch_reference_klines(client: Any, symbol: str, entry_time_s: float) -> Klines | None:
    """One bounded call for a short window ending at/before entry_time_s — no multi-page
    backfill needed at this small a window (unlike scripts/pattern_discovery.py's multi-year
    fetch). Client-side filtered to bars at/before entry_time_s regardless of whether the
    remote `end` param is honored server-side — avoids any look-ahead bias by construction,
    not by trusting undocumented API semantics."""
    try:
        # Reuses the same registered online-data feature scripts/pattern_discovery.py already
        # uses for historical kline pulls (app/online/registry.py) — not a new, unregistered
        # feature name that the online gate would deny.
        with online_scope("research_klines", data_type="candles", symbol=symbol, timeframe=REF_STOP_INTERVAL, refresh="on_demand"):
            raw = await client.kline(symbol, REF_STOP_INTERVAL, end=int(entry_time_s))
    except Exception:
        log.debug("reference kline fetch failed for %s", symbol, exc_info=True)
        return None
    kl = Klines.from_api(REF_STOP_INTERVAL, raw if isinstance(raw, dict) else {})
    if not kl.close or not kl.time:
        return None
    # Ourbit kline `time` is native seconds (see app.trading.mtf.to_ms's own docstring).
    keep = [i for i, t in enumerate(kl.time) if float(t) <= entry_time_s]
    if not keep:
        return None
    end_i = keep[-1] + 1
    return Klines(
        interval=REF_STOP_INTERVAL,
        time=kl.time[:end_i],
        open=kl.open[:end_i],
        high=kl.high[:end_i],
        low=kl.low[:end_i],
        close=kl.close[:end_i],
        vol=kl.vol[:end_i],
        amount=(kl.amount[:end_i] if kl.amount else [0.0] * end_i),
    )


async def reference_stop_distance(
    client: Any,
    symbol: str,
    entry_time_s: float,
    *,
    lookback_bars: int = REF_STOP_LOOKBACK_BARS,
    atr_period: int = REF_STOP_ATR_PERIOD,
) -> dict[str, Any]:
    """A volatility-normalized reference stop distance for `symbol` as of `entry_time_s`,
    from that symbol's own closed-bar history — same ATR_percentage formula compute_features()
    already uses live (see app.analytics.engine.atr_pct, period=14), same historical-fetch
    approach as scripts/pattern_discovery.py (public kline endpoint, no new integration).

    Returns {"available": bool, "refStopPct": float | None, "atrPercentage": float | None,
    "basis": str, "disclaimer": str} — refStopPct is a fraction (0.03 = 3%), never fabricated
    when there isn't enough history (basis explains exactly why, same transparency standard as
    capital_risk.py's basis/equityBasis labels).
    """
    kl = await _fetch_reference_klines(client, symbol, entry_time_s)
    if kl is None or len(kl.close) < lookback_bars + atr_period + 1:
        return {
            "available": False,
            "refStopPct": None,
            "atrPercentage": None,
            "basis": NO_HISTORY if kl is None else INSUFFICIENT_BARS,
            "disclaimer": REF_STOP_DISCLAIMER,
        }
    feat = compute_features(symbol, "1h", kl, int(entry_time_s * 1000))
    atr_pct_value = feat.get("values", {}).get("ATR_percentage")
    if atr_pct_value is None or atr_pct_value <= 0:
        return {
            "available": False,
            "refStopPct": None,
            "atrPercentage": None,
            "basis": INSUFFICIENT_BARS,
            "disclaimer": REF_STOP_DISCLAIMER,
        }
    return {
        "available": True,
        "refStopPct": round(atr_pct_value / 100.0, 6),
        "atrPercentage": round(atr_pct_value, 4),
        "basis": COMPUTED,
        "disclaimer": REF_STOP_DISCLAIMER,
    }


def counterfactual_loss(
    trade: dict[str, Any],
    ref_stop: dict[str, Any],
    *,
    contract_size: float = 1.0,
) -> dict[str, Any]:
    """Fresh design (see module docstring) — not a reuse of any pre-existing capping rule,
    none was found. Caps a loss trade's realized loss at the cash value implied by the
    reference ATR stop distance, using the SAME cash formula as
    capital_risk.py::capital_at_risk_for_trade (stop_distance_cash = price_distance * qty *
    contract_size) so this doesn't invent a second risk-cash computation. Only meaningful for
    trades with no real stopLoss (currently effectively all of them) and a negative netPnl —
    callers should filter to that before calling.

    Returns {"actualLossCash", "cappedLossCash", "avoidableCash", "refStopPct", "basis"} — all
    None with a basis explaining why when the reference stop or trade fields are unavailable.
    """
    actual = float(trade.get("netPnl") or 0.0)
    if actual >= 0:
        return {"actualLossCash": actual, "cappedLossCash": actual, "avoidableCash": 0.0, "refStopPct": None, "basis": "not_a_loss"}
    if not ref_stop.get("available"):
        return {"actualLossCash": actual, "cappedLossCash": None, "avoidableCash": None, "refStopPct": None, "basis": ref_stop.get("basis")}
    entry = trade.get("entryPrice")
    qty = trade.get("quantity")
    if entry is None or qty is None:
        return {"actualLossCash": actual, "cappedLossCash": None, "avoidableCash": None, "refStopPct": None, "basis": "missing_trade_fields"}
    ref_stop_pct = float(ref_stop["refStopPct"])
    qty_units = float(qty) * float(contract_size)
    reference_risk_cash = ref_stop_pct * float(entry) * qty_units
    capped = -min(abs(actual), reference_risk_cash)
    return {
        "actualLossCash": round(actual, 6),
        "cappedLossCash": round(capped, 6),
        # actual and capped are both <= 0; avoidable = how much LESS negative the capped loss
        # is, i.e. a positive dollar amount that would have been kept (capped - actual >= 0).
        "avoidableCash": round(capped - actual, 6),
        "refStopPct": ref_stop_pct,
        "basis": "capped_at_reference_atr_stop_cash",
    }


def near_miss_equity_pct(
    trade: dict[str, Any],
    mae_price_distance: float | None,
    *,
    contract_size: float = 1.0,
) -> dict[str, Any]:
    """How close a WIN trade came to a large loss, expressed as % of the account equity it was
    actually risked against. `equityAtTrade`/`equityBasis` are read straight off the trade dict
    as already annotated by capital_risk.py::annotate_capital_at_risk (same equity source, never
    a separately-derived figure). `mae_price_distance` is the trade's own realized max-adverse
    price excursion from scripts/reconstruct_mae.py — not a formula invented here."""
    equity = trade.get("equityAtTrade")
    qty = trade.get("quantity")
    if equity is None or float(equity) <= 0 or mae_price_distance is None or qty is None:
        return {
            "available": False,
            "maeCash": None,
            "maeEquityPct": None,
            "equityBasis": trade.get("equityBasis"),
        }
    mae_cash = float(mae_price_distance) * float(qty) * float(contract_size)
    pct = (mae_cash / float(equity)) * 100.0
    return {
        "available": True,
        "maeCash": round(mae_cash, 6),
        "maeEquityPct": round(pct, 4),
        "equityBasis": trade.get("equityBasis"),
    }
