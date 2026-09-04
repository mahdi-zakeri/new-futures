"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { parseOurbitCandles, type Candle } from "./candles";
import { CHART_FLAGS, defaultChartFlags, loadChartFlags, saveChartFlags, type ChartFlagId, type ChartFlagState } from "./chartFlags";
import {
  analyzeSelectedQuietRange,
  findCompressionExpansions,
  type ChartVolInsight,
  type ExpansionEvent,
} from "./chartAnalytics";
import { ChartVolPanel } from "./ChartVolPanel";
import { dedupeLevels, movingAverages, MTF_SR_INTERVALS, supportResistance, type SrLevel } from "./indicators";
import { chartTheme, withAlpha } from "./chartTheme";
import { PriceChart, type ChartMarker, type ChartRangeSelect, type InitialRange, type SignalOverlay, type TradeSpan } from "./PriceChart";
import { AiPanel, type AiContext } from "./AiPanel";

const INTERVALS = ["1m", "5m", "15m", "30m", "1h", "4h", "8h", "1d"];

const INTERVAL_SECONDS: Record<string, number> = {
  "1m": 60,
  "5m": 5 * 60,
  "15m": 15 * 60,
  "30m": 30 * 60,
  "1h": 3600,
  "4h": 4 * 3600,
  "8h": 8 * 3600,
  "1d": 24 * 3600,
};

/** Same default padding rule as PriceChart's own initialRange viewport-centering
 * (Math.max(20, hi - lo) bars) — computed here from the trade's own duration instead of
 * already-loaded bar indices (we haven't fetched candles yet), so the historical fetch window
 * and the eventual viewport padding are the same number of bars, not two different rules. */
function paddingBarsFor(startTs: number, endTs: number, intervalSec: number): number {
  const tradeBars = Math.ceil(Math.abs(endTs - startTs) / intervalSec);
  return Math.max(20, tradeBars);
}

function asOverlay(row: Record<string, unknown>): SignalOverlay {
  return {
    id: String(row.id || ""),
    direction: String(row.direction || ""),
    status: String(row.status || ""),
    label: row.strategy ? String(row.strategy) : undefined,
    setup: row.setup ? String(row.setup) : undefined,
    createdAt: Number(row.createdAt || 0),
    triggerTime: row.triggerTime != null ? Number(row.triggerTime) : undefined,
    entry: Number(row.entry || 0),
    stopLoss: Number(row.stopLoss || 0),
    takeProfit: row.takeProfit != null ? Number(row.takeProfit) : undefined,
    takeProfit1: row.takeProfit1 != null ? Number(row.takeProfit1) : undefined,
    takeProfit2: row.takeProfit2 != null ? Number(row.takeProfit2) : undefined,
    takeProfitFinal: row.takeProfitFinal != null ? Number(row.takeProfitFinal) : undefined,
    description: (row.description as SignalOverlay["description"]) || undefined,
  };
}

