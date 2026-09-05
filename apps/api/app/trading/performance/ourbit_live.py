"""Read-only Ourbit closed-position sync → ClosedTrade shape.

Uses private GET history only. Never places orders (live-boundary intact).
Ourbit contract API is MEXC-family; field names follow that schema with defensive aliases.
"""

from __future__ import annotations

import logging
import time
from typing import Any

log = logging.getLogger("ourbit.perf.live")


def _f(x: Any, default: float | None = None) -> float | None:
    if x is None or x == "":
        return default
    try:
        v = float(x)
        return v if v == v else default
    except (TypeError, ValueError):
        return default


def _ms_to_s(ts: float | None) -> float | None:
    if ts is None:
        return None
    # Ourbit/MEXC timestamps are usually ms
    return ts / 1000.0 if ts > 1e12 else ts


def unwrap_rows(raw: Any) -> list[dict[str, Any]]:
    """Normalize Ourbit private list payloads into a list of dict rows."""
    if raw is None:
        return []
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if not isinstance(raw, dict):
        return []
    for key in ("data", "result", "list", "rows", "records"):
        inner = raw.get(key)
        if isinstance(inner, list):
            return [x for x in inner if isinstance(x, dict)]
        if isinstance(inner, dict):
            for k2 in ("list", "rows", "records", "data"):
                nest = inner.get(k2)
                if isinstance(nest, list):
                    return [x for x in nest if isinstance(x, dict)]
    return []


def normalize_ourbit_history_row(raw: dict[str, Any]) -> dict[str, Any] | None:
    symbol = str(raw.get("symbol") or "").upper()
    if not symbol:
        return None

    # positionType: 1 long, 2 short (MEXC-family). Also accept string sides.
    ptype = raw.get("positionType") or raw.get("holdSide") or raw.get("side")
    direction = "LONG"
    if ptype in (2, "2", "short", "SHORT", "Sell", "sell"):
        direction = "SHORT"
    elif ptype in (1, "1", "long", "LONG", "Buy", "buy"):
        direction = "LONG"

    qty = _f(raw.get("closeVol") or raw.get("vol") or raw.get("holdVol") or raw.get("quantity"), 0.0) or 0.0
    entry = _f(raw.get("openAvgPrice") or raw.get("holdAvgPrice") or raw.get("openPrice") or raw.get("newOpenAvgPrice"))
    exit_px = _f(raw.get("closeAvgPrice") or raw.get("newCloseAvgPrice") or raw.get("closePrice"))
    lev = _f(raw.get("leverage"), 1.0) or 1.0

    fee_raw = _f(raw.get("totalFee") or raw.get("fee"), 0.0) or 0.0
    fees = abs(fee_raw)
    funding = _f(raw.get("holdFee") or raw.get("funding") or raw.get("totalFunding"), 0.0) or 0.0

    # realised is typically net after fees on MEXC-family; closeProfitLoss is gross-ish
    realised = _f(raw.get("realised") or raw.get("realized") or raw.get("realizedPnl") or raw.get("netProfit"))
    close_pl = _f(raw.get("closeProfitLoss") or raw.get("closePnl") or raw.get("pnl"))
    gross = close_pl
    net = realised
    if net is None and gross is not None:
        net = gross - fees - funding
    if gross is None and net is not None:
        gross = net + fees + funding

    opened = _ms_to_s(_f(raw.get("createTime") or raw.get("ctime") or raw.get("openTime")))
    closed_at = _ms_to_s(_f(raw.get("updateTime") or raw.get("utime") or raw.get("closeTime") or raw.get("mtime")))

    duration_s = None
    if opened is not None and closed_at is not None and closed_at >= opened:
        duration_s = closed_at - opened

    # Stop often absent on exchange history — leave null (no invented SL)
    stop = _f(raw.get("stopLoss") or raw.get("slPrice"))
    tp = _f(raw.get("takeProfit") or raw.get("tpPrice"))
    risk_dist = abs(entry - stop) if entry is not None and stop is not None else None
    realized_r = None
    if risk_dist and risk_dist > 1e-12 and entry is not None and exit_px is not None:
        realized_r = (exit_px - entry) / risk_dist if direction == "LONG" else (entry - exit_px) / risk_dist

    win = None
    if net is not None:
        win = net > 0
    elif realized_r is not None:
        win = realized_r > 0

    pid = raw.get("positionId") or raw.get("id") or f"{symbol}_{opened}_{closed_at}"
    state = raw.get("state") or raw.get("positionShowStatus")
    # Skip still-open if API returns them (state 1/2 holding)
    if state in (1, 2, "1", "2", "HOLDING", "OPEN"):
        if qty <= 0 and (_f(raw.get("holdVol"), 0) or 0) > 0:
            return None

    return {
        "id": f"ourbit_{pid}",
        "exchange": "ourbit",
        "account": "live",
        "signalId": None,
        "symbol": symbol,
        "direction": direction,
        "strategy": None,
        "setup": None,
        "sessions": [],
        "entryTime": opened,
        "exitTime": closed_at,
        "entryPrice": entry,
        "exitPrice": exit_px,
        "quantity": qty,
        "leverage": lev,
        "margin": _f(raw.get("im") or raw.get("oim") or raw.get("margin")),
        "stopLoss": stop,
        "takeProfit": tp,
        "stopDistance": risk_dist,
        "plannedRr": None,
        "grossPnl": gross,
        "fees": fees,
        "funding": funding,
        "netPnl": net,
        "realizedR": realized_r,
        "maxFavorableR": None,
        "maxAdverseR": None,
        "mfe": None,
        "mae": None,
        "givebackR": None,
        "exitEfficiency": None,
        "durationSec": duration_s,
        "riskCash": (risk_dist * qty) if risk_dist is not None else None,
        "riskPct": None,
        "exitReason": str(raw.get("positionShowStatus") or "CLOSED"),
        "label": "WIN" if win else ("LOSS" if win is False else "FLAT"),
        "win": win,
        "notional": (qty * entry) if entry is not None else None,
        "profitRatio": _f(raw.get("profitRatio")),
        "rawState": state,
    }


