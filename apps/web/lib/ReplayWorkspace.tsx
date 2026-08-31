"use client";

import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import type { Candle } from "./candles";
import { chartTheme } from "./chartTheme";
import { PriceChart, type ChartMarker, type SignalOverlay } from "./PriceChart";
import {
  commandReplay,
  createReplay,
  fmtNum,
  fmtPrice,
  fmtUtc,
  replayTrades,
  resetReplay,
  stepReplay,
  type ReplayCandle,
  type ReplayEvent,
  type ReplayFrame,
  type ReplaySessionView,
  type ReplaySignal,
  type ReplayTrace,
  type ReplayTrade,
} from "./replay";
import { TZ_LABEL, formatDateTime, formatTimeHms, parseDisplayLocal } from "./time";

const SPEEDS = [0.25, 0.5, 1, 2, 5, 10, 50, 100];
const TIMEFRAMES = ["15m", "1h", "4h"];
const REWIND_LIMIT = 200;
const VISIBLE_BARS = 400;

/** Params exposed as inputs when the selected strategy actually declares them. */
const TUNABLE = [
  "ema_fast",
  "ema_slow",
  "rsi_min",
  "rsi_max",
  "rsi_neutral",
  "min_relative_volume",
  "min_risk_reward",
  "max_extension_atr",
  "sl_atr_buffer",
  "max_stop_atr",
  "breakout_lookback",
  "minimum_rule_score",
  "min_rule_score",
  "tp1_r",
  "tp_final_r",
];

type StrategyRow = { id: string; name: string; version: string; direction?: string; config?: Record<string, unknown> };

function toCandle(c: ReplayCandle): Candle {
  return { t: c.t, o: c.o, h: c.h, l: c.l, c: c.c, v: c.v };
}

function asOverlay(s: ReplaySignal): SignalOverlay {
  return {
    id: s.id,
    direction: s.direction,
    status: s.status,
    label: s.strategy,
    setup: s.setup,
    createdAt: s.createdAt,
    triggerTime: s.triggerTime,
    entry: s.entry,
    stopLoss: s.stopLoss,
    takeProfit: s.takeProfit,
    takeProfit1: s.takeProfit1,
    takeProfit2: s.takeProfit2,
    takeProfitFinal: s.takeProfitFinal,
    description: s.description as SignalOverlay["description"],
  };
}

function localToMs(v: string): number | null {
  return parseDisplayLocal(v);
}

function Kpi({ label, value, tone }: { label: string; value: string; tone?: "up" | "down" }) {
  return (
    <div className="kpi">
      <span>{label}</span>
      <strong className={tone}>{value}</strong>
    </div>
  );
}