export function SignalPriceChart({
  symbol,
  timeframe,
  overlay,
  loadSymbolSignals = false,
  aiContext: aiContextProp,
  closeMarker,
  tradeSpan,
  initialRange,
}: {
  symbol: string;
  timeframe?: string;
  overlay?: SignalOverlay;
  loadSymbolSignals?: boolean;
  aiContext?: AiContext | null;
  /** A closed trade's exit point — merged into the chart's markers alongside its OPEN (overlay entry). */
  closeMarker?: ChartMarker;
  /** Win/loss-colored shaded band between a closed trade's open and close. */
  tradeSpan?: TradeSpan;
  /** Center the initial viewport on a closed trade's own window instead of the default. */
  initialRange?: InitialRange;
}) {
  const initial = INTERVALS.includes(String(timeframe || "")) ? String(timeframe) : "15m";
  const [iv, setIv] = useState(initial);
  const [candles, setCandles] = useState<Candle[]>([]);
  const [mtf, setMtf] = useState<Record<string, Candle[]>>({});
  const [signals, setSignals] = useState<SignalOverlay[]>(overlay ? [overlay] : []);
  const [err, setErr] = useState("");
  const [flags, setFlags] = useState<ChartFlagState>(defaultChartFlags);
  const [aiMarkers, setAiMarkers] = useState<ChartMarker[]>([]);
  const [actMarkers, setActMarkers] = useState<ChartMarker[]>([]);
  const [flowMarkers, setFlowMarkers] = useState<ChartMarker[]>([]);
  const [showVeMarkers, setShowVeMarkers] = useState(true);
  const [insight, setInsight] = useState<ChartVolInsight | null>(null);
  const [selectedEvent, setSelectedEvent] = useState<ExpansionEvent | null>(null);
  const [ve, setVe] = useState<Record<string, unknown> | null>(null);
  const [veErr, setVeErr] = useState("");
  const [aiKinds, setAiKinds] = useState({
    NEWS: true,
    CONFIRMED: true,
    CONFLICT: true,
    WATCH: true,
    NEWS_ALERT: true,
    ACTIVITY_BREAKOUT: true,
    ACTIVITY_ACCELERATION: true,
    CAPITAL_INFLOW: true,
    CAPITAL_OUTFLOW: true,
    FLOW_DIVERGENCE: true,
    HIGH_CHASE_RISK: true,
    LEVERAGE_BUILDUP: true,
  });
  const [aiContext, setAiContext] = useState<AiContext | null>(null);

  useEffect(() => setFlags(loadChartFlags()), []);

  function toggle(id: ChartFlagId) {
    setFlags((prev) => {
      const next = { ...prev, [id]: !prev[id] };
      saveChartFlags(next);
      return next;
    });
  }

  const overlayKey = overlay
    ? [overlay.id, overlay.status, overlay.entry, overlay.stopLoss, overlay.takeProfit1, overlay.takeProfitFinal, overlay.triggerTime].join(":")
    : "";

  useEffect(() => {
    if (overlay) setSignals([overlay]);
  }, [overlay, overlayKey]);

  // A closed trade's own window is static — re-fetching the identical historical candle range
  // every 15s (the normal live-chart poll cadence) is pure waste. Only the candles request is
  // skipped on repeat ticks; everything else in `load()` keeps polling exactly as before.
  const rangedFetchedRef = useRef(false);

  useEffect(() => {
    rangedFetchedRef.current = false;
  }, [symbol, iv, initialRange?.startTs, initialRange?.endTs]);

  useEffect(() => {
    let stop = false;
    const load = () => {
      const skipCandles = !!initialRange && rangedFetchedRef.current;
      if (!skipCandles) {
        const intervalSec = INTERVAL_SECONDS[iv] || 3600;
        const candlesUrl = initialRange
          ? (() => {
              const padBars = paddingBarsFor(initialRange.startTs, initialRange.endTs, intervalSec);
              const padSec = padBars * intervalSec;
              const start = Math.floor(Math.min(initialRange.startTs, initialRange.endTs) - padSec);
              const end = Math.ceil(Math.max(initialRange.startTs, initialRange.endTs) + padSec);
              return `/api/v1/markets/${symbol}/candles?interval=${iv}&start=${start}&end=${end}`;
            })()
          : `/api/v1/markets/${symbol}/candles?interval=${iv}`;
        api<unknown>(candlesUrl)
          .then((raw) => {
            if (!stop) {
              setCandles(parseOurbitCandles(raw));
              setErr("");
              if (initialRange) rangedFetchedRef.current = true;
            }
          })
          .catch((e) => {
            if (!stop) setErr(e.message);
          });
      }
      if (loadSymbolSignals) {
        api<{ items: Record<string, unknown>[] }>(`/api/v1/trading/signals?symbol=${symbol}`)
          .then((r) => {
            if (!stop) setSignals((r.items || []).map(asOverlay));
          })
          .catch(() => undefined);
      }
      api<{ items: ChartMarker[] }>(`/api/v1/news/markers?symbol=${symbol}`)
        .then((r) => {
          if (!stop) setAiMarkers(r.items || []);
        })
        .catch(() => undefined);
      api<{ items: { ts?: number; timestamp?: number; kind?: string; type?: string }[] }>(`/api/v1/trading/activity/events?symbol=${symbol}`)
        .then((r) => {
          if (stop) return;
          setActMarkers(
            (r.items || []).map((e) => {
              let ts = Number(e.ts || e.timestamp || 0);
              if (ts && ts < 1e11) ts *= 1000;
              const kind = e.kind || e.type || "ACTIVITY";
              const t = chartTheme();
              return {
                ts,
                label: kind.replace("ACTIVITY_", ""),
                color: kind.includes("BREAKOUT") ? t.accent : withAlpha(t.text, 0.45),
                shape: "cross" as const,
                kind,
              };
            })
          );
        })
        .catch(() => undefined);
      api<{ items: { ts?: number; timestamp?: number; kind?: string; type?: string }[] }>(`/api/v1/trading/flow/events?symbol=${symbol}`)
        .then((r) => {
          if (stop) return;
          setFlowMarkers(
            (r.items || []).map((e) => {
              let ts = Number(e.ts || e.timestamp || 0);
              if (ts && ts < 1e11) ts *= 1000;
              const kind = e.kind || e.type || "FLOW";
              const t = chartTheme();
              const color =
                kind.includes("OUTFLOW") || kind.includes("CHASE")
                  ? withAlpha(t.text, 0.4)
                  : kind.includes("INFLOW")
                    ? t.up
                    : withAlpha(t.text, 0.55);
              return { ts, label: kind.replace("CAPITAL_", "").slice(0, 14), color, shape: "cross" as const, kind };
            })
          );
        })
        .catch(() => undefined);
      api<{ latest?: { data?: AiContext } }>(`/api/v1/ai/coins/${symbol}/analysis`)
        .then((r) => {
          if (!stop && r.latest?.data) setAiContext(r.latest.data);
        })
        .catch(() => undefined);
      const veTf = ["5m", "15m", "1h", "4h", "24h"].includes(iv) ? iv : "15m";
      api<{ item: Record<string, unknown> }>(`/api/v1/trading/vol-expansion/${symbol}?timeframe=${veTf}`)
        .then((r) => {
          if (!stop) {
            setVe(r.item || null);
            setVeErr("");
          }
        })
        .catch((e) => {
          if (!stop) {
            setVe(null);
            setVeErr(e.message || "vol expansion unavailable");
          }
        });
    };
    load();
    const id = setInterval(load, 15000);
    return () => {
      stop = true;
      clearInterval(id);
    };
  }, [symbol, iv, loadSymbolSignals, initialRange?.startTs, initialRange?.endTs]);

  useEffect(() => {
    if (!flags.srMtf) {
      setMtf({});
      return;
    }
    let stop = false;
    const extra = MTF_SR_INTERVALS.filter((x) => x !== iv);
    Promise.all(
      extra.map((tf) =>
        api<unknown>(`/api/v1/markets/${symbol}/candles?interval=${tf}`)
          .then((raw) => [tf, parseOurbitCandles(raw)] as const)
          .catch(() => [tf, [] as Candle[]] as const)
      )
    ).then((rows) => {
      if (stop) return;
      const next: Record<string, Candle[]> = {};
      for (const [tf, bars] of rows) next[tf] = bars;
      setMtf(next);
    });
    return () => {
      stop = true;
    };
  }, [symbol, iv, flags.srMtf]);

  useEffect(() => {
    if (candles.length < 10) {
      setInsight(null);
      return;
    }
    const events = findCompressionExpansions(candles, { quietMax: 0.002, minQuietBars: 8 });
    setInsight((prev) => ({
      range: prev?.range ?? null,
      events,
      liveWatch: prev?.liveWatch && prev.range ? prev.liveWatch : events.length ? events[events.length - 1] : null,
      note:
        prev?.range != null
          ? prev.note
          : events.length
            ? `Found ${events.length} quiet→jump event(s) on ${iv}. Click an event or Range-drag a quiet window.`
            : `Scanning ${iv} for avg |Δ| < 0.2% stretches then a jump candle.`,
    }));
  }, [candles, iv]);

  const onRangeSelect = useCallback(
    (r: ChartRangeSelect) => {
      const next = analyzeSelectedQuietRange(candles, r.startIdx, r.endIdx, 0.002);
      setInsight(next);
      setSelectedEvent(next.liveWatch);
    },
    [candles],
  );

  const series = useMemo(
    () =>
      movingAverages(candles, {
        ema9: flags.ema9,
        ema21: flags.ema21,
        ema50: flags.ema50,
        ema60: flags.ema60,
        ema200: flags.ema200,
        sma20: flags.sma20,
        sma50: flags.sma50,
        sma60: flags.sma60,
      }),
    [candles, flags]
  );

  const srLevels = useMemo(() => {
    const rows: SrLevel[] = [];
    if (flags.sr) rows.push(...supportResistance(candles, iv));
    if (flags.srMtf) {
      for (const tf of MTF_SR_INTERVALS) {
        if (tf === iv) continue;
        rows.push(...supportResistance(mtf[tf] || [], tf));
      }
    }
    return dedupeLevels(rows);
  }, [candles, flags.sr, flags.srMtf, iv, mtf]);

  const veMarkers = useMemo<ChartMarker[]>(() => {
    if (!showVeMarkers || !insight) return [];
    const t = chartTheme();
    const out: ChartMarker[] = [];
    for (const e of insight.events) {
      out.push({
        ts: e.ts,
        label: e.label,
        color: e.direction === "SHORT_BIAS" ? withAlpha(t.text, 0.4) : t.accent,
        shape: e.direction === "SHORT_BIAS" ? "down" : "up",
        kind: "VOL_EXPANSION",
        title: `Quiet ${((e.quietAvgAbs || 0) * 100).toFixed(2)}% → jump ${((e.jumpAbs || 0) * 100).toFixed(2)}%`,
        direction: e.direction,
        confidence: e.watchScore / 100,
      });
    }
    if (insight.liveWatch && insight.liveWatch.label === "COMPRESS") {
      out.push({
        ts: insight.liveWatch.ts,
        label: "WATCH",
        color: withAlpha(t.text, 0.55),
        shape: "dot",
        kind: "VOL_EXPANSION",
        title: "Compression watch — waiting for jump",
      });
    }
    return out;
  }, [insight, showVeMarkers]);

  const visibleMarkers = useMemo(() => {
    const filtered = [...aiMarkers, ...actMarkers, ...flowMarkers, ...veMarkers].filter(
      (m) => m.kind === "VOL_EXPANSION" || aiKinds[(m as ChartMarker & { kind?: string }).kind as keyof typeof aiKinds] !== false
    );
    return closeMarker ? [...filtered, closeMarker] : filtered;
  }, [aiMarkers, actMarkers, flowMarkers, veMarkers, aiKinds, closeMarker]);

  return (
    <>
    <section className="card">
      <h2>
        Price · {symbol} · {iv}
        {overlay?.direction ? ` · ${overlay.direction}` : ""}
      </h2>
      <p style={{ color: "var(--muted)", fontSize: 12 }}>
        EMA/SMA from these candles. Vol expansion: Range-drag a quiet window (avg |Δ| &lt; 0.2%) then watch the next jump
        candle — compression→expansion. Analytical WATCH only, not a BUY/SELL.
      </p>
      <div className="toolbar">
        {INTERVALS.map((x) => (
          <button key={x} className={x === iv ? "primary" : ""} type="button" onClick={() => setIv(x)}>
            {x}
          </button>
        ))}
      </div>
      <div className="toolbar chart-flags">
        {CHART_FLAGS.map((f) => (
          <button
            key={f.id}
            type="button"
            title={f.hint}
            className={flags[f.id] ? "primary" : ""}
            onClick={() => toggle(f.id)}
          >
            {f.label}
          </button>
        ))}
        <button
          type="button"
          className={showVeMarkers ? "primary" : ""}
          title="Show compression→expansion jump markers"
          onClick={() => setShowVeMarkers((v) => !v)}
        >
          VE markers
        </button>
      </div>
      <div className="toolbar chart-flags">
        {(["NEWS", "CONFIRMED", "WATCH", "CONFLICT", "ACTIVITY_BREAKOUT", "ACTIVITY_ACCELERATION", "CAPITAL_INFLOW", "CAPITAL_OUTFLOW", "FLOW_DIVERGENCE", "HIGH_CHASE_RISK"] as const).map((k) => (
          <button
            key={k}
            type="button"
            className={aiKinds[k] ? "primary" : ""}
            onClick={() => setAiKinds((p) => ({ ...p, [k]: !p[k] }))}
          >
            AI {k}
          </button>
        ))}
      </div>
      {err ? <p className="err">{err}</p> : null}
      <PriceChart
        candles={candles}
        signals={signals}
        focusId={overlay?.id}
        series={series}
        srLevels={srLevels}
        markers={visibleMarkers}
        onRangeSelect={onRangeSelect}
        tradeSpan={tradeSpan}
        initialRange={initialRange}
      />
    </section>
    <ChartVolPanel
      symbol={symbol}
      insight={insight}
      ve={ve as Parameters<typeof ChartVolPanel>[0]["ve"]}
      veErr={veErr}
      selectedEvent={selectedEvent}
      onSelectEvent={(e) => {
        setSelectedEvent(e);
        setInsight((prev) =>
          prev
            ? {
                ...prev,
                liveWatch: e,
                note: `Event at jump bar: quiet avg ${((e.quietAvgAbs || 0) * 100).toFixed(2)}% → ${((e.jumpAbs || 0) * 100).toFixed(2)}% (${e.expansionRatio.toFixed(1)}×). Watch score ${e.watchScore}/100 — analytical only.`,
              }
            : prev
        );
      }}
    />
    <AiPanel symbol={symbol} signalId={overlay?.id} aiContext={aiContextProp || aiContext} />
    </>
  );
}
