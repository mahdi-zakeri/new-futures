"""Capital-at-risk for real Ourbit closed trades. Read-only; never touches STORE.paper.

Historical point-in-time equity does not exist on the real Ourbit API (confirmed via
investigation — only current balance is retrievable). `backsolve_equity_series` derives a
per-trade equity approximation by walking real net P&L backwards from the real current
balance, which is materially better for older trades than reusing today's balance for every
trade, but is still explicitly labeled as derived, never presented as an exact historical figure.

IMPORTANT, discovered while verifying this module against the real account: `quantity` on a
normalized trade (`ourbit_live.normalize_ourbit_history_row`'s `closeVol`/`vol`/`holdVol`) is
the number of exchange CONTRACTS, not underlying units — real Ourbit contracts carry a
per-symbol `contractSize` (e.g. confirmed live: BTC_USDT = 0.0001 BTC/contract). The
pre-existing `riskCash`/`notional` fields on that row do NOT apply this factor and are
overstated by `1/contractSize` for any such symbol (confirmed live: a real BTC_USDT trade's
`notional` field read $366M against an actual ~$36.6k position). This module therefore does
NOT reuse those two pre-existing fields — it recomputes cash-at-risk from the trade's raw
`quantity`/`entryPrice`/`stopDistance` plus a real `contractSize` fetched via the existing
`OurbitClient.contract_detail()` (no new endpoint, no new dependency), falling back to 1.0
(the same assumption those pre-existing fields silently made) only when a size can't be
retrieved for a symbol — never blocking, never fabricating a size.
"""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("ourbit.perf.capital_risk")

BASIS_STOP_LOSS = "stop_loss"
BASIS_FULL_NOTIONAL = "full_notional_upper_bound"
EQUITY_BACKSOLVED = "backsolved_from_current_balance"
EQUITY_UNAVAILABLE = "unavailable"


def backsolve_equity_series(trades: list[dict[str, Any]], equity_now: float | None) -> dict[str, float]:
    """Per-trade equity approximation: walk real net P&L backwards from the real current
    balance. `equity_at_trade[t]` is the balance immediately after `t` closed, so `t` itself
    was risked against this value, not against equity_now. Ignores deposits/withdrawals —
    the same limitation `initialCapitalEstimate` already accepts elsewhere in this package."""
    if equity_now is None:
        return {}
    ordered = sorted(trades, key=lambda t: float(t.get("exitTime") or t.get("entryTime") or 0), reverse=True)
    out: dict[str, float] = {}
    running = float(equity_now)
    for t in ordered:
        tid = str(t.get("id"))
        out[tid] = running
        running -= float(t.get("netPnl") or 0.0)
    return out


async def fetch_contract_sizes(client: Any) -> dict[str, float]:
    """symbol -> real contractSize (underlying units per 1 contract/vol), via the existing
    OurbitClient.contract_detail() — one bulk call covers the whole exchange. Read-only.
    Never raises: a failed fetch just means every symbol falls back to the 1.0 default."""
    try:
        raw = await client.contract_detail()
    except Exception:
        log.debug("contract_detail for contract sizes skipped", exc_info=True)
        return {}
    rows = raw if isinstance(raw, list) else (raw.get("data") if isinstance(raw, dict) else None) or []
    out: dict[str, float] = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        sym = str(r.get("symbol") or "").upper()
        size = r.get("contractSize")
        if sym and size:
            try:
                out[sym] = float(size)
            except (TypeError, ValueError):
                continue
    return out


