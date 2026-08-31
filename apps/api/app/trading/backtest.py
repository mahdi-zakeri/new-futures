"""Event-driven backtest using the same feature/strategy/risk functions as live."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from app.analytics.engine import Klines
from app.trading.backtest_sim import (
    ASSUMPTIONS_VERSION,
    DEFAULT_LEVERAGE,
    DEFAULT_MAINTENANCE_MARGIN,
    DEFAULT_SLIPPAGE,
    allocatable_notional,
    bar_hits_liquidation,
    fee_on_notional,
    floor_cash,
    funding_cashflow,
    funding_events_in_window,
    gap_before_bar,
    isolated_margin,
    listing_ms,
    liquidation_price,
    quantize_qty,
    resolve_fee_rates,
    slip_fill,
    synthetic_funding_settlements,
)
from app.trading.features import compute_features
from app.trading.lifecycle_hits import resolve_bar_exit
from app.trading.mtf import analyze_timeframes, bar_close_ms, bar_ms, enrich_klines, slice_completed, to_ms
from app.trading.regime import primary_regime, regime_tags
from app.trading.risk import RiskConfig, geometry, geometry_from_stop
from app.trading.sessions import session_for_ts
from app.trading.strategies import STRATEGIES, evaluate_all
from app.trading.versions import FEATURE_VERSION, LIFECYCLE_VERSION, RISK_VERSION


# Neutral stand-in for a liquidity score that cannot be computed from klines alone.
NO_BOOK_LIQUIDITY_SCORE = 70.0


def _kl_slice(kl: Klines, end: int) -> Klines:
    return Klines(
        interval=kl.interval,
        time=kl.time[:end],
        open=kl.open[:end],
        high=kl.high[:end],
        low=kl.low[:end],
        close=kl.close[:end],
        vol=kl.vol[:end],
        amount=kl.amount[:end],
    )


def _sharpe(rets: list[float]) -> float:
    if len(rets) < 2:
        return 0.0
    m = sum(rets) / len(rets)
    var = sum((x - m) ** 2 for x in rets) / (len(rets) - 1)
    return (m / math.sqrt(var)) * math.sqrt(365) if var > 0 else 0.0


def _sortino(rets: list[float]) -> float:
    down = [x for x in rets if x < 0]
    if not down:
        return 0.0
    m = sum(rets) / len(rets)
    dd = math.sqrt(sum(x * x for x in down) / len(down))
    return (m / dd) * math.sqrt(365) if dd else 0.0


def _seg(ts: list[dict[str, Any]]) -> dict[str, float]:
    p = [x["net_pnl"] for x in ts]
    return {
        "count": len(ts),
        "net": sum(p),
        "winRate": (sum(1 for x in p if x > 0) / len(p)) if p else 0.0,
    }


def _dt(ts_ms: int) -> datetime:
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)


def run_backtest(
    *,
    symbol: str,
    kl: Klines,
    strategy_id: str,
    cfg: RiskConfig | None = None,
    fee: float | None = None,
    slippage: float = DEFAULT_SLIPPAGE,
    funding_per_8h: float = 0.0,
    warmup: int = 50,
    extra_klines: dict[str, Klines] | None = None,
    strategy_config: dict[str, Any] | None = None,
    timeframe: str = "15m",
    news_enabled: bool = False,
    flow_enabled: bool = True,
    maker_fee: float | None = None,
    taker_fee: float | None = None,
    funding_history: list[dict[str, Any]] | None = None,
    contract_spec: dict[str, Any] | None = None,
    leverage: float | None = None,
    maintenance_margin: float = DEFAULT_MAINTENANCE_MARGIN,
) -> dict[str, Any]:
    risk = cfg or RiskConfig()
    spec = dict(contract_spec or {})
    maker_r, taker_r = resolve_fee_rates(fee=fee, maker_fee=maker_fee, taker_fee=taker_fee)
    if fee is None and maker_fee is None and spec.get("makerFeeRate") is not None:
        maker_r = float(spec["makerFeeRate"])
    if fee is None and taker_fee is None and spec.get("takerFeeRate") is not None:
        taker_r = float(spec["takerFeeRate"])
    lev = float(leverage) if leverage is not None else DEFAULT_LEVERAGE
    max_lev = spec.get("maxLeverage")
    if max_lev:
        try:
            lev = min(lev, float(max_lev))
        except (TypeError, ValueError):
            pass
    lev = max(lev, 1.0)
    mm = max(float(maintenance_margin), 0.0)
    hist = list(funding_history or [])
    cash = risk.initial_capital
    equity = cash
    peak = cash
    pos: dict[str, Any] | None = None
    trades: list[dict[str, Any]] = []
    curve: list[dict[str, Any]] = []
    n = len(kl.close)
    override = dict(strategy_config or {})
    step_ms = bar_ms(kl) if n else 0
    listed = listing_ms(spec)
    data_gaps = 0

    def _mark_equity(last: float) -> tuple[float, float]:
        if not pos:
            return cash, 0.0
        if pos["side"] == "LONG":
            u = (last - pos["entry"]) * pos["qty"]
        else:
            u = (pos["entry"] - last) * pos["qty"]
        return cash + pos["margin"] + u, u

    def _accrue_funding(_i: int, start_ms: int, end_ms: int, mark_px: float) -> None:
        if not pos:
            return
        events = funding_events_in_window(hist, start_ms, end_ms)
        if not events and funding_per_8h:
            events = synthetic_funding_settlements(start_ms, end_ms, funding_per_8h)
        notional = abs(pos["qty"] * mark_px)
        for ev in events:
            pos["fundingAcc"] = float(pos.get("fundingAcc") or 0.0) + funding_cashflow(
                pos["side"], notional, float(ev["fundingRate"])
            )
        pos["lastFundingMs"] = end_ms

    def close_pos(i: int, px: float, reason: str, *, maker_exit: bool = False) -> None:
        nonlocal cash, pos
        if not pos:
            return
        qty = pos["qty"]
        entry = pos["entry"]
        side = pos["side"]
        fill = slip_fill(side, px, slippage, opening=False)
        if side == "LONG":
            gross = (fill - entry) * qty
        else:
            gross = (entry - fill) * qty
        exit_fee = fee_on_notional(fill * qty, maker=maker_exit, maker_fee=maker_r, taker_fee=taker_r)
        fund = float(pos.get("fundingAcc") or 0.0)
        unfloored = cash + pos["margin"] + gross - exit_fee + fund
        cash = floor_cash(unfloored) if reason == "liquidation" else unfloored
        writeoff = cash - unfloored
        fees = exit_fee + pos["entryFee"]
        net = gross - fees + fund + writeoff
        sess = pos.get("session") or "UNKNOWN"
        reg = pos.get("regime") or "UNKNOWN"
        trades.append(
            {
                "trade_id": f"{symbol}-{i}-{reason}",
                "symbol": symbol,
                "strategy": strategy_id,
                "direction": side,
                "entry_time": pos["t"],
                "entry_price": entry,
                "exit_time": kl.time[i] if i < len(kl.time) else 0,
                "exit_price": fill,
                "quantity": qty,
                "fees": fees,
                "slippage": abs(px - fill) * qty,
                "funding": fund,
                "gross_pnl": gross,
                "net_pnl": net,
                "mfe": pos.get("mfe", 0),
                "mae": pos.get("mae", 0),
                "exit_reason": reason,
                "session": sess,
                "regime": reg,
            }
        )
        pos = None

    for i in range(max(warmup, 2), n):
        closed_this_bar = False
        gapped = i > 0 and gap_before_bar(kl.time[i - 1], kl.time[i], step_ms)
        if gapped:
            data_gaps += 1
        bar_open_ms = to_ms(kl.time[i])
        bar_end_ms = bar_close_ms(kl, i, step_ms)
        if listed is not None and bar_open_ms < listed:
            equity, mark = _mark_equity(kl.close[i])
            peak = max(peak, equity)
            dd = (peak - equity) / peak if peak else 0
            curve.append(
                {
                    "i": i,
                    "ts": bar_end_ms,
                    "equity": equity,
                    "cash": cash,
                    "peak": peak,
                    "drawdown": dd,
                    "unrealized": mark,
                    "pnl": equity - risk.initial_capital,
                }
            )
            continue

        window = _kl_slice(kl, i)
        ts = bar_end_ms if i else bar_open_ms
        now_dt = _dt(ts)
        fill_raw = kl.open[i]
        hi, lo, px = kl.high[i], kl.low[i], kl.close[i]
        extra = {**(extra_klines or {}), window.interval: window}
        extra = slice_completed(extra, to_ms(window.time[-1]) + step_ms if window.time else ts)
        extra = enrich_klines(extra)
        snap_feat = compute_features(symbol, timeframe, window, ts)
        mtf = analyze_timeframes(symbol, extra, ts)
        tags = regime_tags(snap_feat["values"])
        sessions = session_for_ts(ts)
        # Klines carry no order book, so depth-derived liquidity is *unknown* here, not bad.
        # Scoring it as poor would silently mute every liquidity-gated strategy.
        has_book = float(snap_feat["values"].get("depth") or 0.0) > 0
        if not has_book:
            liq_score = NO_BOOK_LIQUIDITY_SCORE
        else:
            liq_score = 70.0 if snap_feat["values"].get("liquidity_class") != "LOW" else 30.0
        snap = {
            **snap_feat,
            "mtf": mtf,
            "regimeTags": tags,
            "primaryRegime": primary_regime(tags),
            "sessions": sessions,
            "liquidityScore": liq_score,
            "now": now_dt,
        }
        if news_enabled:
            try:
                from app.news.context import snapshot_news
                from app.storage.memory import STORE

                snap["news"] = snapshot_news(STORE, symbol, as_of_ts=ts / 1000.0, enabled=True)
            except Exception:
                snap["news"] = {"enabled": False, "signal": "NO_SIGNAL"}
        else:
            snap["news"] = {"enabled": False, "signal": "NO_SIGNAL", "impactScoreNow": 0.0, "confidenceScore": 0.0}
        if flow_enabled:
            try:
                from app.trading.flow.score import score_flow

                snap["flow"] = score_flow(symbol, timeframe, window, ts)
            except Exception:
                snap["flow"] = None
        else:
            snap["flow"] = {"enabled": False, "capitalFlowScore": None}
        if pos:
            side = pos["side"]
            if side == "LONG":
                pos["mfe"] = max(pos.get("mfe", 0), hi - pos["entry"])
                pos["mae"] = min(pos.get("mae", 0), lo - pos["entry"])
            else:
                pos["mfe"] = max(pos.get("mfe", 0), pos["entry"] - lo)
                pos["mae"] = min(pos.get("mae", 0), pos["entry"] - hi)
            liq = float(pos["liq"])
            if bar_hits_liquidation(side, hi, lo, liq):
                close_pos(i, liq, "liquidation", maker_exit=False)
                closed_this_bar = True
            else:
                hit = resolve_bar_exit(
                    side,
                    hi,
                    lo,
                    px,
                    stop=pos["sl"],
                    tps=[("tp_final", pos["tp"])],
                    ambiguity_policy="CONSERVATIVE",
                    gap_fill_mode="level",
                )
                if hit.get("sl") or hit.get("ambiguous"):
                    reason = "AMBIGUOUS_EXIT" if hit.get("ambiguous") else "stop_loss"
                    close_pos(i, float(hit.get("fillPrice") or pos["sl"]), reason, maker_exit=False)
                    closed_this_bar = True
                elif hit.get("tps"):
                    close_pos(i, float(hit.get("fillPrice") or pos["tp"]), "take_profit", maker_exit=True)
                    closed_this_bar = True
            if pos:
                _accrue_funding(
                    i,
                    int(pos.get("lastFundingMs") or pos["t"]),
                    bar_end_ms,
                    window.close[-1] if window.close else fill_raw,
                )

        if pos is None and not closed_this_bar and not gapped:
            rows = evaluate_all(snap, only_ids=[strategy_id], config_override=override)
            row = rows[0] if rows else None
            if row and row.get("pass"):
                fill_px = slip_fill(row["direction"], fill_raw, slippage, opening=True)
                hint = row.get("geometry") or {}
                if hint.get("stopLoss"):
                    geo = geometry_from_stop(
                        row["direction"],
                        fill_px,
                        float(hint["stopLoss"]),
                        risk,
                        tp_r=hint.get("tpFinalR"),
                        capital=cash,
                    )
                else:
                    geo = geometry(
                        row["direction"],
                        fill_px,
                        float(snap_feat["values"].get("ATR") or fill_px * 0.01),
                        risk,
                        capital=cash,
                    )
                qty = quantize_qty(geo["positionSize"], geo["entry"], spec)
                notional = qty * geo["entry"]
                cap_n = allocatable_notional(
                    cash,
                    0.0,
                    max_total_exposure=risk.max_total_exposure,
                    max_symbol_exposure=risk.max_symbol_exposure,
                )
                if notional > cap_n > 0 and geo["entry"] > 0:
                    qty = quantize_qty(cap_n / geo["entry"], geo["entry"], spec)
                    notional = qty * geo["entry"]
                margin = isolated_margin(notional, lev)
                fee_in = fee_on_notional(notional, maker=False, maker_fee=maker_r, taker_fee=taker_r)
                if qty > 0 and notional > 0 and margin + fee_in <= cash * 0.95 and notional <= cap_n + 1e-9:
                    cash -= margin + fee_in
                    pos = {
                        "side": row["direction"],
                        "entry": geo["entry"],
                        "qty": qty,
                        "sl": geo["stopLoss"],
                        "tp": geo["takeProfit"],
                        "t": bar_open_ms,
                        "entryFee": fee_in,
                        "margin": margin,
                        "liq": liquidation_price(row["direction"], geo["entry"], lev, mm),
                        "fundingAcc": 0.0,
                        "lastFundingMs": bar_open_ms,
                        "session": (sessions or ["UNKNOWN"])[0],
                        "regime": snap["primaryRegime"],
                    }
                    _accrue_funding(i, bar_open_ms, bar_end_ms, fill_raw)

        equity, mark = _mark_equity(px)
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak else 0
        curve.append(
            {
                "i": i,
                "ts": ts,
                "equity": equity,
                "cash": cash,
                "peak": peak,
                "drawdown": dd,
                "unrealized": mark,
                "pnl": equity - risk.initial_capital,
            }
        )

    if pos:
        close_pos(n - 1, kl.close[-1], "eod", maker_exit=False)
    equity = cash

    pnls = [t["net_pnl"] for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    ret = (equity / risk.initial_capital - 1.0) if risk.initial_capital else 0
    bar_rets = []
    for a, b in zip(curve, curve[1:]):
        if a["equity"]:
            bar_rets.append(b["equity"] / a["equity"] - 1.0)
    gp = sum(wins)
    gl = abs(sum(losses)) or 1e-12
    longs = [t for t in trades if t["direction"] == "LONG"]
    shorts = [t for t in trades if t["direction"] == "SHORT"]

    by_session: dict[str, list[dict[str, Any]]] = {}
    by_regime: dict[str, list[dict[str, Any]]] = {}
    by_dow: dict[str, list[dict[str, Any]]] = {}
    by_hour: dict[str, list[dict[str, Any]]] = {}
    monthly: dict[str, float] = {}
    for t in trades:
        by_session.setdefault(t["session"], []).append(t)
        by_regime.setdefault(t["regime"], []).append(t)
        dt = _dt(int(t["entry_time"] or 0))
        by_dow.setdefault(dt.strftime("%A"), []).append(t)
        by_hour.setdefault(str(dt.hour), []).append(t)
    month_eq: dict[str, float] = {}
    for c in curve:
        month_eq[_dt(int(c["ts"])).strftime("%Y-%m")] = c["equity"]
    prev = risk.initial_capital
    for month in sorted(month_eq):
        cur = month_eq[month]
        monthly[month] = (cur / prev - 1.0) if prev else 0.0
        prev = cur

    max_dd = max((c["drawdown"] for c in curve), default=0)
    return {
        "symbol": symbol,
        "strategyId": strategy_id,
        "strategyVersion": override.get("version"),
        "featureVersion": FEATURE_VERSION,
        "riskVersion": RISK_VERSION,
        "lifecycleVersion": LIFECYCLE_VERSION,
        "assumptionsVersion": ASSUMPTIONS_VERSION,
        "initialCapital": risk.initial_capital,
        "fee": taker_r,
        "makerFee": maker_r,
        "takerFee": taker_r,
        "slippage": slippage,
        "leverage": lev,
        "maintenanceMargin": mm,
        "dataGaps": data_gaps,
        "warmup": warmup,
        "bars": n,
        "config": override,
        "liquidityAssumption": "no order book in a kline backtest: spread and depth gates are not evaluated",
        "total_return": ret,
        "net_profit": equity - risk.initial_capital,
        "win_rate": (len(wins) / len(pnls)) if pnls else 0.0,
        "profit_factor": gp / gl,
        "expectancy": (sum(pnls) / len(pnls)) if pnls else 0.0,
        "average_trade": (sum(pnls) / len(pnls)) if pnls else 0.0,
        "average_win": (sum(wins) / len(wins)) if wins else 0.0,
        "average_loss": (sum(losses) / len(losses)) if losses else 0.0,
        "max_drawdown": max_dd,
        "sharpe": _sharpe(bar_rets),
        "sortino": _sortino(bar_rets),
        "number_of_trades": len(trades),
        "fees": sum(t["fees"] for t in trades),
        "funding": sum(t["funding"] for t in trades),
        "slippage_paid": sum(t["slippage"] for t in trades),
        "long_performance": _seg(longs),
        "short_performance": _seg(shorts),
        "by_session": {k: _seg(v) for k, v in by_session.items()},
        "by_regime": {k: _seg(v) for k, v in by_regime.items()},
        "by_day_of_week": {k: _seg(v) for k, v in by_dow.items()},
        "by_hour": {k: _seg(v) for k, v in by_hour.items()},
        "monthly_returns": monthly,
        "equity_curve": curve[:: max(1, len(curve) // 400)] if curve else [],
        "trades": trades,
        "final_equity": equity,
    }


def walk_forward(
    symbol: str,
    kl: Klines,
    strategy_id: str,
    is_bars: int = 90,
    oos_bars: int = 30,
    **kwargs: Any,
) -> dict[str, Any]:
    n = len(kl.close)
    windows = []
    i = 0
    while i + is_bars + oos_bars <= n:
        is_kl = _kl_slice(kl, i + is_bars)
        oos_full = _kl_slice(kl, i + is_bars + oos_bars)
        is_res = run_backtest(symbol=symbol, kl=is_kl, strategy_id=strategy_id, warmup=min(40, is_bars // 3), **kwargs)
        oos_res = run_backtest(symbol=symbol, kl=oos_full, strategy_id=strategy_id, warmup=is_bars, **kwargs)
        windows.append(
            {
                "start": i,
                "is_return": is_res["total_return"],
                "oos_return": oos_res["total_return"],
                "is_trades": is_res["number_of_trades"],
                "oos_trades": oos_res["number_of_trades"],
            }
        )
        i += oos_bars
    oos_r = [w["oos_return"] for w in windows]
    is_r = [w["is_return"] for w in windows]
    robust = "LOW_ROBUSTNESS" if (not oos_r or sum(1 for x in oos_r if x > 0) < max(1, len(oos_r) // 3)) else "OK"
    return {
        "windows": windows,
        "is_mean": sum(is_r) / len(is_r) if is_r else 0,
        "oos_mean": sum(oos_r) / len(oos_r) if oos_r else 0,
        "robustness": robust,
        "in_sample": "deterministic parameter window, not ML training",
        "out_of_sample": "held-out bars after the in-sample window",
    }


ABLATION_SWITCHES = (
    "use_volume",
    "use_momentum",
    "use_microstructure",
    "use_btc_context",
    "use_session_filter",
    "use_extension_filter",
)


def _report(res: dict[str, Any]) -> dict[str, Any]:
    return {
        "trades": res["number_of_trades"],
        "win_rate": res["win_rate"],
        "profit_factor": res["profit_factor"],
        "expectancy": res["expectancy"],
        "total_return": res["total_return"],
        "max_drawdown": res["max_drawdown"],
        "sharpe": res["sharpe"],
        "average_win": res["average_win"],
        "average_loss": res["average_loss"],
    }


def ablation(
    symbol: str,
    kl: Klines,
    strategy_id: str,
    switches: tuple[str, ...] = ABLATION_SWITCHES,
    base_config: dict[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """ALL groups on, then one group disabled per run. Measures contribution, not profitability."""
    kwargs.pop("strategy_config", None)
    base = dict(base_config or {})
    known = set(STRATEGIES.get(strategy_id, {}).get("config") or {})
    used = [s for s in switches if s in known]
    runs = {"ALL": _report(run_backtest(symbol=symbol, kl=kl, strategy_id=strategy_id, strategy_config=base, **kwargs))}
    for switch in used:
        cfg = {**base, switch: False}
        runs[f"no_{switch.removeprefix('use_')}"] = _report(
            run_backtest(symbol=symbol, kl=kl, strategy_id=strategy_id, strategy_config=cfg, **kwargs)
        )
    extra = dict(kwargs)
    extra.pop("news_enabled", None)
    extra.pop("flow_enabled", None)
    runs["news_enabled"] = _report(
        run_backtest(symbol=symbol, kl=kl, strategy_id=strategy_id, strategy_config=base, news_enabled=True, **extra)
    )
    runs["news_disabled"] = _report(
        run_backtest(symbol=symbol, kl=kl, strategy_id=strategy_id, strategy_config=base, news_enabled=False, **extra)
    )
    runs["flow_enabled"] = _report(
        run_backtest(symbol=symbol, kl=kl, strategy_id=strategy_id, strategy_config=base, flow_enabled=True, **extra)
    )
    runs["flow_disabled"] = _report(
        run_backtest(symbol=symbol, kl=kl, strategy_id=strategy_id, strategy_config=base, flow_enabled=False, **extra)
    )
    # Component ablation is limited by available history: OI/tape/liquidations are typically UNAVAILABLE on kline-only bars.
    for label, cfg in (
        ("flow_require_inflow", {**base, "require_flow": True, "flow_bias": "INFLOW"}),
        ("flow_block_extreme_leverage", {**base, "block_extreme_leverage": True}),
    ):
        runs[label] = _report(
            run_backtest(symbol=symbol, kl=kl, strategy_id=strategy_id, strategy_config=cfg, flow_enabled=True, **extra)
        )
    return {
        "symbol": symbol,
        "strategyId": strategy_id,
        "switches": used,
        "skipped": [s for s in switches if s not in known],
        "runs": runs,
        "note": "historical contribution under these bars only; not future expectation",
    }


def param_sweep(
    symbol: str,
    kl: Klines,
    strategy_id: str,
    grid: dict[str, list[Any]],
    base_config: dict[str, Any] | None = None,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """One parameter at a time. Plateaus across neighbouring values matter, single spikes do not."""
    kwargs.pop("strategy_config", None)
    base = dict(base_config or {})
    rows: list[dict[str, Any]] = []
    for param, values in grid.items():
        for val in values:
            res = run_backtest(
                symbol=symbol, kl=kl, strategy_id=strategy_id, strategy_config={**base, param: val}, **kwargs
            )
            rows.append({"parameter": param, "value": val, **_report(res)})
    return rows


CONTINUATION_GRID: dict[str, list[Any]] = {
    "breakout_lookback": [10, 20, 50],
    "min_relative_volume": [1.3, 1.5, 1.8],
    "max_extension_atr": [1.0, 1.5, 2.0],
    "sl_atr_buffer": [0.15, 0.25, 0.4],
    "rsi_min": [49.0, 52.0, 55.0],
}


def sensitivity(symbol: str, kl: Klines, strategy_id: str, **kwargs: Any) -> list[dict[str, Any]]:
    kwargs.pop("strategy_config", None)
    kwargs.pop("cfg", None)
    surface = []
    for stop_m in (1.0, 1.5, 2.0):
        for vol_th in (1.2, 1.5, 2.0):
            cfg = RiskConfig(atr_stop_mult=stop_m)
            res = run_backtest(
                symbol=symbol,
                kl=kl,
                strategy_id=strategy_id,
                cfg=cfg,
                strategy_config={"min_relative_volume": vol_th},
                **kwargs,
            )
            surface.append(
                {
                    "atr_stop_mult": stop_m,
                    "min_relative_volume": vol_th,
                    "total_return": res["total_return"],
                    "sharpe": res["sharpe"],
                    "max_drawdown": res["max_drawdown"],
                    "trades": res["number_of_trades"],
                }
            )
    return surface
