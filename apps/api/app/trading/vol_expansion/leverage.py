"""Per-symbol leverage-tier classification. Analysis priority, not admission/data-cost."""

from __future__ import annotations

import logging
import math
import time
from collections import Counter
from typing import Any

from app.config import Settings

log = logging.getLogger("ourbit.vol_expansion")

TIER_UNKNOWN = "UNKNOWN"
TIER_ORDER = ("CORE", "MAJOR", "STANDARD", "HIGH_RISK", "SPECULATIVE")

# Tunable defaults — pending calibration against observed maxLeverage distribution.
DEFAULT_TIER_MIN_MAX_LEVERAGE: dict[str, float] = {
    "CORE": 75.0,
    "MAJOR": 40.0,
    "STANDARD": 20.0,
    "HIGH_RISK": 10.0,
    "SPECULATIVE": 0.0,
}
DEFAULT_MIN_RELEVANT_RANGE_PCT: dict[str, float] = {
    "CORE": 0.30,
    "MAJOR": 0.50,
    "STANDARD": 0.75,
    "HIGH_RISK": 1.00,
    "SPECULATIVE": 1.50,
}

# Timeframe-aware proposal (informational only — not wired into any gate/filter). Only the
# STANDARD/LONG (2.0) and ULTRA/LONG (1.0) cells are confirmed product-owner anchors; every
# other cell is a placeholder pending human review — see docs/market/volatility-expansion.md.
# ULTRA does not exist in DEFAULT_TIER_MIN_MAX_LEVERAGE/DEFAULT_MIN_RELEVANT_RANGE_PCT above
# (both stay unchanged for backward compatibility); it exists only in this bucketed table,
# keyed by real observed maxLeverage break points (10/20/25/50/75/100/125/200/300/500 — see
# leverage_universe_summary() run against the live contract list, 731 contracts, 2026-08-30).
TIER_ORDER_WITH_ULTRA = ("ULTRA", "CORE", "MAJOR", "STANDARD", "HIGH_RISK", "SPECULATIVE")
ULTRA_MIN_MAX_LEVERAGE = 200.0

DEFAULT_MIN_RELEVANT_RANGE_PCT_BY_BUCKET: dict[str, dict[str, float]] = {
    "ULTRA": {"SHORT": 0.5, "LONG": 1.0},  # LONG confirmed anchor
    "CORE": {"SHORT": 0.6, "LONG": 1.3},  # pending review, interpolated
    "MAJOR": {"SHORT": 0.8, "LONG": 1.6},  # pending review, interpolated
    "STANDARD": {"SHORT": 1.0, "LONG": 2.0},  # LONG confirmed anchor
    "HIGH_RISK": {"SHORT": 1.3, "LONG": 2.6},  # pending review, extrapolated
    "SPECULATIVE": {"SHORT": 1.8, "LONG": 3.6},  # pending review, extrapolated
}