def capital_at_risk_for_trade(
    trade: dict[str, Any],
    equity_at_trade: float | None,
    *,
    safe_threshold_pct: float,
    contract_size: float = 1.0,
) -> dict[str, Any]:
    """One trade's capitalAtRiskPct + the basis/equity labels that explain exactly how it was
    computed, so a flagged trade is never a black box. Recomputes cash-at-risk from raw
    quantity/entryPrice/stopDistance × contract_size — see module docstring for why the
    pre-existing riskCash/notional fields aren't reused here."""
    if equity_at_trade is None or equity_at_trade <= 0:
        return {
            "capitalAtRiskPct": None,
            "capitalAtRiskCash": None,
            "capitalAtRiskBasis": None,
            "equityBasis": EQUITY_UNAVAILABLE,
            "equityAtTrade": None,
            "flaggedHighRisk": False,
        }

    qty = trade.get("quantity")
    entry = trade.get("entryPrice")
    stop_dist = trade.get("stopDistance")
    qty_units = float(qty) * float(contract_size) if qty is not None else None

    cash: float | None
    basis: str | None
    if qty_units is not None and stop_dist is not None:
        basis = BASIS_STOP_LOSS
        cash = float(stop_dist) * qty_units
    elif qty_units is not None and entry is not None:
        basis = BASIS_FULL_NOTIONAL
        cash = entry * qty_units
    else:
        basis = None
        cash = None

    if cash is None:
        return {
            "capitalAtRiskPct": None,
            "capitalAtRiskCash": None,
            "capitalAtRiskBasis": None,
            "equityBasis": EQUITY_BACKSOLVED,
            "equityAtTrade": round(equity_at_trade, 6),
            "flaggedHighRisk": False,
        }

    pct = (cash / equity_at_trade) * 100.0
    return {
        "capitalAtRiskPct": round(pct, 4),
        "capitalAtRiskCash": round(cash, 6),
        "capitalAtRiskBasis": basis,
        "equityBasis": EQUITY_BACKSOLVED,
        "equityAtTrade": round(equity_at_trade, 6),
        "flaggedHighRisk": pct > safe_threshold_pct,
    }


def _median(xs: list[float]) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    n = len(s)
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2.0


def annotate_capital_at_risk(
    trades: list[dict[str, Any]],
    equity_now: float | None,
    *,
    safe_threshold_pct: float,
    contract_sizes: dict[str, float] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Returns (trades with capital-at-risk fields merged in, aggregate summary). Never
    mutates the input list's dict objects in place — returns new dicts. `contract_sizes` maps
    symbol -> real contractSize (see fetch_contract_sizes); a symbol missing from it defaults
    to 1.0, same assumption the pre-existing riskCash/notional fields silently made."""
    contract_sizes = contract_sizes or {}
    equity_by_trade = backsolve_equity_series(trades, equity_now)
    annotated: list[dict[str, Any]] = []
    for t in trades:
        eq = equity_by_trade.get(str(t.get("id")))
        size = contract_sizes.get(str(t.get("symbol") or "").upper(), 1.0)
        risk = capital_at_risk_for_trade(t, eq, safe_threshold_pct=safe_threshold_pct, contract_size=size)
        merged = {**t, **risk}
        merged["riskPct"] = risk["capitalAtRiskPct"]  # populate the long-reserved field too
        annotated.append(merged)

    pcts = [t["capitalAtRiskPct"] for t in annotated if t["capitalAtRiskPct"] is not None]
    flagged = [t for t in annotated if t["flaggedHighRisk"]]
    summary = {
        "count": len(annotated),
        "withComputedRisk": len(pcts),
        "withStopLoss": sum(1 for t in annotated if t["capitalAtRiskBasis"] == BASIS_STOP_LOSS),
        "fullNotionalFallback": sum(1 for t in annotated if t["capitalAtRiskBasis"] == BASIS_FULL_NOTIONAL),
        "unavailable": sum(1 for t in annotated if t["equityBasis"] == EQUITY_UNAVAILABLE),
        "minPct": round(min(pcts), 4) if pcts else None,
        "medianPct": round(_median(pcts), 4) if pcts else None,
        "maxPct": round(max(pcts), 4) if pcts else None,
        "flaggedCount": len(flagged),
        "flaggedTradeIds": [t.get("id") for t in flagged],
        "safeThresholdPct": safe_threshold_pct,
        "equityNow": equity_now,
    }
    return annotated, summary
