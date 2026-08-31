"""Request-scoped online identity. Fetchers must enter a scope; unscoped production calls are denied."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

_current: ContextVar[dict[str, Any] | None] = ContextVar("online_scope", default=None)


def current_scope() -> dict[str, Any] | None:
    return _current.get()


@contextmanager
def online_scope(
    feature: str,
    *,
    source: str = "ourbit",
    data_type: str | None = None,
    symbol: str | None = None,
    timeframe: str | None = None,
    refresh: str = "interval",
) -> Iterator[dict[str, Any]]:
    req = {
        "feature": feature,
        "source": source,
        "data_type": data_type,
        "symbol": symbol,
        "timeframe": timeframe,
        "refresh": refresh,
    }
    token = _current.set(req)
    try:
        yield req
    finally:
        _current.reset(token)
