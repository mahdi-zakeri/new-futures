"""Glue: STORE klines + intel -> features -> strategies -> signals. Isolated per symbol."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

from app.analytics.engine import Klines
from app.observability import metrics as M
from app.trading.features import OURBIT_TO_TF, TF_MAP, compute_features
from app.trading.intelligence import get_provider
from app.trading.lifecycle import CREATED, LIVE_UI, apply_signal, market_event
from app.trading.lifecycle_policy import LifecyclePolicy
from app.trading.mtf import analyze_timeframes
from app.trading.regime import ema_trend, primary_regime, regime_tags
from app.trading.risk import RiskConfig
from app.trading.sessions import active_sessions, session_state
from app.trading.signals import build_signal, merge_signals
from app.trading.strategies import evaluate_all

log = logging.getLogger("ourbit.trading")


def klines_map(raw: dict[str, dict[str, Any]]) -> dict[str, Klines]:
    out: dict[str, Klines] = {}
    for iv, payload in (raw or {}).items():
        try:
            out[iv] = payload if isinstance(payload, Klines) else Klines.from_api(iv, payload)
        except Exception:
            log.debug("skip kline parse %s", iv)
    return out


def _num(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def build_snapshot(
    symbol: str,
    klines: dict[str, Klines],
    intel: dict[str, Any] | None,
    depth: dict[str, Any] | None,
    ts_ms: int,
    entry_tf: str = "15m",
    *,
    deals: list[dict[str, Any]] | None = None,
    oi_prev: float | None = None,
) -> dict[str, Any] | None:
    ourbit = TF_MAP.get(entry_tf, entry_tf)
    kl = klines.get(ourbit) or klines.get("Min15") or klines.get("Min60")
    if not kl or len(kl.close) < 25:
        return None
    tf = OURBIT_TO_TF.get(kl.interval, entry_tf)
    funding = float((intel or {}).get("fundingRate") or 0)
    now_dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
    feat = compute_features(symbol, tf, kl, ts_ms, funding=funding, depth=depth)
    mtf = analyze_timeframes(symbol, klines, ts_ms, funding=funding, depth=depth)
    tags = regime_tags(feat["values"], (intel or {}).get("tags"))
    scores = (intel or {}).get("scores") or {}
    liq = float(scores.get("liquidity") or 50)
    sessions = active_sessions(now_dt)
    activity = None
    try:
        from app.trading.activity.score import score_timeframe
        from app.trading.mtf import slice_completed

        closed = slice_completed({kl.interval: kl}, ts_ms).get(kl.interval) or kl
        activity = score_timeframe(symbol, tf, closed, ts_ms, depth=depth)
    except Exception:
        log.debug("activity snapshot skip")
    news = None
    try:
        from app.news.context import snapshot_news
        from app.storage.memory import STORE

        news = snapshot_news(STORE, symbol, as_of_ts=ts_ms / 1000.0)
    except Exception:
        log.debug("news snapshot skip")
    flow = None
    try:
        from app.trading.flow.score import score_flow
        from app.trading.mtf import slice_completed

        closed = slice_completed({kl.interval: kl}, ts_ms).get(kl.interval) or kl
        tkr = intel or {}
        flow = score_flow(
            symbol,
            tf,
            closed,
            ts_ms,
            depth=depth,
            deals=deals,
            oi=_num(tkr.get("openInterest") if tkr.get("openInterest") is not None else tkr.get("holdVol")),
            oi_prev=oi_prev,
            funding=_num(tkr.get("fundingRate")),
            activity_score=(activity or {}).get("activityScore") if isinstance(activity, dict) else None,
            mtf_alignment=(mtf or {}).get("alignmentScore"),
        )
    except Exception:
        log.debug("flow snapshot skip")
    return {
        **feat,
        "mtf": mtf,
        "regimeTags": tags,
        "primaryRegime": primary_regime(tags),
        "sessions": sessions,
        "liquidityScore": liq,
        "intel": intel,
        "now": now_dt,
        "activity": activity,
        "news": news,
        "flow": flow,
        "scores": {
            "volatility": scores.get("volatility"),
            "volume": scores.get("volume"),
            "momentum": scores.get("momentum"),
            "trend": scores.get("trend"),
            "liquidity": liq,
            "orderflow": scores.get("orderFlow"),
            "funding": scores.get("funding"),
            "timeframe_alignment": mtf.get("alignmentScore"),
            "session": 70.0 if sessions else 40.0,
        },
    }


BTC_SYMBOL = "BTC_USDT"


def btc_context(store: Any, entry_tf: str = "15m") -> dict[str, Any] | None:
    """Reference-asset context for alt signals. None when BTC klines are not loaded yet."""
    kl = klines_map((getattr(store, "klines", None) or {}).get(BTC_SYMBOL) or {})
    k = kl.get(TF_MAP.get(entry_tf, "Min15")) or kl.get("Min15") or kl.get("Min60")
    if not k or len(k.close) < 25:
        return None
    ts_ms = k.time[-1] if k.time else int(time.time() * 1000)
    v = compute_features(BTC_SYMBOL, OURBIT_TO_TF.get(k.interval, entry_tf), k, ts_ms)["values"]
    return {
        "symbol": BTC_SYMBOL,
        "timeframe": OURBIT_TO_TF.get(k.interval, entry_tf),
        "trend": ema_trend(v),
        "volatilityClass": v.get("volatility_class"),
        "RSI": v.get("RSI"),
    }


def evaluate_symbol(
    symbol: str,
    klines: dict[str, Klines],
    intel: dict[str, Any] | None,
    depth: dict[str, Any] | None,
    *,
    risk: RiskConfig,
    portfolio: dict[str, Any],
    existing: list[dict[str, Any]],
    data_age_s: float | None,
    extra_strategies: list[dict[str, Any]] | None = None,
    btc: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ts_ms = int(time.time() * 1000)
    from app.storage.memory import STORE

    snap = build_snapshot(
        symbol,
        klines,
        intel,
        depth,
        ts_ms,
        deals=STORE.deals.get(symbol),
        oi_prev=_num(STORE.flow_oi_prev.get(symbol)),
    )
    if not snap:
        return []
    if btc and btc.get("symbol") != symbol:
        snap["btc"] = btc
    provider = get_provider()
    snap["analysis"] = provider.analyze_market(snap)
    out: list[dict[str, Any]] = []
    for row in evaluate_all(snap, extra_strategies):
        sig = build_signal(
            snap=snap,
            eval_row=row,
            cfg=risk,
            portfolio=portfolio,
            existing=existing,
            data_age_s=data_age_s,
        )
        sig["explanation"] = provider.explain(snap, sig)
        if sig.get("status") == CREATED:
            v = snap.get("values") or {}
            last = float(v.get("close") or sig.get("entry") or 0)
            apply_signal(
                sig,
                market_event(
                    kind="candle",
                    last=last,
                    high=float(v.get("high") or last),
                    low=float(v.get("low") or last),
                    ts=float(sig.get("createdAt") or time.time()),
                    data_age_s=data_age_s,
                    event_id=f"create:{sig.get('id')}",
                ),
                snap,
                LifecyclePolicy(),
            )
        out.append(sig)
    return out


def evaluate_universe(store: Any, risk: RiskConfig | None = None, top_n: int = 40) -> list[dict[str, Any]]:
    from app.observability.metrics import LAST_EVENT_TS

    risk = risk or RiskConfig()
    now = time.time()
    age = (now - LAST_EVENT_TS) if LAST_EVENT_TS else None
    intel_rows = list(store.intel[:top_n])
    new_signals: list[dict[str, Any]] = []
    btc = btc_context(store)
    t0 = time.perf_counter()
    for row in intel_rows:
        sym = row.get("symbol")
        if not sym:
            continue
        try:
            kl = klines_map(store.klines.get(sym) or {})
            sigs = evaluate_symbol(
                sym,
                kl,
                row,
                store.depths.get(sym),
                risk=risk,
                portfolio=store.paper,
                existing=store.signals,
                data_age_s=age,
                extra_strategies=store.custom_strategies,
                btc=btc,
            )
            new_signals.extend(sigs)
        except Exception:
            log.exception("strategy eval failed symbol=%s", sym)
    M.signal_generation_latency.observe(time.perf_counter() - t0)
    for s in new_signals:
        if s.get("status") in LIVE_UI and s.get("status") != "CANDIDATE":
            M.signals_generated.labels(s.get("strategyId") or "x").inc()
        if s.get("status") == "INVALIDATED":
            M.signals_invalidated.inc()
    store.signals = merge_signals(store.signals, new_signals)
    try:
        from app.ai.runtime import on_new_signals

        on_new_signals(new_signals)
    except Exception:
        log.debug("ai signal enqueue skipped")
    return new_signals


def _amount24_usdt(row: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        raw = row.get(key)
        if raw is None or raw == "":
            continue
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None
    return None


def overview(store: Any) -> dict[str, Any]:
    st = session_state()
    active = [s for s in store.signals if s.get("status") in LIVE_UI and s.get("status") != "CANDIDATE"]
    tickers = store.tickers or {}
    intel_amt = {
        str(row.get("symbol")): _amount24_usdt(row, "amount24h") or 0.0
        for row in (store.intel or [])
        if row.get("symbol")
    }
    # Prefer raw ticker amount24 (worker ingest). On the API process, hydrate only
    # stubs tickers as {symbol} and keeps the same notional on intel as amount24h.
    total = 0.0
    for t in tickers.values():
        amt = _amount24_usdt(t, "amount24")
        if amt is None:
            amt = intel_amt.get(str(t.get("symbol") or ""), 0.0)
        total += amt
    if not tickers:
        total = sum(intel_amt.values())
    ticker_count = len(tickers) if tickers else len(intel_amt)
    return {
        "session": {
            "active": list(st.active),
            "overlap": st.overlap,
            "next": st.next_session,
            "countdownSeconds": st.seconds_to_next,
        },
        "signalsActive": len(active),
        "paperEquity": store.paper.get("equity"),
        "paperDrawdown": store.paper.get("drawdown"),
        "provider": get_provider().name,
        "totalVolume24hUsdt": total,
        "tickerCount": ticker_count,
    }
