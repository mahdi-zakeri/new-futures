"""Contract lot/tick/fee/listing fields merged into STORE.contracts.

Does not classify leverage tiers (that stays in vol_expansion.leverage).
"""

from __future__ import annotations

import math
from typing import Any

SPEC_KEYS = (
    "minVol",
    "maxVol",
    "volUnit",
    "priceUnit",
    "volScale",
    "priceScale",
    "amountScale",
    "takerFeeRate",
    "makerFeeRate",
    "contractSize",
    "createTime",
    "minNotional",
)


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


def _as_rows(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if isinstance(raw, dict):
        if raw.get("symbol"):
            return [raw]
        data = raw.get("data")
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict) and data.get("symbol"):
            return [data]
    return []


def spec_from_contract_row(item: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    aliases = {
        "minVol": ("minVol", "min_vol"),
        "maxVol": ("maxVol", "max_vol"),
        "volUnit": ("volUnit", "vol_unit"),
        "priceUnit": ("priceUnit", "price_unit"),
        "volScale": ("volScale", "vol_scale"),
        "priceScale": ("priceScale", "price_scale"),
        "amountScale": ("amountScale", "amount_scale"),
        "takerFeeRate": ("takerFeeRate", "taker_fee_rate"),
        "makerFeeRate": ("makerFeeRate", "maker_fee_rate"),
        "contractSize": ("contractSize", "contract_size"),
        "createTime": ("createTime", "create_time", "listingTime", "onlineTime"),
        "minNotional": ("minNotional", "min_notional"),
    }
    for key, names in aliases.items():
        for name in names:
            if item.get(name) is None:
                continue
            if key in ("volScale", "priceScale", "amountScale"):
                try:
                    out[key] = int(item[name])
                except (TypeError, ValueError):
                    n = _finite(item[name])
                    if n is not None:
                        out[key] = int(n)
            else:
                n = _finite(item[name])
                if n is not None:
                    out[key] = n
            break
    return out


def merge_contract_specs(store: Any, raw: Any) -> int:
    """Overlay lot/tick/fee/listing onto STORE.contracts without wiping leverage fields."""
    rows = _as_rows(raw)
    if not hasattr(store, "contracts") or store.contracts is None:
        store.contracts = {}
    updated = 0
    for item in rows:
        sym = str(item.get("symbol") or "").upper()
        if not sym:
            continue
        spec = spec_from_contract_row(item)
        if not spec:
            continue
        prev = store.contracts.get(sym) or {}
        store.contracts[sym] = {**prev, "symbol": sym, **spec}
        updated += 1
    return updated


def contract_spec_for(store: Any, symbol: str) -> dict[str, Any]:
    row = (getattr(store, "contracts", None) or {}).get(str(symbol).upper()) or {}
    return {k: row[k] for k in (*SPEC_KEYS, "maxLeverage", "minLeverage") if k in row}
