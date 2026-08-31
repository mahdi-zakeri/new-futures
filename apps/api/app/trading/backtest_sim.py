"""Deterministic fill, fee, funding, liquidation, and sizing helpers for backtests.

No I/O. No LLM. Simulation only — never places exchange orders.
"""

from __future__ import annotations

import math
from typing import Any

from app.trading.mtf import to_ms

ASSUMPTIONS_VERSION = 2
ASSUMPTIONS_VERSION_LEGACY = 1

# Ourbit VIP 0 (base / non-VIP) USDT-M futures. VIP discounts out of scope.
DEFAULT_MAKER_FEE = 0.0002
DEFAULT_TAKER_FEE = 0.0005
# 8 bps: conservative liquid-perp haircut (typical BTC book 1–3 bps; many alts 5–15).
DEFAULT_SLIPPAGE = 0.0008
DEFAULT_LEVERAGE = 10.0
DEFAULT_MAINTENANCE_MARGIN = 0.005
FUNDING_INTERVAL_MS = 8 * 3600 * 1000
UTC_FUNDING_HOURS = (0, 8, 16)


def resolve_fee_rates(
    *,
    fee: float | None = None,
    maker_fee: float | None = None,
    taker_fee: float | None = None,
) -> tuple[float, float]:
    """Legacy `fee` forces both sides. Otherwise VIP-0 maker/taker defaults."""
    if maker_fee is not None or taker_fee is not None:
        maker = DEFAULT_MAKER_FEE if maker_fee is None else float(maker_fee)
        taker = DEFAULT_TAKER_FEE if taker_fee is None else float(taker_fee)
        return maker, taker
    if fee is not None:
        f = float(fee)
        return f, f
    return DEFAULT_MAKER_FEE, DEFAULT_TAKER_FEE


def slip_fill(side: str, px: float, slippage: float, *, opening: bool) -> float:
    """Adverse haircut: buy higher, sell lower."""
    s = abs(float(slippage))
    if opening:
        return px * (1.0 + s) if side == "LONG" else px * (1.0 - s)
    return px * (1.0 - s) if side == "LONG" else px * (1.0 + s)


def fee_on_notional(notional: float, *, maker: bool, maker_fee: float, taker_fee: float) -> float:
    rate = maker_fee if maker else taker_fee
    return abs(float(notional)) * abs(float(rate))


def funding_cashflow(side: str, notional: float, rate: float) -> float:
    """Cash delta for the account. Positive funding rate: longs pay shorts."""
    n = abs(float(notional))
    r = float(rate)
    if side == "LONG":
        return -n * r
    return n * r


def liquidation_price(side: str, entry: float, leverage: float, mm: float) -> float:
    """Isolated approx: remaining margin after mm on notional is wiped."""
    lev = max(float(leverage), 1.0)
    m = max(float(mm), 0.0)
    buffer = (1.0 / lev) - m
    if side == "LONG":
        return max(entry * (1.0 - buffer), 0.0)
    return entry * (1.0 + buffer)


def bar_hits_liquidation(side: str, high: float, low: float, liq: float) -> bool:
    if side == "LONG":
        return low <= liq
    return high >= liq


def isolated_margin(notional: float, leverage: float) -> float:
    return abs(float(notional)) / max(float(leverage), 1.0)


def floor_cash(cash: float) -> float:
    return max(0.0, float(cash))


def allocatable_notional(
    equity: float,
    reserved_notional: float,
    *,
    max_total_exposure: float,
    max_symbol_exposure: float,
) -> float:
    """Shared capital cap for one or more legs. Never allocate more than exposure limits."""
    eq = max(float(equity), 0.0)
    reserved = max(float(reserved_notional), 0.0)
    cap_total = max(0.0, eq * float(max_total_exposure) - reserved)
    cap_symbol = max(0.0, eq * float(max_symbol_exposure))
    return min(cap_total, cap_symbol)


def quantize_qty(qty: float, price: float, spec: dict[str, Any] | None = None) -> float:
    """Lot/tick/min-notional. Missing spec → 6 decimal floor (legacy)."""
    q = float(qty)
    if q <= 0 or price <= 0:
        return 0.0
    spec = spec or {}
    unit = _finite(spec.get("volUnit"))
    scale = spec.get("volScale")
    if unit and unit > 0:
        q = math.floor(q / unit + 1e-12) * unit
    elif scale is not None:
        try:
            digits = int(scale)
        except (TypeError, ValueError):
            digits = 6
        digits = max(0, min(digits, 12))
        m = 10**digits
        q = math.floor(q * m + 1e-12) / m
    else:
        q = math.floor(q * 1e6 + 1e-12) / 1e6
    min_vol = _finite(spec.get("minVol")) or 0.0
    if min_vol > 0 and q + 1e-12 < min_vol:
        return 0.0
    csize = _finite(spec.get("contractSize")) or 1.0
    notional = q * float(price) * csize
    min_notional = _finite(spec.get("minNotional")) or 0.0
    if min_notional > 0 and notional + 1e-12 < min_notional:
        return 0.0
    return q


