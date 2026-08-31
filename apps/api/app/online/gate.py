"""Authorize the current online_scope (or explicit args) before any HTTP/WS call."""

from __future__ import annotations

from typing import Any

from app.online.exceptions import OnlineDeniedError
from app.online.policy import allow, record_allow, record_deny
from app.online.schema import data_type_for_path
from app.online.scope import current_scope


def _symbol_from_path(path: str | None) -> str | None:
    if not path:
        return None
    parts = path.rstrip("/").split("/")
    if len(parts) >= 2 and parts[-2] in {"kline", "depth", "deals", "index_price", "fair_price", "funding_rate", "open_orders"}:
        sym = parts[-1]
        if sym and "_" in sym:
            return sym.upper()
    return None


def authorize(*, path: str | None = None, symbol: str | None = None, timeframe: str | None = None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    scope = dict(current_scope() or {})
    if extra:
        scope.update({k: v for k, v in extra.items() if v is not None})
    feature = str(scope.get("feature") or "")
    source = str(scope.get("source") or "ourbit")
    data_type = str(scope.get("data_type") or (data_type_for_path(path) if path else "") or "meta")
    sym = symbol or scope.get("symbol") or _symbol_from_path(path)
    tf = timeframe or scope.get("timeframe")
    refresh = str(scope.get("refresh") or "interval")
    try:
        return allow(
            feature=feature,
            source=source,
            data_type=data_type,
            symbol=str(sym).upper() if sym else None,
            timeframe=str(tf) if tf else None,
            refresh=refresh,
            path=path,
        )
    except OnlineDeniedError as exc:
        record_deny(exc.code, feature)
        raise


def note_response(decision: dict[str, Any], nbytes: int) -> None:
    record_allow(
        feature=str(decision.get("feature") or ""),
        source=str(decision.get("source") or "ourbit"),
        data_type=str(decision.get("dataType") or "meta"),
        symbol=decision.get("symbol"),
        timeframe=decision.get("timeframe"),
        nbytes=nbytes,
    )
