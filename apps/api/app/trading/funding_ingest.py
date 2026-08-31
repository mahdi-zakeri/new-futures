"""Prefetch Ourbit funding-rate history into STORE. Simulation only; no order writes."""

from __future__ import annotations

from typing import Any

from app.trading.backtest_sim import apply_funding_history, normalize_funding_rows


async def pull_funding_history(client: Any, symbol: str, *, pages: int = 8, page_size: int = 100) -> list[dict[str, Any]]:
    """Paginate public funding_history. Caller must wrap online_scope."""
    merged: list[dict[str, Any]] = []
    sym = str(symbol or "").upper()
    for page in range(1, max(1, int(pages)) + 1):
        raw = await client.funding_history(sym, page_num=page, page_size=min(int(page_size), 100))
        chunk = normalize_funding_rows(raw)
        if not chunk:
            break
        merged.extend(chunk)
        if len(chunk) < min(int(page_size), 100) // 2:
            break
    return merged


async def ensure_funding_history(
    store: Any,
    client: Any,
    symbol: str,
    *,
    pages: int = 8,
) -> list[dict[str, Any]]:
    """Return cached rows, or pull once and cache. Never called from the bar loop."""
    sym = str(symbol or "").upper()
    cached = list((getattr(store, "funding_history", None) or {}).get(sym) or [])
    if cached:
        return cached
    pulled = await pull_funding_history(client, sym, pages=pages)
    return apply_funding_history(store, sym, pulled)