def _finite(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(n):
        return None
    return n


def listing_ms(spec: dict[str, Any] | None) -> int | None:
    if not spec:
        return None
    raw = spec.get("createTime") or spec.get("listingTime") or spec.get("onlineTime")
    n = _finite(raw)
    if n is None or n <= 0:
        return None
    return to_ms(n)


def gap_before_bar(prev_ts: Any, ts: Any, bar_ms: int, *, factor: float = 1.5) -> bool:
    if bar_ms <= 0:
        return False
    dt = to_ms(ts) - to_ms(prev_ts)
    return dt > factor * bar_ms


def normalize_funding_rows(raw: Any) -> list[dict[str, Any]]:
    rows: list[Any] = []
    if raw is None:
        return []
    if isinstance(raw, list):
        rows = raw
    elif isinstance(raw, dict):
        inner = raw.get("resultList") or raw.get("list") or raw.get("records") or raw.get("data")
        if isinstance(inner, list):
            rows = inner
        elif isinstance(inner, dict):
            nested = inner.get("resultList") or inner.get("list") or inner.get("records") or []
            rows = nested if isinstance(nested, list) else []
        elif raw.get("fundingRate") is not None or raw.get("settleTime") is not None:
            rows = [raw]
    out: list[dict[str, Any]] = []
    seen: set[int] = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        rate = _finite(item.get("fundingRate") if item.get("fundingRate") is not None else item.get("funding_rate"))
        settle = _finite(item.get("settleTime") if item.get("settleTime") is not None else item.get("settle_time"))
        if rate is None or settle is None:
            continue
        ts = to_ms(settle)
        if ts in seen:
            continue
        seen.add(ts)
        cycle = _finite(item.get("collectCycle") if item.get("collectCycle") is not None else item.get("collect_cycle"))
        out.append({"settleTime": ts, "fundingRate": rate, "collectCycle": cycle})
    out.sort(key=lambda r: int(r["settleTime"]))
    return out


def collect_cycle_ms(row: dict[str, Any] | None) -> int:
    if not row:
        return FUNDING_INTERVAL_MS
    c = _finite(row.get("collectCycle"))
    if c is None or c <= 0:
        return FUNDING_INTERVAL_MS
    if c <= 48:
        return int(c * 3600 * 1000)
    if c <= 1440:
        return int(c * 60 * 1000)
    return int(c)


def funding_events_in_window(
    history: list[dict[str, Any]],
    start_ms: int,
    end_ms: int,
) -> list[dict[str, Any]]:
    """Settlements with start_ms < settleTime <= end_ms."""
    out: list[dict[str, Any]] = []
    for row in history or []:
        ts = int(row.get("settleTime") or 0)
        if start_ms < ts <= end_ms:
            out.append(row)
    return out


def synthetic_funding_settlements(start_ms: int, end_ms: int, rate: float) -> list[dict[str, Any]]:
    """UTC 00/08/16 boundaries when no history is cached. Rate 0 → empty."""
    if not rate or end_ms <= start_ms:
        return []
    # Align to previous 8h UTC boundary at or before start.
    step = FUNDING_INTERVAL_MS
    t = (start_ms // step) * step
    if t <= start_ms:
        t += step
    out: list[dict[str, Any]] = []
    while t <= end_ms:
        out.append({"settleTime": t, "fundingRate": float(rate), "collectCycle": 8})
        t += step
    return out


def apply_funding_history(store: Any, symbol: str, raw: Any, *, cap: int = 2000) -> list[dict[str, Any]]:
    """Merge normalized history into STORE.funding_history[symbol]."""
    if not hasattr(store, "funding_history") or store.funding_history is None:
        store.funding_history = {}
    sym = str(symbol or "").upper()
    incoming = normalize_funding_rows(raw)
    prev = list(store.funding_history.get(sym) or [])
    merged = normalize_funding_rows(prev + incoming)
    if cap > 0:
        merged = merged[-cap:]
    store.funding_history[sym] = merged
    return merged
