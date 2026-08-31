"""Volatility expansion state-transition events."""

from __future__ import annotations

from typing import Any


def events_from_store(store: Any, *, symbol: str | None = None, limit: int = 80) -> list[dict[str, Any]]:
    rows = list(getattr(store, "vol_exp_events", None) or [])
    if symbol:
        su = symbol.upper()
        rows = [r for r in rows if str(r.get("symbol") or "").upper() == su]
    return rows[:limit]


def store_events(store: Any, events: list[dict[str, Any]]) -> None:
    if not events:
        return
    cur = list(getattr(store, "vol_exp_events", None) or [])
    store.vol_exp_events = (events + cur)[:500]
