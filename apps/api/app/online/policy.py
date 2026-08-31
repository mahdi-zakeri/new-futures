"""Hierarchical online-data policy. Fail closed. Feature enabled does not imply online allowed."""

from __future__ import annotations

import time
from typing import Any

from app.config import Settings, get_settings
from app.online.budget import OnlineBudget
from app.online.exceptions import OnlineDeniedError
from app.online.registry import FEATURES, known_feature
from app.online.schema import DATA_TYPES, data_type_for_path

_BUDGET = OnlineBudget()
_LAST: dict[str, float] = {}
_DENIED: list[dict[str, Any]] = []
_ALLOWED_N = 0


def budget() -> OnlineBudget:
    return _BUDGET


def _csv(raw: str) -> list[str]:
    return [x.strip() for x in (raw or "").split(",") if x.strip()]


def _overlay() -> dict[str, Any]:
    try:
        from app.storage.memory import STORE

        return dict(getattr(STORE, "online_overlay", None) or {})
    except Exception:
        return {}


def effective_settings(settings: Settings | None = None) -> dict[str, Any]:
    s = settings or get_settings()
    ov = _overlay()
    mode = str(ov.get("mode") or s.online_data_mode or "full").lower()
    enabled = s.online_data_enabled if ov.get("enabled") is None else bool(ov.get("enabled"))
    if mode == "offline":
        enabled = False
    features_ov = ov.get("features") if isinstance(ov.get("features"), dict) else {}
    return {
        "enabled": enabled,
        "mode": mode,
        "features_selective": _csv(s.online_data_features) or list(ov.get("selective") or []),
        "sources": [x.lower() for x in (list(ov.get("sources") or []) or _csv(s.online_data_sources) or ["ourbit", "rss", "openrouter"])],
        "types": [x.lower() for x in (list(ov.get("data_types") or []) or _csv(s.online_data_types))],
        "symbol_mode": str(ov.get("symbol_mode") or s.online_data_symbol_mode or "all").lower(),
        "symbols": [x.upper() for x in (_csv(s.online_data_symbols) or list(ov.get("symbols") or []))],
        "timeframes": _csv(s.online_data_timeframes) or list(ov.get("timeframes") or []),
        "min_interval_s": float(ov.get("min_interval_seconds") or s.online_data_min_interval_seconds or 0),
        "hourly_requests": int(s.online_data_hourly_requests or 0),
        "hourly_bytes": int(s.online_data_hourly_bytes or 0),
        "daily_requests": int(s.online_data_daily_requests or 0),
        "daily_bytes": int(s.online_data_daily_bytes or 0),
        "feature_overlay": features_ov,
        "app_env": s.app_env,
    }


def feature_online_enabled(feature: str, cfg: dict[str, Any]) -> bool:
    spec = FEATURES.get(feature) or {}
    ov = (cfg.get("feature_overlay") or {}).get(feature) or {}
    if "online" in ov:
        return bool(ov["online"])
    if "enabled" in ov and "online" not in ov:
        # overlay enabled means feature visibility; online is separate
        pass
    mode = cfg["mode"]
    if mode in ("offline", "cached"):
        return False
    if mode == "selective":
        wanted = set(cfg["features_selective"])
        return feature in wanted
    return bool(spec.get("default_online", False))