def normalize_ourbit_history(raw: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in unwrap_rows(raw):
        t = normalize_ourbit_history_row(row)
        if t and t.get("netPnl") is not None:
            out.append(t)
        elif t and t.get("exitPrice") is not None and t.get("entryPrice") is not None:
            out.append(t)
    out.sort(key=lambda x: float(x.get("exitTime") or x.get("entryTime") or 0))
    return out


def equity_from_assets(assets_raw: Any) -> float | None:
    rows = unwrap_rows(assets_raw)
    if not rows and isinstance(assets_raw, dict):
        # single asset object
        if assets_raw.get("equity") is not None or assets_raw.get("availableBalance") is not None:
            rows = [assets_raw]
    total = 0.0
    found = False
    for a in rows:
        # USDT-M equity fields vary
        eq = _f(a.get("equity") or a.get("cashBalance") or a.get("availableBalance") or a.get("balance"))
        ccy = str(a.get("currency") or a.get("coin") or a.get("asset") or "USDT").upper()
        if eq is None:
            continue
        if ccy in ("USDT", "USD", "USDC") or len(rows) == 1:
            total += eq
            found = True
    return total if found else None


async def fetch_live_closed_trades(
    client: Any,
    *,
    page_size: int = 100,
    max_pages: int = 5,
    safe_threshold_pct: float | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Paginate history_positions (read-only). Returns (trades, meta)."""
    all_rows: list[dict[str, Any]] = []
    pages = 0
    last_err: str | None = None
    for page in range(1, max_pages + 1):
        try:
            raw = await client.history_positions(page_num=page, page_size=page_size)
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"[:200]
            log.warning("history_positions page=%s failed: %s", page, type(exc).__name__)
            break
        chunk = unwrap_rows(raw)
        pages += 1
        if not chunk:
            break
        all_rows.extend(chunk)
        if len(chunk) < page_size:
            break

    trades = normalize_ourbit_history(all_rows)
    equity = None
    try:
        assets = await client.assets()
        equity = equity_from_assets(assets)
    except Exception as exc:
        log.debug("assets for equity skipped: %s", type(exc).__name__)

    net = sum(float(t.get("netPnl") or 0) for t in trades)
    # Rough starting capital for ROI: equity_now - net from fetched history (incomplete history → LOW confidence)
    initial_est = (equity - net) if equity is not None else None

    from app.config import get_settings
    from app.trading.performance.capital_risk import annotate_capital_at_risk, fetch_contract_sizes

    threshold = safe_threshold_pct if safe_threshold_pct is not None else get_settings().live_capital_at_risk_safe_threshold_pct
    contract_sizes = await fetch_contract_sizes(client)
    trades, capital_at_risk_summary = annotate_capital_at_risk(
        trades, equity, safe_threshold_pct=threshold, contract_sizes=contract_sizes
    )

    meta = {
        "source": "ourbit_live",
        "pagesFetched": pages,
        "rawRows": len(all_rows),
        "closedCount": len(trades),
        "equityNow": equity,
        "initialCapitalEstimate": initial_est,
        "syncedAt": time.time(),
        "fetchError": last_err,
        "note": "Read-only history_positions. Stop/MFE/MAE often unavailable from exchange history. ROI uses equity−Σnet estimate when assets are available.",
        "capitalAtRisk": capital_at_risk_summary,
    }
    return trades, meta


_TRANSFER_OUT_MARKERS = ("out", "withdraw", "to_spot")


async def fetch_deposit_total(client: Any) -> float | None:
    """Real-money alternative to the equity-backsolve heuristic (initialCapitalEstimate above):
    sum of real transfers INTO the futures wallet, via OurbitClient.transfer_record()
    (app/ourbit/rest.py, never used anywhere in this codebase before this).

    UNVERIFIED against a real successful response as of this writing: every live call made
    during development failed with the identical error client.assets() already fails with —
    OurbitHttpError(status=701, body="Require asset read permission!") — confirmed by calling
    both the same way for direct comparison. So the field-name candidates below (`amount`,
    `type`, etc.) are best-effort guesses following this file's own normalize_ourbit_history_row
    multi-candidate-key convention, not confirmed against a real payload. This function is
    defensive-only: it returns None on ANY exception or any response shape it doesn't
    recognize, never raising and never fabricating a number. Re-verify once the Ourbit API
    key's asset-read permission is fixed.
    """
    try:
        raw = await client.transfer_record()
    except Exception:
        log.debug("transfer_record unavailable", exc_info=True)
        return None
    rows = unwrap_rows(raw)
    if not rows:
        return None
    total = 0.0
    seen_any = False
    for r in rows:
        amount = r.get("amount") or r.get("quantity") or r.get("num") or r.get("value")
        amount_f = _f(amount)
        if amount_f is None:
            continue
        kind = str(r.get("type") or r.get("transferType") or r.get("state") or "").lower()
        if kind and any(marker in kind for marker in _TRANSFER_OUT_MARKERS):
            continue
        total += abs(amount_f)
        seen_any = True
    if not seen_any:
        return None
    return round(total, 6)


def live_data_quality(trades: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    n = len(trades)
    missing_stop = sum(1 for t in trades if t.get("stopLoss") is None)
    missing_r = sum(1 for t in trades if t.get("realizedR") is None)
    missing_pnl = sum(1 for t in trades if t.get("netPnl") is None)
    conf = "MEDIUM" if n >= 10 and missing_pnl == 0 else "LOW" if n > 0 else "NONE"
    if meta.get("fetchError") and n == 0:
        conf = "NONE"
    if missing_stop == n and n > 0:
        conf = "LOW" if conf != "NONE" else conf
    return {
        "source": "ourbit_live",
        "closedCount": n,
        "openCount": None,
        "missingExitPrice": sum(1 for t in trades if t.get("exitPrice") is None),
        "missingStop": missing_stop,
        "missingRealizedR": missing_r,
        "missingNetPnl": missing_pnl,
        "completeness": ((n - missing_pnl) / n) if n else 0.0,
        "confidence": conf,
        "lastBookUpdate": meta.get("syncedAt"),
        "pagesFetched": meta.get("pagesFetched"),
        "equityNow": meta.get("equityNow"),
        "fetchError": meta.get("fetchError"),
        "note": meta.get("note"),
    }