def parse_kv_table(spec: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for part in (spec or "").split(","):
        if ":" not in part:
            continue
        key, raw = part.split(":", 1)
        name = key.strip()
        if not name:
            continue
        try:
            out[name] = float(raw.strip())
        except (TypeError, ValueError):
            continue
    return out


def _finite_num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(n):
        return None
    return n


def classify_leverage_tier(
    max_leverage: float | None,
    *,
    thresholds: dict[str, float] | None = None,
) -> str:
    """Map maxLeverage to a tier. Missing/non-finite → UNKNOWN (gate disabled)."""
    n = _finite_num(max_leverage)
    if n is None:
        return TIER_UNKNOWN
    table = thresholds or DEFAULT_TIER_MIN_MAX_LEVERAGE
    ranked = sorted(
        ((name, float(lo)) for name, lo in table.items() if name in TIER_ORDER),
        key=lambda kv: kv[1],
        reverse=True,
    )
    for name, lo in ranked:
        if n >= lo:
            return name
    return "SPECULATIVE"


def min_relevant_range_pct(
    tier: str,
    *,
    table: dict[str, float] | None = None,
) -> float | None:
    if not tier or tier == TIER_UNKNOWN:
        return None
    lookup = table or DEFAULT_MIN_RELEVANT_RANGE_PCT
    v = lookup.get(tier)
    return float(v) if v is not None else None


def bucketed_tier(max_leverage: float | None, tier: str) -> str:
    """Same as `tier` but splits CORE into ULTRA when maxLeverage >= 200 (proposed, pending
    review — see DEFAULT_MIN_RELEVANT_RANGE_PCT_BY_BUCKET). Does not affect `tier` itself."""
    n = _finite_num(max_leverage)
    if tier == "CORE" and n is not None and n >= ULTRA_MIN_MAX_LEVERAGE:
        return "ULTRA"
    return tier


def min_relevant_range_pct_by_bucket(
    tier: str,
    *,
    table: dict[str, dict[str, float]] | None = None,
) -> dict[str, float] | None:
    """Timeframe-aware floor (SHORT <=1h / LONG >1h), informational only — proposed table,
    pending review (see module docstring above DEFAULT_MIN_RELEVANT_RANGE_PCT_BY_BUCKET)."""
    if not tier or tier == TIER_UNKNOWN:
        return None
    lookup = table or DEFAULT_MIN_RELEVANT_RANGE_PCT_BY_BUCKET
    row = lookup.get(tier)
    return dict(row) if row else None


def leverage_meta_for(
    store: Any,
    symbol: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    row = (getattr(store, "contracts", None) or {}).get(symbol) or {}
    max_lev = _finite_num(row.get("maxLeverage"))
    min_lev = _finite_num(row.get("minLeverage"))
    stored_tier = row.get("leverageTier")
    thresholds = None
    range_table = None
    if settings is not None:
        thresholds = parse_kv_table(settings.vol_expansion_leverage_tier_table) or None
        range_table = parse_kv_table(settings.vol_expansion_min_relevant_range_pct) or None
    tier = stored_tier if stored_tier in (*TIER_ORDER, TIER_UNKNOWN) else classify_leverage_tier(max_lev, thresholds=thresholds)
    if max_lev is None and not row:
        tier = TIER_UNKNOWN
    floor = min_relevant_range_pct(str(tier), table=range_table)
    b_tier = bucketed_tier(max_lev, str(tier))
    return {
        "minLeverage": min_lev,
        "maxLeverage": max_lev,
        "leverageTier": tier,
        "minRelevantRangePct": floor,
        "minRelevantRangePctByBucket": min_relevant_range_pct_by_bucket(b_tier),
        "leverageUpdatedAt": row.get("updatedAt"),
    }


def _as_contract_rows(raw: Any) -> list[dict[str, Any]]:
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


def apply_contract_leverage(
    store: Any,
    raw: Any,
    *,
    settings: Settings | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    """Merge leverage fields into STORE.contracts. Does not wipe prior rows on empty payload."""
    rows = _as_contract_rows(raw)
    if not hasattr(store, "contracts") or store.contracts is None:
        store.contracts = {}
    ts = now if now is not None else time.time()
    thresholds = parse_kv_table(settings.vol_expansion_leverage_tier_table) if settings else DEFAULT_TIER_MIN_MAX_LEVERAGE
    range_table = parse_kv_table(settings.vol_expansion_min_relevant_range_pct) if settings else DEFAULT_MIN_RELEVANT_RANGE_PCT
    if not thresholds:
        thresholds = DEFAULT_TIER_MIN_MAX_LEVERAGE
    if not range_table:
        range_table = DEFAULT_MIN_RELEVANT_RANGE_PCT

    updated = 0
    for item in rows:
        sym = str(item.get("symbol") or "").upper()
        if not sym:
            continue
        max_lev = _finite_num(item.get("maxLeverage") if item.get("maxLeverage") is not None else item.get("max_leverage"))
        min_lev = _finite_num(item.get("minLeverage") if item.get("minLeverage") is not None else item.get("min_leverage"))
        tier = classify_leverage_tier(max_lev, thresholds=thresholds)
        prev = store.contracts.get(sym) or {}
        store.contracts[sym] = {
            **prev,
            "symbol": sym,
            "minLeverage": min_lev,
            "maxLeverage": max_lev,
            "leverageTier": tier,
            "minRelevantRangePct": min_relevant_range_pct(tier, table=range_table),
            "updatedAt": ts,
        }
        updated += 1

    summary = leverage_universe_summary(store)
    log.info(
        "leverage ingest updated=%s universe=%s tiers=%s max_leverage_histogram=%s",
        updated,
        summary["universe"],
        summary["tiers"],
        summary["maxLeverageHistogram"],
    )
    return {"updated": updated, **summary}


def leverage_universe_summary(store: Any) -> dict[str, Any]:
    contracts = getattr(store, "contracts", None) or {}
    tiers: Counter[str] = Counter()
    hist: Counter[str] = Counter()
    for row in contracts.values():
        tier = str(row.get("leverageTier") or TIER_UNKNOWN)
        tiers[tier] += 1
        mx = _finite_num(row.get("maxLeverage"))
        if mx is None:
            hist["missing"] += 1
        elif mx >= 75:
            hist[">=75"] += 1
        elif mx >= 40:
            hist["40-74"] += 1
        elif mx >= 20:
            hist["20-39"] += 1
        elif mx >= 10:
            hist["10-19"] += 1
        else:
            hist["<10"] += 1
    return {
        "universe": len(contracts),
        "tiers": dict(tiers),
        "maxLeverageHistogram": dict(hist),
    }


def list_leverage_catalog(store: Any, *, tier: str | None = None) -> list[dict[str, Any]]:
    """Directory of contract max-leverage categories. Analysis metadata, not a signal."""
    rank = {name: i for i, name in enumerate((*TIER_ORDER, TIER_UNKNOWN))}
    want = str(tier).upper() if tier else None
    if want == "ALL":
        want = None
    items: list[dict[str, Any]] = []
    for row in (getattr(store, "contracts", None) or {}).values():
        if not isinstance(row, dict):
            continue
        sym = str(row.get("symbol") or "").upper()
        if not sym:
            continue
        t = str(row.get("leverageTier") or TIER_UNKNOWN)
        if want and t != want:
            continue
        items.append(
            {
                "symbol": sym,
                "leverageTier": t,
                "maxLeverage": _finite_num(row.get("maxLeverage")),
            }
        )
    items.sort(key=lambda r: (rank.get(str(r["leverageTier"]), 99), str(r["symbol"])))
    return items