def allow(
    *,
    feature: str,
    source: str,
    data_type: str,
    symbol: str | None = None,
    timeframe: str | None = None,
    refresh: str = "interval",
    path: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = effective_settings(settings)
    feat = (feature or "").strip()
    src = (source or "unknown").lower()
    kind = (data_type or (data_type_for_path(path or "") if path else "") or "meta").lower()
    sym = (symbol or "").upper() or None
    tf = timeframe or None

    def deny(code: str, msg: str) -> None:
        row = {
            "ts": time.time(),
            "code": code,
            "message": msg,
            "feature": feat,
            "source": src,
            "dataType": kind,
            "symbol": sym,
            "timeframe": tf,
        }
        _DENIED.insert(0, row)
        del _DENIED[80:]
        raise OnlineDeniedError(code, msg, feature=feat, details=row)

    if not cfg["enabled"] or cfg["mode"] == "offline":
        deny("GLOBAL_OFF", "online data master switch is off")
    if cfg["mode"] == "cached":
        deny("CACHED_MODE", "mode=cached: no live fetches; use STORE/Redis")
    if not feat:
        if cfg["app_env"] == "test":
            return {"allowed": True, "feature": "test_unscoped", "reason": "test"}
        deny("UNSCOPED", "online fetch missing feature scope — refused")
    if not known_feature(feat) and cfg["app_env"] != "test":
        deny("UNKNOWN_FEATURE", f"feature {feat} is not in the online registry")
    if not feature_online_enabled(feat, cfg):
        deny("FEATURE_ONLINE_OFF", f"feature {feat} is not allowed to consume online data")
    fov = (cfg.get("feature_overlay") or {}).get(feat) or {}
    if fov.get("enabled") is False:
        deny("FEATURE_DISABLED", f"feature {feat} is disabled")
    allowed_src = fov.get("sources") or cfg["sources"]
    if src not in {x.lower() for x in allowed_src} and src != "unknown":
        deny("SOURCE", f"source {src} not allowed")
    types = fov.get("data_types") or cfg["types"]
    if types and kind not in {x.lower() for x in types} and kind != "meta":
        deny("DATA_TYPE", f"data type {kind} not allowed for {feat}")
    spec_types = (FEATURES.get(feat) or {}).get("data_types") or []
    if spec_types and kind not in spec_types and kind != "meta" and feat in FEATURES:
        deny("DATA_TYPE", f"feature {feat} does not declare {kind}")
    smode = str(fov.get("symbol_mode") or cfg["symbol_mode"])
    allowed_syms = [str(x).upper() for x in (fov.get("symbols") or cfg["symbols"] or [])]
    if smode == "whitelist" and allowed_syms:
        if not sym:
            deny("SYMBOL", "whitelist requires a symbol (no universe dump)")
        if sym not in allowed_syms:
            deny("SYMBOL", f"{sym} not in whitelist")
    if smode == "blacklist" and sym and sym in allowed_syms:
        deny("SYMBOL", f"{sym} is blacklisted")
    tfs = [str(x) for x in (fov.get("timeframes") or cfg["timeframes"] or [])]
    if tfs and tf and tf not in tfs:
        deny("TIMEFRAME", f"timeframe {tf} not allowed")
    min_iv = float(fov.get("min_interval_seconds") or cfg["min_interval_s"] or 0)
    if min_iv > 0 and refresh not in ("on_demand", "manual"):
        key = f"{feat}:{src}:{kind}:{sym or '*'}:{tf or '*'}"
        last = _LAST.get(key, 0.0)
        now = time.time()
        if now - last < min_iv:
            deny("THROTTLE", f"min interval {min_iv}s not elapsed for {key}")
    hit = _BUDGET.would_exceed(
        hourly_requests=cfg["hourly_requests"],
        hourly_bytes=cfg["hourly_bytes"],
        daily_requests=cfg["daily_requests"],
        daily_bytes=cfg["daily_bytes"],
    )
    if hit:
        _BUDGET.denied_budget += 1
        deny("BUDGET", f"online budget exceeded ({hit})")
    return {
        "allowed": True,
        "feature": feat,
        "source": src,
        "dataType": kind,
        "symbol": sym,
        "timeframe": tf,
        "mode": cfg["mode"],
    }


def record_allow(*, feature: str, source: str, data_type: str, symbol: str | None, timeframe: str | None, nbytes: int) -> None:
    global _ALLOWED_N
    _ALLOWED_N += 1
    _BUDGET.add(requests=1, nbytes=nbytes)
    key = f"{feature}:{source}:{data_type}:{symbol or '*'}:{timeframe or '*'}"
    _LAST[key] = time.time()
    try:
        from app.observability.metrics import online_bytes_total, online_requests_allowed

        online_requests_allowed.labels(feature=feature, source=source, data_type=data_type).inc()
        online_bytes_total.labels(feature=feature).inc(max(0, nbytes))
    except Exception:
        pass


def record_deny(code: str, feature: str) -> None:
    try:
        from app.observability.metrics import online_requests_denied

        online_requests_denied.labels(feature=feature or "none", code=code).inc()
    except Exception:
        pass


def _symbol_admission_snapshot() -> dict[str, Any]:
    s = get_settings()
    from app.storage.memory import STORE

    rows = [
        {"symbol": sym, "tier": st.get("tier"), "reason": st.get("reason")}
        for sym, st in sorted(
            STORE.symbol_admission.items(), key=lambda kv: (-(kv[1].get("tier") or 0), kv[0])
        )
    ]
    return {
        "enabled": s.symbol_admission_gate_enabled,
        "entryUsd": s.symbol_admission_volume_entry_usd,
        "exitUsd": s.symbol_admission_volume_exit_usd,
        "dwellSeconds": s.symbol_admission_dwell_seconds,
        "tier1Count": sum(1 for r in rows if r["tier"] == 1),
        "symbols": rows,
    }


def snapshot() -> dict[str, Any]:
    cfg = effective_settings()
    rows = []
    for fid, spec in FEATURES.items():
        online = feature_online_enabled(fid, cfg)
        ov = (cfg.get("feature_overlay") or {}).get(fid) or {}
        rows.append(
            {
                "id": fid,
                "name": spec.get("name"),
                "featureEnabled": ov.get("enabled", True),
                "onlineAllowed": online and cfg["enabled"],
                "onlineRequired": bool(spec.get("online_required")),
                "sources": spec.get("sources"),
                "dataTypes": spec.get("data_types"),
                "refresh": spec.get("refresh"),
                "note": spec.get("note"),
            }
        )
        consuming = [
            r["id"]
            for r in rows
            if r["onlineAllowed"] and r["id"] not in ("activity", "capital_flow", "research_klines", "vol_expansion")
        ]
    return {
        "enabled": cfg["enabled"],
        "mode": cfg["mode"],
        "symbolMode": cfg["symbol_mode"],
        "symbols": cfg["symbols"],
        "timeframes": cfg["timeframes"],
        "sources": cfg["sources"],
        "dataTypes": cfg["types"] or list(DATA_TYPES),
        "minIntervalSeconds": cfg["min_interval_s"],
        "budget": _BUDGET.snapshot(),
        "allowedCalls": _ALLOWED_N,
        "recentDenied": list(_DENIED[:40]),
        "features": rows,
        "currentlyConsuming": consuming,
        "symbolAdmission": _symbol_admission_snapshot(),
        "note": "Feature enabled does not grant online data. Denied fetches must use cache.",
    }


def restricted_universe(settings: Settings | None = None) -> list[str] | None:
    """Whitelist with names → fetch only those. None → universe dump allowed."""
    cfg = effective_settings(settings)
    if cfg["symbol_mode"] == "whitelist" and cfg["symbols"]:
        return list(cfg["symbols"])
    return None


def filter_symbols(symbols: list[str], settings: Settings | None = None) -> list[str]:
    cfg = effective_settings(settings)
    smode = cfg["symbol_mode"]
    allowed = cfg["symbols"]
    out = [str(s).upper() for s in symbols]
    if smode == "whitelist" and allowed:
        return [s for s in out if s in allowed]
    if smode == "blacklist" and allowed:
        return [s for s in out if s not in allowed]
    return out