function RuleGrid({ trace }: { trace: ReplayTrace }) {
  const conditions = Object.entries(trace.conditions || {});
  return (
    <>
      <div className="replay-rules">
        {conditions.length ? (
          conditions.map(([k, v]) => (
            <div key={k}>
              <b>{k.replace(/_/g, " ")}</b>
              <span className={v === "PASS" ? "up" : v === "FAIL" ? "down" : ""}>{v}</span>
            </div>
          ))
        ) : (
          <p style={{ color: "var(--muted)", fontSize: 12, margin: 0 }}>
            This strategy does not publish per-group conditions.
          </p>
        )}
      </div>
      <p style={{ margin: "10px 0 4px", fontSize: 13 }}>
        <b>{trace.result === "NO_SIGNAL" ? "NO SIGNAL" : trace.result.replace("_", " ")}</b>
        {trace.ruleScore != null ? ` · rule score ${fmtNum(trace.ruleScore, 1)}` : ""}
        {trace.quality ? ` · grade ${trace.quality}` : ""}
        {trace.blocked ? ` · suppressed (${trace.blocked})` : ""}
      </p>
      {trace.failed.length ? (
        <ul className="replay-reasons">
          {trace.failed.slice(0, 6).map((x) => (
            <li key={x} className="down">
              {x}
            </li>
          ))}
        </ul>
      ) : null}
      {trace.passed.length ? (
        <ul className="replay-reasons">
          {trace.passed.slice(0, 6).map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      ) : null}
    </>
  );
}

function FeatureInspector({ trace }: { trace: ReplayTrace }) {
  const rows = Object.entries(trace.features || {});
  const tfs = Object.entries(trace.perTimeframe || {});
  return (
    <>
      <div className="qa">
        {rows.map(([k, v]) => (
          <div key={k}>
            <b>{k}</b>
            <span>{typeof v === "number" ? fmtPrice(v) : String(v)}</span>
          </div>
        ))}
        {tfs.map(([tf, t]) => (
          <div key={`tf-${tf}`}>
            <b>trend {tf}</b>
            <span>{t}</span>
          </div>
        ))}
        <div>
          <b>regime</b>
          <span>{trace.regime || "—"}</span>
        </div>
        <div>
          <b>session</b>
          <span>{(trace.sessions || []).join(", ") || "none"}</span>
        </div>
      </div>
      <p style={{ color: "var(--muted)", fontSize: 11, marginTop: 10 }}>
        Values computed from closed candles up to {formatDateTime(trace.virtualTime)}. Nothing after that timestamp was read.
      </p>
    </>
  );
}

export function ReplayWorkspace({ symbol: initialSymbol }: { symbol: string }) {
  const [symbol, setSymbol] = useState(initialSymbol);
  const [strategies, setStrategies] = useState<StrategyRow[]>([]);
  const [strategyId, setStrategyId] = useState("mtf_trend_continuation");
  const [timeframe, setTimeframe] = useState("15m");
  const [capital, setCapital] = useState(10_000);
  const [riskPerTrade, setRiskPerTrade] = useState(0.5);
  const [leverage, setLeverage] = useState(1);
  const [fee, setFee] = useState(0.04);
  const [slippage, setSlippage] = useState(0.02);
  const [ambiguity, setAmbiguity] = useState("CONSERVATIVE");
  const [startLocal, setStartLocal] = useState("");
  const [endLocal, setEndLocal] = useState("");
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [showSetup, setShowSetup] = useState(true);

  const [session, setSession] = useState<ReplaySessionView | null>(null);
  const [frame, setFrame] = useState<ReplayFrame | null>(null);
  const [candles, setCandles] = useState<Candle[]>([]);
  const [events, setEvents] = useState<ReplayEvent[]>([]);
  const [trades, setTrades] = useState<ReplayTrade[]>([]);
  const [pickedTrade, setPickedTrade] = useState<string | null>(null);
  const [speed, setSpeed] = useState(1);
  const [playing, setPlaying] = useState(false);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");

  const playRef = useRef(false);
  const sessionRef = useRef<string | null>(null);

  useEffect(() => {
    api<{ items: StrategyRow[] }>("/api/v1/trading/strategies")
      .then((r) => setStrategies(r.items || []))
      .catch(() => setStrategies([]));
  }, []);

  const strategy = strategies.find((s) => s.id === strategyId);
  const tunables = useMemo(() => {
    const cfg = (strategy?.config || {}) as Record<string, unknown>;
    return TUNABLE.filter((k) => typeof cfg[k] === "number").map((k) => ({ key: k, value: Number(cfg[k]) }));
  }, [strategy]);

  const applyFrame = useCallback((f: ReplayFrame, replace?: Candle[]) => {
    setFrame(f);
    if (replace) {
      setCandles(replace);
    } else if (f.candles.length) {
      setCandles((prev) => {
        const seen = new Set(prev.map((c) => c.t));
        return [...prev, ...f.candles.filter((c) => !seen.has(c.t)).map(toCandle)];
      });
    }
    if (f.events.length) {
      setEvents((prev) => {
        const seen = new Set(prev.map((e) => e.seq));
        return [...prev, ...f.events.filter((e) => !seen.has(e.seq))].slice(-400);
      });
    }
  }, []);

  const stop = useCallback(() => {
    playRef.current = false;
    setPlaying(false);
  }, []);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    stop();
    setErr("");
    setBusy("loading candles…");
    const config: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(overrides)) {
      if (v !== "" && Number.isFinite(Number(v))) config[k] = Number(v);
    }
    try {
      const s = await createReplay({
        symbol: symbol.trim().toUpperCase().replace(/-/g, "_"),
        strategyId,
        timeframe,
        startTs: localToMs(startLocal),
        endTs: localToMs(endLocal),
        capital,
        fee: fee / 100,
        slippage: slippage / 100,
        riskPerTrade: riskPerTrade / 100,
        leverage,
        ambiguityPolicy: ambiguity,
        speed,
        config: Object.keys(config).length ? config : null,
      });
      sessionRef.current = s.sessionId;
      setSession(s);
      setEvents(s.events || []);
      setTrades([]);
      setPickedTrade(null);
      applyFrame(s, (s.candles || []).map(toCandle));
      setShowSetup(false);
    } catch (e2) {
      setErr(String((e2 as Error).message));
    } finally {
      setBusy("");
    }
  }

  const doStep = useCallback(
    async (n: number) => {
      const id = sessionRef.current;
      if (!id) return null;
      const f = await stepReplay(id, n);
      applyFrame(f);
      return f;
    },
    [applyFrame]
  );

  async function onNext(n = 1) {
    setErr("");
    setBusy("stepping…");
    try {
      await doStep(n);
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy("");
    }
  }

  /** Deterministic rewind: reset and replay to the previous bar. Same inputs, same output. */
  async function onPrev() {
    const id = sessionRef.current;
    if (!id || !frame) return;
    const target = frame.index - 1;
    const back = frame.index - frame.startIndex;
    if (target < frame.startIndex) return;
    if (back > REWIND_LIMIT) {
      setErr(`rewind re-runs the replay from the start; ${back} bars is too many — use Reset`);
      return;
    }
    stop();
    setErr("");
    setBusy("re-running…");
    try {
      const s = await resetReplay(id);
      setSession(s);
      setEvents(s.events || []);
      setCandles((s.candles || []).map(toCandle));
      setFrame(s);
      setTrades([]);
      const steps = target - s.startIndex + 1;
      if (steps > 0) await doStep(steps);
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy("");
    }
  }

  async function onPlay() {
    const id = sessionRef.current;
    if (!id) return;
    setErr("");
    await commandReplay(id, "resume").catch(() => undefined);
    playRef.current = true;
    setPlaying(true);
    const perTick = Math.max(1, Math.round(speed / 4));
    const delay = Math.max(120, 1000 / Math.min(speed, 4));
    while (playRef.current) {
      let f: ReplayFrame | null = null;
      try {
        f = await doStep(perTick);
      } catch (e) {
        setErr(String((e as Error).message));
        break;
      }
      if (!f || f.status === "COMPLETED" || f.status === "FAILED" || f.status === "STOPPED") break;
      await new Promise((r) => setTimeout(r, delay));
    }
    playRef.current = false;
    setPlaying(false);
    await loadTrades();
  }

  async function onPause() {
    const id = sessionRef.current;
    stop();
    if (id) {
      const f = await commandReplay(id, "pause").catch(() => null);
      if (f) setFrame(f);
    }
  }

  async function onReset() {
    const id = sessionRef.current;
    if (!id) return;
    stop();
    setBusy("resetting…");
    try {
      const s = await resetReplay(id);
      setSession(s);
      setFrame(s);
      setEvents(s.events || []);
      setCandles((s.candles || []).map(toCandle));
      setTrades([]);
      setPickedTrade(null);
    } finally {
      setBusy("");
    }
  }

  async function onRunAll() {
    const id = sessionRef.current;
    if (!id) return;
    stop();
    setErr("");
    setBusy("running the whole period — this can take minutes…");
    // Drive the clock via the same chunked /step calls onPlay() uses, at full speed and with
    // no per-tick delay, instead of one blocking /run call: a full-period run can take minutes,
    // and Next.js's rewrite proxy kills any single proxied request around ~30s (ECONNRESET),
    // which surfaced as a 500 in the browser even though /run itself completed correctly.
    const RUN_BATCH = 200;
    try {
      let f: ReplayFrame | null = null;
      do {
        f = await doStep(RUN_BATCH);
      } while (f && f.status !== "COMPLETED" && f.status !== "FAILED" && f.status !== "STOPPED");
      const s = await api<ReplaySessionView>(`/api/v1/trading/replay/${id}`);
      setSession(s);
      setFrame(s);
      setEvents(s.events || []);
      setCandles((s.candles || []).map(toCandle));
      await loadTrades();
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy("");
    }
  }

  const loadTrades = useCallback(async () => {
    const id = sessionRef.current;
    if (!id) return;
    const r = await replayTrades(id).catch(() => null);
    if (r) setTrades(r.items || []);
  }, []);

  useEffect(() => {
    if (frame && frame.metrics.trades !== trades.length) void loadTrades();
  }, [frame, trades.length, loadTrades]);

  useEffect(() => () => stop(), [stop]);

  const overlays = useMemo(() => (frame?.signals || []).map(asOverlay), [frame]);
  const visible = useMemo(() => candles.slice(-VISIBLE_BARS), [candles]);

  const allMarkers = useMemo<ChartMarker[]>(() => {
    const t = chartTheme();
    const UP = t.up;
    const DOWN = t.down;
    const GOLD = t.accent;
    const MUTED = t.muted;
    const out: ChartMarker[] = [];
    for (const e of events) {
      if (e.type === "PositionOpened") {
        out.push({ ts: e.virtualTs, price: e.price, label: "ENTRY", color: GOLD, shape: "dot" });
      } else if (e.type === "StopMoved") {
        out.push({ ts: e.virtualTs, price: e.price, label: "STOP", color: MUTED, shape: "dot" });
      }
    }
    for (const t of trades) {
      const win = t.netPnl > 0;
      out.push({
        ts: t.exitTime * 1000,
        price: t.exitPrice,
        label: `${t.exitReason === "STOP_LOSS" ? "SL" : t.exitReason === "TAKE_PROFIT" ? "TP" : t.exitReason} ${fmtNum(t.r, 1)}R`,
        color: win ? UP : DOWN,
        shape: "cross",
      });
    }
    const pos = frame?.position;
    if (pos?.openedAt) {
      out.push({ ts: pos.openedAt * 1000, price: pos.entry, label: "OPEN", color: GOLD, shape: "dot" });
    }
    return out;
  }, [events, trades, frame]);

  // markers outside the drawn window would be clamped onto the first candle
  const markers = useMemo(() => {
    if (!visible.length) return [];
    const from = visible[0].t;
    const to = visible[visible.length - 1].t;
    return allMarkers.filter((mk) => mk.ts >= from && mk.ts <= to);
  }, [allMarkers, visible]);

  const m = frame?.metrics;
  const trace = frame?.trace || null;
  const trade = trades.find((t) => t.tradeId === pickedTrade) || null;
  const cfg = session?.config;

  return (
    <>
      <div className="banner">
        <p>
          <b>Historical replay.</b> The strategy is evaluated on closed candles only, using data up to the virtual
          clock ({TZ_LABEL}). This is a simulated outcome of a deterministic rule set at past points in time — not a
          forecast and not a prediction score.
        </p>
      </div>

      {err ? <p className="err">{err}</p> : null}
      {busy ? <p style={{ color: "var(--muted)" }}>{busy}</p> : null}

      <div className="toolbar">
        <button type="button" onClick={() => setShowSetup((v) => !v)}>
          {showSetup ? "Hide setup" : "Change setup"}
        </button>
        {session ? (
          <span className="chip">
            {cfg?.symbol} · {cfg?.strategy_name} {cfg?.strategy_version} · {cfg?.timeframe} · {cfg?.ambiguity_policy}{" "}
            ambiguity · {cfg?.candle_source}
          </span>
        ) : null}
      </div>

      {showSetup ? (
        <form className="card" onSubmit={onCreate} style={{ marginBottom: 16 }}>
          <h2>Replay setup</h2>
          <div className="toolbar">
            <input value={symbol} onChange={(e) => setSymbol(e.target.value)} placeholder="BTC_USDT" />
            <select value={strategyId} onChange={(e) => setStrategyId(e.target.value)}>
              {strategies.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} {s.version}
                </option>
              ))}
            </select>
            <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)}>
              {TIMEFRAMES.map((tf) => (
                <option key={tf} value={tf}>
                  {tf}
                </option>
              ))}
            </select>
            <label className="replay-field">
              start ({TZ_LABEL})
              <input type="datetime-local" value={startLocal} onChange={(e) => setStartLocal(e.target.value)} />
            </label>
            <label className="replay-field">
              end ({TZ_LABEL})
              <input type="datetime-local" value={endLocal} onChange={(e) => setEndLocal(e.target.value)} />
            </label>
          </div>
          <div className="toolbar">
            <label className="replay-field">
              capital
              <input type="number" min={100} step={100} value={capital} onChange={(e) => setCapital(Number(e.target.value))} />
            </label>
            <label className="replay-field">
              risk % / trade
              <input type="number" min={0.1} step={0.1} value={riskPerTrade} onChange={(e) => setRiskPerTrade(Number(e.target.value))} />
            </label>
            <label className="replay-field">
              leverage
              <input type="number" min={1} max={100} step={1} value={leverage} onChange={(e) => setLeverage(Number(e.target.value))} />
            </label>
            <label className="replay-field">
              fee %
              <input type="number" min={0} step={0.01} value={fee} onChange={(e) => setFee(Number(e.target.value))} />
            </label>
            <label className="replay-field">
              slippage %
              <input type="number" min={0} step={0.01} value={slippage} onChange={(e) => setSlippage(Number(e.target.value))} />
            </label>
            <label className="replay-field">
              same-bar TP+SL
              <select value={ambiguity} onChange={(e) => setAmbiguity(e.target.value)}>
                <option value="CONSERVATIVE">CONSERVATIVE (stop first)</option>
                <option value="OPTIMISTIC">OPTIMISTIC (target first)</option>
              </select>
            </label>
          </div>
          {tunables.length ? (
            <>
              <h2>Parameter override</h2>
              <div className="toolbar">
                {tunables.map((t) => (
                  <label className="replay-field" key={t.key}>
                    {t.key.replace(/_/g, " ")}
                    <input
                      type="number"
                      step="any"
                      placeholder={String(t.value)}
                      value={overrides[t.key] ?? ""}
                      onChange={(e) => setOverrides((prev) => ({ ...prev, [t.key]: e.target.value }))}
                    />
                  </label>
                ))}
              </div>
            </>
          ) : null}
          <button className="primary" type="submit">
            Load replay
          </button>
        </form>
      ) : null}

      {frame && session ? (
        <>
          <div className="toolbar">
            <button type="button" onClick={onPrev} disabled={playing || frame.index <= frame.startIndex}>
              ◀ Prev
            </button>
            {playing ? (
              <button type="button" className="primary" onClick={onPause}>
                ⏸ Pause
              </button>
            ) : (
              <button type="button" className="primary" onClick={onPlay} disabled={frame.status === "COMPLETED"}>
                ▶ Play
              </button>
            )}
            <button type="button" onClick={() => onNext(1)} disabled={playing || frame.status === "COMPLETED"}>
              ▶ Next
            </button>
            <button type="button" onClick={() => onNext(20)} disabled={playing || frame.status === "COMPLETED"}>
              ⏩ +20
            </button>
            <button type="button" onClick={onReset} disabled={playing}>
              ↩ Reset
            </button>
            <button type="button" onClick={onRunAll} disabled={playing}>
              Run whole period
            </button>
            <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} disabled={playing}>
              {SPEEDS.map((s) => (
                <option key={s} value={s}>
                  {s}x
                </option>
              ))}
            </select>
            <span className="chip">{frame.status}</span>
          </div>

          <div className="replay-clock">
            <b>{formatDateTime(frame.virtualTime)}</b>
            <span>
              candle {frame.processed.toLocaleString()} / {frame.total.toLocaleString()} ·{" "}
              {(frame.progress * 100).toFixed(2)}%
            </span>
          </div>
          <div className="bar replay-progress">
            <i style={{ width: `${Math.min(100, frame.progress * 100)}%` }} />
          </div>

          <PriceChart candles={visible} signals={overlays} markers={markers} height={420} showStory={false} />
          <p style={{ color: "var(--muted)", fontSize: 12 }}>
            Candles after the virtual clock are not sent to the browser. Loaded timeframes:{" "}
            {(cfg?.loadedIntervals || []).join(", ")}
            {cfg?.aggregatedIntervals?.length
              ? ` · aggregated from ${cfg?.timeframe}: ${cfg.aggregatedIntervals.join(", ")}`
              : ""}
            {cfg?.startClamped ? " · start moved forward so higher timeframes were populated" : ""}
          </p>

          {m ? (
            <div className="kpis kpis6">
              <Kpi label="Equity" value={fmtNum(m.equity)} />
              <Kpi label="Net PnL" value={`${fmtNum(m.netPnl)} (${fmtNum(m.netPnlPct)}%)`} tone={m.netPnl >= 0 ? "up" : "down"} />
              <Kpi label="Trades" value={`${m.trades}`} />
              <Kpi label="Win rate" value={m.trades ? `${(m.winRate * 100).toFixed(0)}%` : "—"} />
              <Kpi label="Avg R" value={fmtNum(m.averageR)} />
              <Kpi label="Max DD" value={`${(m.maxDrawdown * 100).toFixed(2)}%`} />
              <Kpi label="Profit factor" value={m.profitFactor == null ? "—" : fmtNum(m.profitFactor)} />
              <Kpi label="Expectancy" value={fmtNum(m.expectancy)} />
              <Kpi label="Fees" value={fmtNum(m.fees)} />
              <Kpi label="Used margin" value={fmtNum(m.usedMargin)} />
              <Kpi
                label="Open PnL"
                value={m.openPosition ? fmtNum(m.unrealizedPnl) : "—"}
                tone={m.unrealizedPnl >= 0 ? "up" : "down"}
              />
              <Kpi label="Signals" value={`${m.signals}`} />
            </div>
          ) : null}

          <div className="grid2">
            <div className="card">
              <h2>Decision trace · {trace ? formatDateTime(trace.virtualTime) : "—"}</h2>
              {trace ? <RuleGrid trace={trace} /> : <p style={{ color: "var(--muted)" }}>Step the replay to see a decision.</p>}
            </div>
            <div className="card">
              <h2>Open position</h2>
              {frame.position ? (
                <div className="qa">
                  <div>
                    <b>direction</b>
                    <span className={frame.position.direction === "LONG" ? "up" : "down"}>{frame.position.direction}</span>
                  </div>
                  <div>
                    <b>entry</b>
                    <span>{fmtPrice(frame.position.entry)}</span>
                  </div>
                  <div>
                    <b>stop</b>
                    <span>{fmtPrice(frame.position.stopLoss)}</span>
                  </div>
                  <div>
                    <b>TP1 / TP2 / final</b>
                    <span>
                      {fmtPrice(frame.position.takeProfit1)} / {fmtPrice(frame.position.takeProfit2)} /{" "}
                      {fmtPrice(frame.position.takeProfitFinal)}
                    </span>
                  </div>
                  <div>
                    <b>notional / margin</b>
                    <span>
                      {fmtNum(frame.position.notional)} / {fmtNum(frame.position.margin)} at {frame.position.leverage}x
                    </span>
                  </div>
                  <div>
                    <b>unrealized</b>
                    <span className={(frame.position.unrealizedPnl || 0) >= 0 ? "up" : "down"}>
                      {fmtNum(frame.position.unrealizedPnl)}
                    </span>
                  </div>
                  <div>
                    <b>MFE / MAE (R)</b>
                    <span>
                      {fmtNum(frame.position.maxFavorableR)} / {fmtNum(frame.position.maxAdverseR)}
                    </span>
                  </div>
                  <div>
                    <b>state</b>
                    <span>{frame.position.status}</span>
                  </div>
                </div>
              ) : (
                <p style={{ color: "var(--muted)" }}>No open position at the virtual clock.</p>
              )}
              {frame.position?.stopHistory?.length ? (
                <ul className="life" style={{ marginTop: 12 }}>
                  {frame.position.stopHistory.slice(-4).map((h, idx) => (
                    <li key={idx}>
                      <b>
                        {h.reason} → {fmtPrice(h.to)}
                      </b>
                      <span>{fmtUtc(h.ts)}</span>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          </div>

          <div className="grid2" style={{ marginTop: 16 }}>
            <div className="card">
              <h2>Feature inspector</h2>
              {trace ? <FeatureInspector trace={trace} /> : <p style={{ color: "var(--muted)" }}>—</p>}
            </div>
            <div className="card">
              <h2>Event log</h2>
              <div className="replay-log">
                {[...events].reverse().slice(0, 60).map((e) => (
                  <div key={e.seq}>
                    <span>{formatTimeHms(e.virtualTs)}</span>
                    <b>{e.type}</b>
                    <i>{e.message}</i>
                  </div>
                ))}
                {events.length === 0 ? <p style={{ color: "var(--muted)" }}>No events yet.</p> : null}
              </div>
            </div>
          </div>

          <div className="card" style={{ marginTop: 16 }}>
            <h2>Trades ({trades.length})</h2>
            {trades.length ? (
              <table>
                <thead>
                  <tr>
                    <th>Direction</th>
                    <th>Entry</th>
                    <th>Exit</th>
                    <th>Reason</th>
                    <th>R</th>
                    <th>Net</th>
                    <th>Grade</th>
                    <th>Session</th>
                    <th>Regime</th>
                  </tr>
                </thead>
                <tbody>
                  {trades.map((t) => (
                    <tr
                      key={t.tradeId}
                      onClick={() => setPickedTrade(t.tradeId)}
                      style={{ cursor: "pointer", outline: t.tradeId === pickedTrade ? "1px solid var(--accent)" : undefined }}
                    >
                      <td className={t.direction === "LONG" ? "up" : "down"}>{t.direction}</td>
                      <td>{fmtPrice(t.entryPrice)}</td>
                      <td>{fmtPrice(t.exitPrice)}</td>
                      <td>{t.exitReason}</td>
                      <td className={(t.r || 0) >= 0 ? "up" : "down"}>{fmtNum(t.r, 2)}</td>
                      <td className={t.netPnl >= 0 ? "up" : "down"}>{fmtNum(t.netPnl)}</td>
                      <td>{t.quality || "—"}</td>
                      <td>{t.session || "—"}</td>
                      <td>{t.regime || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p style={{ color: "var(--muted)" }}>No closed trades yet.</p>
            )}
            {trade ? (
              <div className="qa" style={{ marginTop: 14 }}>
                <div>
                  <b>entry</b>
                  <span>
                    {formatDateTime(trade.entryTime)} @ {fmtPrice(trade.entryPrice)} (expected {fmtPrice(trade.expectedEntry)},
                    slippage {fmtNum((trade.entrySlippagePct || 0) * 100, 3)}%)
                  </span>
                </div>
                <div>
                  <b>exit</b>
                  <span>
                    {formatDateTime(trade.exitTime)} @ {fmtPrice(trade.exitPrice)} · {trade.exitReason}
                  </span>
                </div>
                <div>
                  <b>size</b>
                  <span>
                    {fmtNum(trade.quantity, 6)} · notional {fmtNum(trade.notional)} · margin {fmtNum(trade.margin)} at{" "}
                    {trade.leverage}x
                  </span>
                </div>
                <div>
                  <b>pnl</b>
                  <span>
                    gross {fmtNum(trade.grossPnl)} − fees {fmtNum(trade.fees)} = net {fmtNum(trade.netPnl)} (
                    {fmtNum(trade.r, 2)}R)
                  </span>
                </div>
                <div>
                  <b>excursion</b>
                  <span>
                    MFE {fmtPrice(trade.mfe)} ({fmtNum(trade.maxFavorableR)}R) · MAE {fmtPrice(trade.mae)} (
                    {fmtNum(trade.maxAdverseR)}R) · giveback {fmtNum(trade.givebackR)}R
                  </span>
                </div>
                <div>
                  <b>held</b>
                  <span>
                    {fmtNum((trade.durationS || 0) / 3600, 2)} h · partials {trade.tp1Done ? "TP1" : "—"}/
                    {trade.tp2Done ? "TP2" : "—"} · outcome {trade.outcome || "—"}
                  </span>
                </div>
              </div>
            ) : null}
          </div>

          <div className="card" style={{ marginTop: 16 }}>
            <h2>Signals ({frame.signals.length})</h2>
            {frame.signals.length ? (
              <table>
                <thead>
                  <tr>
                    <th>Generated</th>
                    <th>Direction</th>
                    <th>Status</th>
                    <th>Setup</th>
                    <th>Grade</th>
                    <th>Entry</th>
                    <th>SL</th>
                    <th>Final R</th>
                    <th>Why</th>
                  </tr>
                </thead>
                <tbody>
                  {frame.signals.map((s) => (
                    <tr key={s.id}>
                      <td>{fmtUtc(s.createdAt)}</td>
                      <td className={s.direction === "LONG" ? "up" : "down"}>{s.direction}</td>
                      <td>{s.status}</td>
                      <td>{s.setup || "—"}</td>
                      <td>{s.quality || "—"}</td>
                      <td>{fmtPrice(s.entry)}</td>
                      <td>{fmtPrice(s.stopLoss)}</td>
                      <td>{s.finalR == null ? "—" : fmtNum(s.finalR, 2)}</td>
                      <td>{s.statusReason || (s.reasons?.failed || [])[0] || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p style={{ color: "var(--muted)" }}>No signal has been generated yet at this point in the replay.</p>
            )}
          </div>

          <p style={{ color: "var(--muted)", fontSize: 12, marginTop: 16 }}>
            Reproducibility: {cfg?.strategy_id} {cfg?.strategy_version} · features {cfg?.feature_version} · lifecycle{" "}
            {cfg?.lifecycle_version} · risk {cfg?.risk_version} · fee {fmtNum((cfg?.fee || 0) * 100, 3)}% · slippage{" "}
            {fmtNum((cfg?.slippage || 0) * 100, 3)}% · risk/trade {fmtNum((cfg?.risk_per_trade || 0) * 100, 2)}% ·{" "}
            {cfg?.leverage}x · warmup {cfg?.warmupBars} bars · {formatDateTime(cfg?.startTime)} → {formatDateTime(cfg?.endTime)}
          </p>
        </>
      ) : null}
    </>
  );
}
