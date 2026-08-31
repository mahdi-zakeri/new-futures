"""Historical strategy replay: a virtual clock walked over closed candles.

Only the data source differs from live trading. The feed hands the shared pipeline a window
that ends at the virtual clock, so no bar after T can reach a feature, a strategy, a
validator or a position. Feature, strategy, validation, lifecycle and paper-fill logic are
the live ones, called unchanged.

Simulated outcome of a deterministic rule set at historical points in time. Not a forecast.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.analytics.engine import Klines
from app.trading.describe import describe_signal
from app.trading.features import OURBIT_TO_TF, TF_MAP
from app.trading.lifecycle import (
    LIVE_UI,
    TERMINAL,
    apply_position,
    apply_signal,
    market_event,
)
from app.trading.lifecycle_policy import LifecyclePolicy
from app.trading.mtf import TF_SECONDS, bar_ms, completed_count, head, slice_completed, to_ms
from app.trading.paper import empty_book, mark_book, on_signal
from app.trading.pipeline import build_snapshot, klines_map
from app.trading.risk import RiskConfig
from app.trading.signals import build_signal
from app.trading.strategies import STRATEGIES, evaluate_all
from app.trading.versions import FEATURE_VERSION, LIFECYCLE_VERSION, RISK_VERSION, STRATEGY_CATALOG_VERSION

CREATED = "CREATED"
RUNNING = "RUNNING"
PAUSED = "PAUSED"
COMPLETED = "COMPLETED"
STOPPED = "STOPPED"
FAILED = "FAILED"

ALLOWED: dict[str, frozenset[str]] = {
    CREATED: frozenset({RUNNING, STOPPED, FAILED}),
    RUNNING: frozenset({PAUSED, COMPLETED, STOPPED, FAILED}),
    PAUSED: frozenset({RUNNING, COMPLETED, STOPPED, FAILED}),
    COMPLETED: frozenset({STOPPED}),
    STOPPED: frozenset(),
    FAILED: frozenset(),
}

# Timeframe keys a strategy config can name. Whatever the store has is loaded and sliced;
# anything missing is aggregated from closed primary bars by mtf.enrich_klines.
TF_CONFIG_KEYS = ("timeframe", "confirmation_timeframe", "trend_timeframe", "htf_timeframe")

# A higher timeframe is only usable once it has enough closed bars of its own for the
# feature engine. Starting earlier just produces "4h unavailable" on every bar.
HTF_MIN_BARS = 25

# What the strategy could see at the virtual clock. Shown as-is in the feature inspector.
INSPECT_VALUES = (
    "close",
    "open",
    "high",
    "low",
    "ATR",
    "ATR_percentage",
    "RSI",
    "RSI_slope",
    "EMA9",
    "EMA21",
    "EMA50",
    "EMA200",
    "EMA_slope",
    "relative_volume",
    "volume_rel_prev",
    "volume_percentile",
    "breakout_level",
    "breakdown_level",
    "swing_high",
    "swing_low",
    "volatility_class",
    "liquidity_class",
    "spread_percentage",
    "depth",
    "current_funding",
    "book_imbalance",
)

MAX_EVENTS = 4000
MAX_TRACES = 400
MAX_CURVE = 4000

SIGNAL_PUBLIC = (
    "id",
    "symbol",
    "direction",
    "status",
    "statusReason",
    "strategy",
    "strategyId",
    "strategyVersion",
    "timeframe",
    "createdAt",
    "statusAt",
    "triggerTime",
    "expiresAt",
    "entry",
    "expectedEntry",
    "triggerPrice",
    "entrySlippagePct",
    "stopLoss",
    "takeProfit",
    "takeProfit1",
    "takeProfit2",
    "takeProfitFinal",
    "riskReward",
    "positionSize",
    "confidenceScore",
    "ruleScore",
    "quality",
    "setup",
    "setupReference",
    "groupScores",
    "conditions",
    "marketRegime",
    "session",
    "reasons",
    "warnings",
    "featuresAtSignal",
    "positionId",
    "finalR",
    "maxFavorableR",
    "maxAdverseR",
    "outcome",
)


class ReplayError(ValueError):
    """Configuration or data problem that stops a session from being created."""


def iso(ts_ms: float) -> str:
    return datetime.fromtimestamp(float(ts_ms) / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def required_intervals(strategy_id: str, timeframe: str, overrides: dict[str, Any] | None = None) -> list[str]:
    """Ourbit interval keys this strategy reads, primary first."""
    spec = STRATEGIES.get(strategy_id) or {}
    cfg = {**(spec.get("config") or {}), **(overrides or {})}
    tfs = [timeframe]
    for key in TF_CONFIG_KEYS:
        tf = cfg.get(key)
        if isinstance(tf, str) and tf:
            tfs.append(tf)
    out: list[str] = []
    for tf in tfs:
        ourbit = TF_MAP.get(tf, tf)
        if ourbit not in out:
            out.append(ourbit)
    return out


def strategy_parameters(strategy_id: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    spec = STRATEGIES.get(strategy_id)
    if not spec:
        raise ReplayError(f"unknown strategy {strategy_id}")
    return {**(spec.get("config") or {}), **(overrides or {})}


@dataclass
class ReplayConfig:
    symbol: str
    strategy_id: str
    timeframe: str = "15m"
    strategy_name: str | None = None
    strategy_version: str | None = None
    initial_capital: float = 10_000.0
    fee: float = 0.0004
    slippage: float = 0.0002
    risk_per_trade: float = 0.005
    leverage: float = 1.0
    ambiguity_policy: str = "CONSERVATIVE"
    speed: float = 1.0
    warmup: int = 60
    context_bars: int = 300
    start_ts: int | None = None
    end_ts: int | None = None
    candle_source: str = "CLOSED_CANDLES_ONLY"
    intervals: list[str] = field(default_factory=list)
    parameters: dict[str, Any] = field(default_factory=dict)
    overrides: dict[str, Any] = field(default_factory=dict)
    feature_version: str = FEATURE_VERSION
    risk_version: str = RISK_VERSION
    lifecycle_version: str = LIFECYCLE_VERSION
    catalog_version: str = STRATEGY_CATALOG_VERSION


def load_series(
    store: Any,
    symbol: str,
    strategy_id: str,
    timeframe: str,
    overrides: dict[str, Any] | None = None,
) -> tuple[Klines, dict[str, Klines]]:
    """Load only the intervals the strategy reads. Missing higher timeframes are aggregated later."""
    available = klines_map((getattr(store, "klines", None) or {}).get(symbol) or {})
    wanted = required_intervals(strategy_id, timeframe, overrides)
    primary_key = wanted[0]
    primary = available.get(primary_key)
    if not primary or len(primary.close) < 40:
        raise ReplayError(f"no {timeframe} candles on the API store for {symbol}")
    extra = {iv: kl for iv, kl in available.items() if iv in wanted[1:] and kl.close}
    return primary, extra


class ReplaySession:
    """One symbol, one strategy, one virtual clock. Isolated signals and paper book."""

    def __init__(self, cfg: ReplayConfig, primary: Klines, extra: dict[str, Klines], now_ms: int | None = None) -> None:
        if not primary.time:
            raise ReplayError("primary series has no timestamps")
        self.id = uuid.uuid4().hex[:12]
        self.cfg = cfg
        self.primary = primary
        self.extra = extra
        self.status = CREATED
        self.error: str | None = None
        self.created_at = time.time()
        self.step_ms = bar_ms(primary)
        self.closes = [to_ms(t) + self.step_ms for t in primary.time]

        last_usable = len(self.closes) - 1
        if now_ms is not None:
            # A still-forming last bar carries future OHLC; it is not replayable.
            last_usable = completed_count(primary, now_ms, self.step_ms) - 1
        self.warmup_bars = self._min_start_index()
        if last_usable < self.warmup_bars:
            raise ReplayError(
                f"need more than {self.warmup_bars} closed {cfg.timeframe} candles "
                f"so the higher timeframes this strategy reads are populated"
            )
        requested = self._index_at(cfg.start_ts, default=self.warmup_bars)
        self.start_index = max(self.warmup_bars, requested)
        self.start_clamped = requested < self.warmup_bars
        self.end_index = min(last_usable, self._index_at(cfg.end_ts, default=last_usable, upper=True))
        if self.end_index <= self.start_index:
            raise ReplayError("selected period contains no closed candles after warmup")

        self.policy = LifecyclePolicy(ambiguity_policy=cfg.ambiguity_policy)
        self.risk = RiskConfig(initial_capital=cfg.initial_capital, max_risk_per_trade=cfg.risk_per_trade)
        self.reset()

    # ----- clock helpers -------------------------------------------------

    def _htf_bars_needed(self, tf: str) -> int:
        """Bars the higher timeframe must already have. The trend timeframe carries the slow
        EMA the strategy compares against, and an EMA shorter than its period reads 0."""
        params = self.cfg.parameters
        if tf and tf == params.get("trend_timeframe"):
            return max(HTF_MIN_BARS, int(params.get("ema_slow") or 0) + 5)
        return HTF_MIN_BARS

    def _min_start_index(self) -> int:
        """First primary bar where every timeframe the strategy reads is already populated."""
        need = int(self.cfg.warmup)
        primary_s = max(1.0, self.step_ms / 1000.0)
        for iv in self.cfg.intervals[1:]:
            tf = OURBIT_TO_TF.get(iv, iv)
            secs = TF_SECONDS.get(tf)
            if not secs:
                continue
            want = self._htf_bars_needed(tf)
            kl = self.extra.get(iv)
            if kl and len(kl.time) > want:
                ready = to_ms(kl.time[want - 1]) + bar_ms(kl)
                need = max(need, completed_count(self.primary, ready, self.step_ms))
            else:
                # not loaded: mtf.enrich_klines will aggregate it from closed primary bars
                need = max(need, int(want * secs / primary_s))
        return need

    def _index_at(self, ts_ms: int | None, *, default: int, upper: bool = False) -> int:
        """Index of the bar closing at ts_ms: the last one for `upper`, otherwise the first."""
        if not ts_ms:
            return default
        if upper:
            return max(0, completed_count(self.primary, int(ts_ms), self.step_ms) - 1)
        return min(completed_count(self.primary, int(ts_ms) - 1, self.step_ms), len(self.closes) - 1)

    @property
    def total(self) -> int:
        return self.end_index - self.start_index + 1

    @property
    def processed(self) -> int:
        return max(0, self.index - self.start_index + 1)

    @property
    def virtual_ts(self) -> int:
        i = max(self.start_index - 1, min(self.index, self.end_index))
        return self.closes[max(i, 0)]

    # ----- state ---------------------------------------------------------

    def reset(self) -> None:
        self.index = self.start_index - 1
        self.signals: list[dict[str, Any]] = []
        self.paper = empty_book(self.cfg.initial_capital)
        self.events: list[dict[str, Any]] = []
        self.traces: list[dict[str, Any]] = []
        self.signal_traces: list[dict[str, Any]] = []
        self.trades: list[dict[str, Any]] = []
        self.curve: list[dict[str, Any]] = []
        self.event_seq = 0
        self.max_drawdown = 0.0
        self.status = CREATED
        self.error = None
        self._closed_seen = 0
        self._by_id: dict[str, dict[str, Any]] = {}
        self._emit("ReplayReset", "Replay armed at the selected start candle", index=self.start_index)

    def set_status(self, to_state: str) -> bool:
        if to_state == self.status:
            return False
        if to_state not in ALLOWED.get(self.status, frozenset()):
            return False
        self.status = to_state
        self._emit(f"Replay{to_state.title()}", f"session {to_state}")
        return True

    # ----- events --------------------------------------------------------

    def _emit(self, etype: str, message: str, *, index: int | None = None, **payload: Any) -> dict[str, Any]:
        i = self.index if index is None else index
        ts = self.closes[max(0, min(i, len(self.closes) - 1))]
        self.event_seq += 1
        row = {
            "seq": self.event_seq,
            "type": etype,
            "message": message,
            "index": i,
            "virtualTs": ts,
            "virtualTime": iso(ts),
            **payload,
        }
        self.events.append(row)
        if len(self.events) > MAX_EVENTS:
            del self.events[: len(self.events) - MAX_EVENTS]
        return row

    # ----- one bar -------------------------------------------------------

    def _snapshot(self, i: int) -> tuple[dict[str, Any] | None, int]:
        ts_ms = self.closes[i]
        # Every higher timeframe is cut to bars that had already closed; the primary is cut
        # by index. Nothing after the virtual clock reaches the feature engine.
        series: dict[str, Klines] = slice_completed(self.extra, ts_ms)
        series[self.primary.interval] = head(self.primary, i + 1)
        snap = build_snapshot(self.cfg.symbol, series, None, None, ts_ms, self.cfg.timeframe)
        return snap, ts_ms

    def _trace(
        self,
        i: int,
        ts_ms: int,
        row: dict[str, Any] | None,
        blocked: str | None,
        snap: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        reasons = (row or {}).get("reasons") or {}
        values = (snap or {}).get("values") or {}
        mtf = (snap or {}).get("mtf") or {}
        if blocked:
            result = "NO_SIGNAL"
        elif row and row.get("pass"):
            result = f"{row.get('direction')}_SIGNAL"
        else:
            result = "NO_SIGNAL"
        trace = {
            "index": i,
            "virtualTs": ts_ms,
            "virtualTime": iso(ts_ms),
            "strategyId": self.cfg.strategy_id,
            "strategyVersion": (row or {}).get("strategyVersion") or self.cfg.strategy_version,
            "direction": (row or {}).get("direction"),
            "pass": bool((row or {}).get("pass")),
            "result": result,
            "blocked": blocked,
            "ruleScore": (row or {}).get("ruleScore") or (row or {}).get("confidence"),
            "ruleScoreKind": (row or {}).get("ruleScoreKind") or "RULE_CONFIDENCE_SCORE",
            "quality": (row or {}).get("quality"),
            "setup": (row or {}).get("setup"),
            "groupScores": (row or {}).get("groupScores"),
            "conditions": (row or {}).get("conditions"),
            "passed": list(reasons.get("passed") or []),
            "failed": list(reasons.get("failed") or []),
            "warnings": list(reasons.get("warnings") or []),
            "features": {k: values[k] for k in INSPECT_VALUES if values.get(k) is not None},
            "perTimeframe": mtf.get("perTimeframe") or {},
            "perTimeframeValues": mtf.get("perTimeframeValues") or {},
            "regime": (snap or {}).get("primaryRegime"),
            "regimeTags": (snap or {}).get("regimeTags") or [],
            "sessions": (snap or {}).get("sessions") or [],
        }
        self.traces.append(trace)
        if len(self.traces) > MAX_TRACES:
            del self.traces[: len(self.traces) - MAX_TRACES]
        if trace["pass"]:
            self.signal_traces.append(trace)
        return trace

    def _process_bar(self, i: int) -> dict[str, Any]:
        snap, ts_ms = self._snapshot(i)
        ts_s = ts_ms / 1000.0
        close = self.primary.close[i]
        high = self.primary.high[i]
        low = self.primary.low[i]
        if snap is None:
            self._emit("BarSkipped", "not enough closed candles for the feature engine", index=i)
            return {}
        event = market_event(
            kind="candle",
            last=close,
            high=high,
            low=low,
            ts=ts_s,
            sequence=i,
            data_age_s=0.0,
            event_id=f"bar:{self.id}:{i}",
        )

        # 1. existing positions see the bar first: TP/SL/BE/trail are the live functions
        for pos in list(self.paper.get("positions") or []):
            sig = self._by_id.get(str(pos.get("signalId")))
            if not sig or pos.get("closed"):
                continue
            stop_before = float(pos.get("stopLoss") or 0.0)
            emitted = apply_position(sig, pos, event, snap, self.policy, book=self.paper, fee=self.cfg.fee)
            for etype in emitted:
                self._emit(
                    etype,
                    f"{sig.get('direction')} {sig.get('status')} · {sig.get('statusReason')}",
                    index=i,
                    signalId=sig.get("id"),
                    positionId=pos.get("id"),
                    price=pos.get("exit") if pos.get("closed") else close,
                )
            stop_after = float(pos.get("stopLoss") or 0.0)
            if not pos.get("closed") and stop_after != stop_before:
                reason = (list(pos.get("stopHistory") or [{}])[-1]).get("reason") or "STOP_MOVED"
                self._emit(
                    "StopMoved",
                    f"stop {stop_before} → {stop_after} ({reason})",
                    index=i,
                    signalId=sig.get("id"),
                    positionId=pos.get("id"),
                    price=stop_after,
                )

        # 2. armed signals still waiting for entry
        for sig in self.signals:
            if sig.get("status") in TERMINAL or sig.get("positionId"):
                continue
            for etype in apply_signal(sig, event, snap, self.policy):
                self._emit(etype, f"{sig.get('direction')} {sig.get('status')} · {sig.get('statusReason')}", index=i, signalId=sig.get("id"))
            self._maybe_fill(sig, close, ts_s, i)

        # 3. a new evaluation. The trace is recorded on every bar, signal or not.
        live = next(
            (s for s in self.signals if s.get("status") in LIVE_UI and s.get("status") != "CANDIDATE"),
            None,
        )
        rows = evaluate_all(snap, only_ids=[self.cfg.strategy_id], config_override=self.cfg.overrides or None)
        row = rows[0] if rows else None
        blocked = "open_signal" if live else None
        trace = self._trace(i, ts_ms, row, blocked, snap)
        if row and row.get("pass") and not live:
            sig = build_signal(
                snap=snap,
                eval_row=row,
                cfg=self.risk,
                portfolio=self.paper,
                existing=self.signals,
                data_age_s=0.0,
                now=ts_s,
            )
            if sig.get("status") != "CANDIDATE":
                self.signals.append(sig)
                self._by_id[str(sig.get("id"))] = sig
                self._emit(
                    "SignalGenerated",
                    f"{sig.get('direction')} {sig.get('status')} rule score {sig.get('ruleScore') or sig.get('confidenceScore')}",
                    index=i,
                    signalId=sig.get("id"),
                    price=sig.get("entry"),
                )
                if sig.get("status") == "CREATED":
                    for etype in apply_signal(sig, event, snap, self.policy):
                        self._emit(etype, f"{sig.get('direction')} {sig.get('status')} · {sig.get('statusReason')}", index=i, signalId=sig.get("id"))
                    self._maybe_fill(sig, close, ts_s, i)
        elif row and row.get("pass") and live:
            self._emit("SignalSuppressed", "strategy passed but a signal is already live", index=i)

        mark_book(self.paper, {self.cfg.symbol: close}, now=ts_s)
        self._collect_trades(i)
        equity = float(self.paper.get("equity") or 0.0)
        self.max_drawdown = max(self.max_drawdown, float(self.paper.get("drawdown") or 0.0))
        self.curve.append(
            {
                "index": i,
                "ts": ts_ms,
                "equity": round(equity, 6),
                "balance": round(float(self.paper.get("balance") or 0.0), 6),
                "drawdown": round(float(self.paper.get("drawdown") or 0.0), 6),
            }
        )
        if len(self.curve) > MAX_CURVE:
            del self.curve[: len(self.curve) - MAX_CURVE]
        return trace

    def _maybe_fill(self, sig: dict[str, Any], close: float, ts_s: float, i: int) -> None:
        if sig.get("status") != "TRIGGERED":
            return
        before = len(self.paper.get("positions") or [])
        on_signal(
            self.paper,
            sig,
            close,
            self.risk,
            fee=self.cfg.fee,
            slip=self.cfg.slippage,
            now=ts_s,
            leverage=self.cfg.leverage,
        )
        if len(self.paper.get("positions") or []) > before:
            pos = self.paper["positions"][-1]
            self._emit(
                "PositionOpened",
                f"{sig.get('direction')} filled at {pos.get('entry')}",
                index=i,
                signalId=sig.get("id"),
                positionId=pos.get("id"),
                price=pos.get("entry"),
            )
        else:
            self._emit("FillRejected", "position size not affordable at this equity/leverage", index=i, signalId=sig.get("id"))

    def _collect_trades(self, i: int) -> None:
        closed = list(self.paper.get("closed") or [])
        for pos in closed[self._closed_seen :]:
            sig = self._by_id.get(str(pos.get("signalId"))) or {}
            gross = float(pos.get("realizedGross") or 0.0)
            fees = float(pos.get("feesPaid") or 0.0)
            entry_fee = float(pos.get("entryFee") or 0.0)
            entry_time = float(pos.get("openedAt") or 0.0)
            exit_time = float(pos.get("closedAt") or 0.0)
            self.trades.append(
                {
                    "tradeId": str(pos.get("id")),
                    "signalId": pos.get("signalId"),
                    "symbol": pos.get("symbol"),
                    "strategy": sig.get("strategy") or pos.get("strategy"),
                    "strategyId": sig.get("strategyId") or self.cfg.strategy_id,
                    "direction": pos.get("direction"),
                    "entryTime": entry_time,
                    "entryTimeIso": iso(entry_time * 1000) if entry_time else None,
                    "expectedEntry": sig.get("expectedEntry"),
                    "entryPrice": pos.get("entry"),
                    "entrySlippagePct": sig.get("entrySlippagePct"),
                    "exitTime": exit_time,
                    "exitTimeIso": iso(exit_time * 1000) if exit_time else None,
                    "exitPrice": pos.get("exit"),
                    "exitReason": pos.get("exitReason"),
                    "quantity": pos.get("qtyInitial"),
                    "notional": pos.get("notional"),
                    "margin": pos.get("margin"),
                    "leverage": pos.get("leverage"),
                    "fees": fees,
                    "grossPnl": gross,
                    "netPnl": gross - fees,
                    "realizedPnl": pos.get("realizedPnl"),
                    "entryFee": entry_fee,
                    "r": pos.get("realizedR"),
                    "mfe": pos.get("mfe"),
                    "mae": pos.get("mae"),
                    "maxFavorableR": pos.get("maxFavorableR"),
                    "maxAdverseR": pos.get("maxAdverseR"),
                    "givebackR": pos.get("givebackR"),
                    "tp1Done": bool(pos.get("tp1Done")),
                    "tp2Done": bool(pos.get("tp2Done")),
                    "tpFinalDone": bool(pos.get("tpFinalDone")),
                    "durationS": max(0.0, exit_time - entry_time),
                    "outcome": (sig.get("outcome") or {}).get("label"),
                    "session": sig.get("session"),
                    "regime": sig.get("marketRegime"),
                    "quality": sig.get("quality"),
                    "ruleScore": sig.get("ruleScore") or sig.get("confidenceScore"),
                    "stopHistory": list(pos.get("stopHistory") or []),
                }
            )
            self._emit(
                "TradeClosed",
                f"{pos.get('direction')} {pos.get('exitReason')} net {round(gross - fees, 4)}",
                index=i,
                signalId=pos.get("signalId"),
                positionId=pos.get("id"),
                price=pos.get("exit"),
            )
        self._closed_seen = len(closed)

    # ----- driving the clock ---------------------------------------------

    def step(self, n: int = 1) -> dict[str, Any]:
        """Advance up to n closed candles. Same call used by Play, Fast Forward and full run."""
        if self.status in (STOPPED, FAILED):
            return self.frame()
        if self.status == CREATED:
            self.set_status(RUNNING)
        from_seq = self.event_seq
        first = self.index + 1
        last_trace: dict[str, Any] = {}
        steps = 0
        for _ in range(max(1, int(n))):
            i = self.index + 1
            if i > self.end_index:
                if self.status in (RUNNING, PAUSED):
                    self.set_status(COMPLETED)
                break
            try:
                last_trace = self._process_bar(i) or last_trace
            except Exception as exc:  # noqa: BLE001
                self.status = FAILED
                self.error = f"{type(exc).__name__}: {exc}"
                self._emit("ReplayFailed", self.error, index=i)
                break
            self.index = i
            steps += 1
        if self.index >= self.end_index and self.status == RUNNING:
            self.set_status(COMPLETED)
        return self.frame(since=from_seq, first_candle=first, steps=steps, trace=last_trace)

    def run(self) -> dict[str, Any]:
        """Process the whole remaining period. Identical per-bar path as visual stepping."""
        return self.step(self.end_index - self.index + 1)

    # ----- views ---------------------------------------------------------

    def candles(self, start: int, end: int) -> list[dict[str, Any]]:
        rows = []
        for i in range(max(0, start), min(end, len(self.primary.close) - 1) + 1):
            rows.append(
                {
                    "i": i,
                    "t": to_ms(self.primary.time[i]),
                    "o": self.primary.open[i],
                    "h": self.primary.high[i],
                    "l": self.primary.low[i],
                    "c": self.primary.close[i],
                    "v": self.primary.vol[i] if i < len(self.primary.vol) else 0.0,
                }
            )
        return rows

    def context_candles(self) -> list[dict[str, Any]]:
        """History before the replay start. Bars at or after the cursor are never sent."""
        start = max(0, self.start_index - max(1, self.cfg.context_bars))
        return self.candles(start, self.index)

    def public_signals(self) -> list[dict[str, Any]]:
        out = []
        for s in self.signals:
            row = {k: s.get(k) for k in SIGNAL_PUBLIC if s.get(k) is not None}
            row["description"] = describe_signal(s)
            out.append(row)
        return out

    def open_position(self) -> dict[str, Any] | None:
        for pos in self.paper.get("positions") or []:
            if pos.get("closed"):
                continue
            sig = self._by_id.get(str(pos.get("signalId"))) or {}
            return {
                "id": pos.get("id"),
                "signalId": pos.get("signalId"),
                "direction": pos.get("direction"),
                "entry": pos.get("entry"),
                "quantity": pos.get("qty"),
                "notional": pos.get("notional"),
                "margin": pos.get("margin"),
                "leverage": pos.get("leverage"),
                "stopLoss": pos.get("stopLoss"),
                "initialStop": pos.get("initialStop"),
                "takeProfit1": sig.get("takeProfit1"),
                "takeProfit2": sig.get("takeProfit2"),
                "takeProfitFinal": sig.get("takeProfitFinal") or pos.get("takeProfit"),
                "openedAt": pos.get("openedAt"),
                "maxFavorableR": pos.get("maxFavorableR"),
                "maxAdverseR": pos.get("maxAdverseR"),
                "tp1Done": bool(pos.get("tp1Done")),
                "tp2Done": bool(pos.get("tp2Done")),
                "tpFinalDone": bool(pos.get("tpFinalDone")),
                "stopHistory": list(pos.get("stopHistory") or []),
                "unrealizedPnl": self._unrealized(pos),
                "status": sig.get("status"),
            }
        return None

    def _unrealized(self, pos: dict[str, Any]) -> float:
        last = self.primary.close[max(0, min(self.index, len(self.primary.close) - 1))]
        qty = float(pos.get("qty") or 0.0)
        entry = float(pos.get("entry") or 0.0)
        return (last - entry) * qty if pos.get("direction") == "LONG" else (entry - last) * qty

    def metrics(self) -> dict[str, Any]:
        cap = float(self.cfg.initial_capital)
        equity = float(self.paper.get("equity") or cap)
        nets = [float(t["netPnl"]) for t in self.trades]
        wins = [x for x in nets if x > 0]
        losses = [x for x in nets if x < 0]
        rs = [float(t.get("r") or 0.0) for t in self.trades]
        gp = sum(wins)
        gl = abs(sum(losses))
        streak_w = streak_l = best_w = best_l = 0
        for x in nets:
            if x > 0:
                streak_w, streak_l = streak_w + 1, 0
            elif x < 0:
                streak_l, streak_w = streak_l + 1, 0
            else:
                streak_w = streak_l = 0
            best_w = max(best_w, streak_w)
            best_l = max(best_l, streak_l)
        pos = self.open_position()
        durations = [float(t.get("durationS") or 0.0) for t in self.trades]
        return {
            "initialCapital": cap,
            "balance": round(float(self.paper.get("balance") or 0.0), 6),
            "equity": round(equity, 6),
            "netPnl": round(equity - cap, 6),
            "netPnlPct": round((equity / cap - 1.0) * 100.0, 4) if cap else 0.0,
            "realizedPnl": round(sum(nets), 6),
            "unrealizedPnl": round(float(pos["unrealizedPnl"]) if pos else 0.0, 6),
            "grossPnl": round(sum(float(t["grossPnl"]) for t in self.trades), 6),
            "fees": round(sum(float(t["fees"]) for t in self.trades), 6),
            "usedMargin": round(float(self.paper.get("usedMargin") or 0.0), 6),
            "availableMargin": round(max(0.0, float(self.paper.get("balance") or 0.0)), 6),
            "trades": len(nets),
            "wins": len(wins),
            "losses": len(losses),
            "winRate": round(len(wins) / len(nets), 4) if nets else 0.0,
            "lossRate": round(len(losses) / len(nets), 4) if nets else 0.0,
            # undefined rather than infinite while nothing has lost yet
            "profitFactor": round(gp / gl, 4) if gl else None,
            "expectancy": round(sum(nets) / len(nets), 6) if nets else 0.0,
            "averageR": round(sum(rs) / len(rs), 4) if rs else 0.0,
            "averageWin": round(gp / len(wins), 6) if wins else 0.0,
            "averageLoss": round(sum(losses) / len(losses), 6) if losses else 0.0,
            "bestTrade": round(max(nets), 6) if nets else 0.0,
            "worstTrade": round(min(nets), 6) if nets else 0.0,
            "maxConsecutiveWins": best_w,
            "maxConsecutiveLosses": best_l,
            "averageTradeDurationS": round(sum(durations) / len(durations), 1) if durations else 0.0,
            "drawdown": round(float(self.paper.get("drawdown") or 0.0), 6),
            "maxDrawdown": round(self.max_drawdown, 6),
            "openPosition": pos,
            "signals": len(self.signals),
            "kind": "SIMULATED_HISTORICAL_OUTCOME",
        }

    def segments(self) -> dict[str, dict[str, Any]]:
        def bucket(key: str) -> dict[str, Any]:
            out: dict[str, dict[str, Any]] = {}
            for t in self.trades:
                name = str(t.get(key) or "UNKNOWN")
                grp = out.setdefault(name, {"trades": 0, "wins": 0, "net": 0.0, "rSum": 0.0, "gp": 0.0, "gl": 0.0})
                net = float(t["netPnl"])
                grp["trades"] += 1
                grp["wins"] += 1 if net > 0 else 0
                grp["net"] = round(grp["net"] + net, 6)
                grp["rSum"] += float(t.get("r") or 0.0)
                grp["gp"] += net if net > 0 else 0.0
                grp["gl"] += -net if net < 0 else 0.0
            for grp in out.values():
                n = grp["trades"] or 1
                grp["winRate"] = round(grp["wins"] / n, 4)
                grp["averageR"] = round(grp["rSum"] / n, 4)
                grp["expectancy"] = round(grp["net"] / n, 6)
                grp["profitFactor"] = round(grp["gp"] / grp["gl"], 4) if grp["gl"] else None
                grp.pop("rSum")
                grp.pop("gp")
                grp.pop("gl")
            return out

        return {"bySession": bucket("session"), "byRegime": bucket("regime"), "byQuality": bucket("quality")}

    def config_public(self) -> dict[str, Any]:
        return {
            **asdict(self.cfg),
            "startTs": self.closes[self.start_index],
            "endTs": self.closes[self.end_index],
            "startTime": iso(self.closes[self.start_index]),
            "endTime": iso(self.closes[self.end_index]),
            "barMs": self.step_ms,
            "warmupBars": self.warmup_bars,
            "startClamped": self.start_clamped,
            "loadedIntervals": [self.primary.interval, *sorted(self.extra)],
            "aggregatedIntervals": [iv for iv in self.cfg.intervals[1:] if iv not in self.extra],
        }

    def frame(
        self,
        since: int | None = None,
        first_candle: int | None = None,
        steps: int | None = None,
        trace: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ts = self.virtual_ts
        new_events = [e for e in self.events if since is None or e["seq"] > since]
        candles: list[dict[str, Any]] = []
        if first_candle is not None and steps:
            candles = self.candles(first_candle, self.index)
        return {
            "sessionId": self.id,
            "status": self.status,
            "error": self.error,
            "index": self.index,
            "startIndex": self.start_index,
            "endIndex": self.end_index,
            "processed": self.processed,
            "total": self.total,
            "progress": round(self.processed / self.total, 6) if self.total else 0.0,
            "virtualTs": ts,
            "virtualTime": iso(ts),
            "speed": self.cfg.speed,
            "candles": candles,
            "events": new_events[-MAX_EVENTS:],
            "signals": self.public_signals(),
            "position": self.open_position(),
            "metrics": self.metrics(),
            "trace": trace or (self.traces[-1] if self.traces else None),
        }

    def report(self) -> dict[str, Any]:
        return {
            "sessionId": self.id,
            "status": self.status,
            "config": self.config_public(),
            "metrics": self.metrics(),
            "segments": self.segments(),
            "trades": self.trades,
            "equityCurve": self.curve[:: max(1, len(self.curve) // 400)] if self.curve else [],
            "note": "Historical replay of a deterministic rule set. Simulated outcome, not a forecast.",
        }

    def public(self) -> dict[str, Any]:
        return {
            "sessionId": self.id,
            "symbol": self.cfg.symbol,
            "strategyId": self.cfg.strategy_id,
            "status": self.status,
            "error": self.error,
            "config": self.config_public(),
            "index": self.index,
            "startIndex": self.start_index,
            "endIndex": self.end_index,
            "processed": self.processed,
            "total": self.total,
            "progress": round(self.processed / self.total, 6) if self.total else 0.0,
            "virtualTs": self.virtual_ts,
            "virtualTime": iso(self.virtual_ts),
            "speed": self.cfg.speed,
            "metrics": self.metrics(),
            "signals": self.public_signals(),
            "position": self.open_position(),
            "candles": self.context_candles(),
            "events": self.events[-400:],
            "trace": self.traces[-1] if self.traces else None,
            "note": "Only candles up to the virtual clock are sent to the browser.",
        }


def create_session(
    store: Any,
    *,
    symbol: str,
    strategy_id: str,
    timeframe: str = "15m",
    start_ts: int | None = None,
    end_ts: int | None = None,
    capital: float = 10_000.0,
    fee: float = 0.0004,
    slippage: float = 0.0002,
    risk_per_trade: float = 0.005,
    leverage: float = 1.0,
    ambiguity_policy: str = "CONSERVATIVE",
    speed: float = 1.0,
    warmup: int = 60,
    context_bars: int = 300,
    overrides: dict[str, Any] | None = None,
    now_ms: int | None = None,
) -> ReplaySession:
    spec = STRATEGIES.get(strategy_id)
    if not spec:
        raise ReplayError(f"unknown strategy {strategy_id}")
    if ambiguity_policy not in ("CONSERVATIVE", "OPTIMISTIC"):
        raise ReplayError("ambiguity policy must be CONSERVATIVE or OPTIMISTIC")
    primary, extra = load_series(store, symbol, strategy_id, timeframe, overrides)
    cfg = ReplayConfig(
        symbol=symbol,
        strategy_id=strategy_id,
        timeframe=OURBIT_TO_TF.get(primary.interval, timeframe),
        strategy_name=spec.get("name"),
        strategy_version=spec.get("version"),
        initial_capital=capital,
        fee=fee,
        slippage=slippage,
        risk_per_trade=risk_per_trade,
        leverage=leverage,
        ambiguity_policy=ambiguity_policy,
        speed=speed,
        warmup=warmup,
        context_bars=context_bars,
        start_ts=start_ts,
        end_ts=end_ts,
        intervals=required_intervals(strategy_id, timeframe, overrides),
        parameters=strategy_parameters(strategy_id, overrides),
        overrides=dict(overrides or {}),
    )
    return ReplaySession(cfg, primary, extra, now_ms=now_ms)
