"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type MouseEvent } from "react";
import { CHART_FONT, CHART_FONT_SM, chartTheme, withAlpha, type ChartTheme } from "./chartTheme";
import type { Candle } from "./candles";
import { eventToMs } from "./candles";
import {
  CHART_PAD_L,
  CHART_PAD_R,
  barIndexAtX,
  barIndicesFromClientX,
  clampViewport,
  defaultViewport,
  deltaBarsFromDrag,
  isViewAtEnd,
  panViewport,
  plotWidth,
  viewportFromBarRange,
  zoomViewport,
  type ChartViewport,
} from "./chartViewport";
import { formatChartTime, formatClock, formatDateTime, rewriteUtcInText } from "./time";

export type SignalDescription = {
  generatedAt?: number | null;
  generatedAtIso?: string | null;
  closedAt?: number | null;
  closedAtIso?: string | null;
  status?: string;
  statusReason?: string | null;
  summary?: string;
  whyGenerated?: string[];
  whyClosed?: string[];
  warnings?: string[];
  session?: string | null;
  regime?: string | null;
  timeframe?: string | null;
  quality?: string | null;
  confidenceScore?: number | null;
  ruleScore?: number | null;
};

export type SignalOverlay = {
  id?: string;
  direction?: string;
  status?: string;
  label?: string;
  setup?: string;
  createdAt?: number;
  triggerTime?: number;
  entry?: number;
  stopLoss?: number;
  takeProfit?: number;
  takeProfit1?: number;
  takeProfit2?: number;
  takeProfitFinal?: number;
  description?: SignalDescription;
};

/** Point annotation drawn at a timestamp (entry, exit, stop move, trade result). */
export type ChartMarker = {
  ts: number;
  label?: string;
  color?: string;
  price?: number;
  shape?: "up" | "down" | "dot" | "cross";
  title?: string;
  impact?: number;
  confidence?: number;
  event?: string;
  direction?: string;
  newsId?: string;
  kind?: string;
};

type Level = { price: number; label: string; color: string };

const PAD_T = 14;
const VOL_H = 52;
const PAD_B = 22;
const ZOOM_IN = 0.82;
const ZOOM_OUT = 1.22;

type DragState =
  | { mode: "pan"; x0: number; start0: number }
  | { mode: "range"; x0: number; x1: number; rectLeft: number; cssWidth: number };

function plotX(clientX: number, rectLeft: number, cssWidth: number): number {
  const x = clientX - rectLeft;
  return Math.min(cssWidth - CHART_PAD_R, Math.max(CHART_PAD_L, x));
}

function levelsFor(s: SignalOverlay | undefined, t: ChartTheme): Level[] {
  if (!s) return [];
  const rows: Level[] = [];
  const add = (price: unknown, label: string, color: string) => {
    const p = Number(price);
    if (Number.isFinite(p) && p > 0) rows.push({ price: p, label, color });
  };
  add(s.entry, "entry", t.accent);
  add(s.stopLoss, "SL", withAlpha(t.text, 0.45));
  add(s.takeProfit1, "TP1", t.up);
  add(s.takeProfit2, "TP2", t.up);
  add(s.takeProfitFinal || s.takeProfit, "TP", t.up);
  const seen = new Set<string>();
  return rows.filter((r) => {
    const k = `${r.label}:${r.price}`;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

function nearestIndex(times: number[], t: number): number {
  let best = 0;
  let dist = Infinity;
  for (let i = 0; i < times.length; i++) {
    const d = Math.abs(times[i] - t);
    if (d < dist) {
      dist = d;
      best = i;
    }
  }
  return best;
}

function fmtPrice(p: number): string {
  if (p >= 1000) return p.toFixed(2);
  if (p >= 1) return p.toPrecision(6);
  return p.toPrecision(6);
}

function fmtTime(ms: number): string {
  return formatChartTime(ms);
}

function SignalStory({ signal }: { signal: SignalOverlay }) {
  const d = signal.description;
  const gen = d?.generatedAtIso ? formatDateTime(d.generatedAtIso) : signal.createdAt ? formatDateTime(signal.createdAt) : "unknown";
  const closed = d?.closedAtIso ? formatDateTime(d.closedAtIso) : null;
  const whyGen = d?.whyGenerated || [];
  const whyClosed = d?.whyClosed || [];
  const warnings = d?.warnings || [];
  const terminal = ["INVALIDATED", "EXPIRED", "FAILED", "CANDIDATE", "SL_HIT"].includes(String(signal.status));
  return (
    <div className="signal-story">
      <p className="signal-story-summary">{rewriteUtcInText(d?.summary || `${signal.direction} ${signal.status}`)}</p>
      <div className="qa">
        <div>
          <b>generated</b>
          <span>{gen}</span>
        </div>
        {closed && closed !== gen ? (
          <div>
            <b>{String(signal.status).toLowerCase()} at</b>
            <span>{closed}</span>
          </div>
        ) : null}
        {d?.timeframe || d?.session || d?.regime ? (
          <div>
            <b>context</b>
            <span>
              {[d?.timeframe, d?.session, d?.regime, d?.quality ? `grade ${d.quality}` : null].filter(Boolean).join(" · ")}
            </span>
          </div>
        ) : null}
        {signal.entry ? (
          <div>
            <b>geometry</b>
            <span>
              entry {signal.entry} · SL {signal.stopLoss}
              {signal.takeProfit1 || signal.takeProfit ? ` · TP ${signal.takeProfit1 || signal.takeProfit}` : ""}
            </span>
          </div>
        ) : null}
      </div>
      {whyGen.length ? (
        <>
          <h3>Why it was generated</h3>
          <ul>
            {whyGen.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </>
      ) : (
        <p style={{ color: "var(--muted)", fontSize: 12 }}>No passed-rule text stored on this row.</p>
      )}
      {terminal || whyClosed.length ? (
        <>
          <h3>{signal.status === "CANDIDATE" ? "Why it is not a trade yet" : `Why ${signal.status}`}</h3>
          {whyClosed.length ? (
            <ul>
              {whyClosed.map((x) => (
                <li key={x} className="down">
                  {x}
                </li>
              ))}
            </ul>
          ) : (
            <p style={{ color: "var(--muted)", fontSize: 12 }}>Status {signal.status}, but no fail text on the payload.</p>
          )}
        </>
      ) : null}
      {warnings.length ? (
        <>
          <h3>Warnings</h3>
          <ul>
            {warnings.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </>
      ) : null}
      {signal.id ? (
        <p style={{ fontSize: 12, margin: "8px 0 0" }}>
          <a href={`/signals/${signal.id}`}>Open full signal timeline</a>
        </p>
      ) : null}
    </div>
  );
}

export type ChartRangeSelect = {
  startIdx: number;
  endIdx: number;
  startTs: number;
  endTs: number;
};

export type TradeSpan = { startTs: number; endTs: number; win: boolean | null };
export type InitialRange = { startTs: number; endTs: number; paddingBars?: number };

export function PriceChart({
  candles,
  signals = [],
  focusId,
  height = 380,
  series = [],
  srLevels = [],
  markers = [],
  showStory = true,
  onRangeSelect,
  tradeSpan,
  initialRange,
}: {
  candles: Candle[];
  signals?: SignalOverlay[];
  focusId?: string;
  height?: number;
  series?: { id: string; color: string; values: (number | null)[] }[];
  srLevels?: { price: number; label: string; color: string }[];
  markers?: ChartMarker[];
  showStory?: boolean;
  /** Fired when user finishes a Range / Alt-drag time selection. */
  onRangeSelect?: (range: ChartRangeSelect) => void;
  /** Win/loss-colored shaded band between two timestamps (a closed trade's open→close window). */
  tradeSpan?: TradeSpan;
  /** Center the initial viewport on this timestamp range instead of the default (most-recent-N-bars) viewport. */
  initialRange?: InitialRange;
}) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const dragRef = useRef<DragState | null>(null);
  const dragMovedRef = useRef(false);
  const viewRef = useRef<ChartViewport>({ start: 0, count: 80 });
  const prevLenRef = useRef(0);
  const [width, setWidth] = useState(640);
  const [hover, setHover] = useState<number | null>(null);
  const [picked, setPicked] = useState<string | undefined>(focusId);
  const [pickedNews, setPickedNews] = useState<ChartMarker | null>(null);
  const [view, setView] = useState<ChartViewport>({ start: 0, count: 80 });
  const [dragging, setDragging] = useState(false);
  const [rangeMode, setRangeMode] = useState(false);
  const [rangeDrag, setRangeDrag] = useState<{ x0: number; x1: number } | null>(null);
  const [rangeLabel, setRangeLabel] = useState<string | null>(null);
  const [chartHover, setChartHover] = useState(false);

  useEffect(() => {
    setPicked(focusId);
  }, [focusId]);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const apply = () => setWidth(Math.max(320, el.clientWidth));
    apply();
    const ro = new ResizeObserver(apply);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const n = candles.length;
    if (n < 2) return;
    const prev = prevLenRef.current;
    if (prev < 2) {
      if (initialRange) {
        const times = candles.map((c) => c.t);
        const startIdx = nearestIndex(times, eventToMs(initialRange.startTs) ?? initialRange.startTs);
        const endIdx = nearestIndex(times, eventToMs(initialRange.endTs) ?? initialRange.endTs);
        const lo = Math.min(startIdx, endIdx);
        const hi = Math.max(startIdx, endIdx);
        const padding = initialRange.paddingBars ?? Math.max(20, hi - lo);
        setView(viewportFromBarRange(n, lo - padding, hi + padding));
      } else {
        setView(defaultViewport(n));
      }
    } else {
      setView((v) => {
        const stickEnd = isViewAtEnd(prev, v) || prev === n;
        const clamped = clampViewport(n, v);
        if (stickEnd && n > prev) {
          return clampViewport(n, { start: n - clamped.count, count: clamped.count });
        }
        return clamped;
      });
    }
    prevLenRef.current = n;
  }, [candles]);

  const focus = useMemo(() => {
    if (!signals.length) return undefined;
    return signals.find((s) => s.id && s.id === picked) || signals.find((s) => s.id && s.id === focusId) || signals[0];
  }, [signals, picked, focusId]);

  const [palette, setPalette] = useState(0);
  useEffect(() => {
    const obs = new MutationObserver(() => setPalette((n) => n + 1));
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => obs.disconnect();
  }, []);

  const n = candles.length;
  const clampedView = useMemo(() => clampViewport(n, view), [n, view]);
  viewRef.current = clampedView;

  const resetView = useCallback(() => {
    setView(defaultViewport(candles.length));
  }, [candles.length]);

  const zoom = useCallback(
    (factor: number, anchorRatio = 0.5) => {
      if (candles.length < 2) return;
      setView((v) => zoomViewport(candles.length, v, factor, anchorRatio));
    },
    [candles.length],
  );

  const pan = useCallback(
    (deltaBars: number) => {
      if (candles.length < 2) return;
      setView((v) => panViewport(candles.length, v, deltaBars));
    },
    [candles.length],
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const t = chartTheme();
    const UP = t.up;
    const DOWN = t.down;
    const MUTED = t.muted;
    const GRID = withAlpha(t.line, 0.35);
    const ENTRY = t.accent;
    const levels = levelsFor(focus, t);
    ctx.fillStyle = t.bg;
    ctx.fillRect(0, 0, width, height);

    if (candles.length < 2) {
      ctx.fillStyle = MUTED;
      ctx.font = CHART_FONT;
      ctx.fillText("No candles yet — wait for klines, then refresh.", 16, height / 2);
      return;
    }

    const { start: vStart, count: vCount } = clampedView;
    const visible = candles.slice(vStart, vStart + vCount);
    const padL = CHART_PAD_L;
    const padR = CHART_PAD_R;
    const plotW = width - padL - padR;
    const plotH = height - PAD_T - PAD_B - VOL_H;
    const times = candles.map((c) => c.t);
    const extraPx = [
      ...levels.map((l) => l.price),
      ...srLevels.map((l) => l.price),
      ...series.flatMap((s) => s.values.slice(vStart, vStart + vCount).filter((v): v is number => v != null)),
    ];
    const prices = visible.flatMap((c) => [c.h, c.l]).concat(extraPx);
    let lo = Math.min(...prices);
    let hi = Math.max(...prices);
    const span = hi - lo || lo * 0.01 || 1;
    lo -= span * 0.06;
    hi += span * 0.06;
    const maxVol = Math.max(...visible.map((c) => c.v), 1e-9);
    const slot = plotW / vCount;
    const xAt = (localI: number) => padL + (localI + 0.5) * slot;
    const yAt = (p: number) => PAD_T + ((hi - p) / (hi - lo)) * plotH;
    const inView = (globalI: number) => globalI >= vStart && globalI < vStart + vCount;
    const localI = (globalI: number) => globalI - vStart;

    ctx.strokeStyle = GRID;
    ctx.lineWidth = 1;
    for (let g = 0; g <= 4; g++) {
      const y = PAD_T + (plotH * g) / 4;
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(padL + plotW, y);
      ctx.stroke();
      const px = hi - ((hi - lo) * g) / 4;
      ctx.fillStyle = MUTED;
      ctx.font = CHART_FONT_SM;
      ctx.textAlign = "left";
      ctx.fillText(fmtPrice(px), padL + plotW + 6, y + 3);
    }

    if (tradeSpan) {
      const startMs = eventToMs(tradeSpan.startTs) ?? tradeSpan.startTs;
      const endMs = eventToMs(tradeSpan.endTs) ?? tradeSpan.endTs;
      const startI = nearestIndex(times, startMs);
      const endI = nearestIndex(times, endMs);
      const loI = Math.min(startI, endI);
      const hiI = Math.max(startI, endI);
      if (inView(loI) || inView(hiI) || (loI <= vStart && hiI >= vStart + vCount)) {
        const x0 = xAt(localI(Math.max(loI, vStart))) - slot / 2;
        const x1 = xAt(localI(Math.min(hiI, vStart + vCount - 1))) + slot / 2;
        const bandColor = tradeSpan.win === true ? UP : tradeSpan.win === false ? DOWN : t.text;
        ctx.fillStyle = withAlpha(bandColor, 0.1);
        ctx.fillRect(x0, PAD_T, Math.max(1, x1 - x0), plotH);
      }
    }

    for (const lv of srLevels) {
      const y = yAt(lv.price);
      ctx.strokeStyle = lv.color;
      ctx.globalAlpha = 0.45;
      ctx.setLineDash([2, 4]);
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(padL + plotW, y);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
      ctx.fillStyle = lv.color;
      ctx.font = CHART_FONT_SM;
      ctx.textAlign = "left";
      ctx.fillText(`${lv.label} ${fmtPrice(lv.price)}`, padL + plotW + 6, y + 3);
    }

    for (const lv of levels) {
      const y = yAt(lv.price);
      ctx.strokeStyle = lv.color;
      ctx.setLineDash([5, 4]);
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(padL + plotW, y);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = lv.color;
      ctx.font = CHART_FONT_SM;
      ctx.textAlign = "left";
      ctx.fillText(`${lv.label} ${fmtPrice(lv.price)}`, padL + plotW + 6, y + 3);
    }

    visible.forEach((c, i) => {
      const x = xAt(i);
      const up = c.c >= c.o;
      ctx.strokeStyle = up ? UP : DOWN;
      ctx.fillStyle = up ? UP : t.bg;
      ctx.beginPath();
      ctx.moveTo(x, yAt(c.h));
      ctx.lineTo(x, yAt(c.l));
      ctx.stroke();
      const y1 = yAt(Math.max(c.o, c.c));
      const y2 = yAt(Math.min(c.o, c.c));
      const bw = Math.max(1, slot * 0.62);
      ctx.fillRect(x - bw / 2, y1, bw, Math.max(1, y2 - y1));
      if (!up) {
        ctx.strokeRect(x - bw / 2, y1, bw, Math.max(1, y2 - y1));
      }
      const vh = (c.v / maxVol) * (VOL_H - 8);
      ctx.globalAlpha = 0.45;
      ctx.fillRect(x - bw / 2, height - PAD_B - vh, bw, vh);
      ctx.globalAlpha = 1;
    });

    for (const s of series) {
      ctx.strokeStyle = s.color;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      let started = false;
      for (let i = vStart; i < vStart + vCount; i++) {
        const v = s.values[i];
        if (v == null) continue;
        const x = xAt(localI(i));
        const y = yAt(v);
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else {
          ctx.lineTo(x, y);
        }
      }
      if (started) ctx.stroke();
      ctx.lineWidth = 1;
    }

    signals.forEach((s) => {
      const ts = eventToMs(s.triggerTime) ?? eventToMs(s.createdAt);
      if (ts == null) return;
      const gi = nearestIndex(times, ts);
      if (!inView(gi)) return;
      const x = xAt(localI(gi));
      const long = String(s.direction || "LONG") === "LONG";
      const y = yAt(candles[gi].l) + (long ? 10 : -10);
      ctx.fillStyle = long ? UP : DOWN;
      ctx.beginPath();
      if (long) {
        ctx.moveTo(x, y - 9);
        ctx.lineTo(x - 6, y + 4);
        ctx.lineTo(x + 6, y + 4);
      } else {
        ctx.moveTo(x, y + 9);
        ctx.lineTo(x - 6, y - 4);
        ctx.lineTo(x + 6, y - 4);
      }
      ctx.closePath();
      ctx.fill();
      if (s.id && s.id === focus?.id) {
        ctx.strokeStyle = ENTRY;
        ctx.stroke();
      }
    });

    for (const mk of markers) {
      const t = eventToMs(mk.ts);
      if (t == null) continue;
      const gi = nearestIndex(times, t);
      if (!inView(gi)) continue;
      const x = xAt(localI(gi));
      const color = mk.color || ENTRY;
      const y = mk.price && Number.isFinite(mk.price) ? yAt(mk.price) : yAt(candles[gi].h) - 12;
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = 1.4;
      if (mk.shape === "cross") {
        ctx.beginPath();
        ctx.moveTo(x - 5, y - 5);
        ctx.lineTo(x + 5, y + 5);
        ctx.moveTo(x + 5, y - 5);
        ctx.lineTo(x - 5, y + 5);
        ctx.stroke();
      } else if (mk.shape === "up" || mk.shape === "down") {
        const up = mk.shape === "up";
        ctx.beginPath();
        ctx.moveTo(x, up ? y - 7 : y + 7);
        ctx.lineTo(x - 5, up ? y + 3 : y - 3);
        ctx.lineTo(x + 5, up ? y + 3 : y - 3);
        ctx.closePath();
        ctx.fill();
      } else {
        ctx.beginPath();
        ctx.arc(x, y, 3.5, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.lineWidth = 1;
      if (mk.label) {
        ctx.font = CHART_FONT_SM;
        ctx.textAlign = "center";
        ctx.fillText(mk.label, x, y - 9);
        ctx.textAlign = "left";
      }
    }

    const hiIdx = hover != null && hover >= vStart && hover < vStart + vCount ? hover : vStart + vCount - 1;
    const hc = candles[hiIdx];
    ctx.strokeStyle = withAlpha(t.text, 0.25);
    ctx.beginPath();
    ctx.moveTo(xAt(localI(hiIdx)), PAD_T);
    ctx.lineTo(xAt(localI(hiIdx)), PAD_T + plotH);
    ctx.stroke();
    ctx.fillStyle = t.text;
    ctx.font = CHART_FONT;
    ctx.textAlign = "left";
    const dir = hc.c >= hc.o ? "+" : "";
    const extra = series
      .map((s) => {
        const v = s.values[hiIdx];
        return v == null ? "" : `  ${s.id} ${fmtPrice(v)}`;
      })
      .join("");
    ctx.fillText(
      `${fmtTime(hc.t)}  O ${fmtPrice(hc.o)}  H ${fmtPrice(hc.h)}  L ${fmtPrice(hc.l)}  C ${fmtPrice(hc.c)}  ${dir}${(((hc.c - hc.o) / hc.o) * 100).toFixed(2)}%${extra}`,
      padL,
      12,
    );
    ctx.fillStyle = MUTED;
    ctx.font = CHART_FONT_SM;
    ctx.fillText(fmtTime(visible[0].t), padL, height - 6);
    ctx.textAlign = "right";
    ctx.fillText(fmtTime(visible[visible.length - 1].t), padL + plotW, height - 6);

    if (rangeDrag) {
      const x1 = Math.min(rangeDrag.x0, rangeDrag.x1);
      const x2 = Math.max(rangeDrag.x0, rangeDrag.x1);
      if (x2 - x1 > 2) {
        ctx.fillStyle = withAlpha(t.accent, 0.14);
        ctx.fillRect(x1, PAD_T, x2 - x1, plotH + VOL_H);
        ctx.strokeStyle = ENTRY;
        ctx.lineWidth = 1.5;
        ctx.setLineDash([4, 3]);
        ctx.strokeRect(x1 + 0.5, PAD_T + 0.5, x2 - x1 - 1, plotH + VOL_H - 1);
        ctx.setLineDash([]);
        ctx.lineWidth = 1;
        const i0 = barIndicesFromClientX(n, clampedView, width, padL + x1, 0);
        const i1 = barIndicesFromClientX(n, clampedView, width, padL + x2, 0);
        const a = Math.min(i0, i1);
        const b = Math.max(i0, i1);
        ctx.fillStyle = ENTRY;
        ctx.font = CHART_FONT_SM;
        ctx.textAlign = "center";
        ctx.fillText(`${fmtTime(candles[a].t)} – ${fmtTime(candles[b].t)}`, (x1 + x2) / 2, height - 8);
        ctx.textAlign = "left";
      }
    }
  }, [candles, width, height, hover, signals, focus, series, srLevels, markers, clampedView, rangeDrag, palette]);

  const applyWheel = useCallback((clientX: number, rectLeft: number, cssWidth: number, ev: WheelEvent) => {
    if (candles.length < 2) return;
    const v = viewRef.current;
    const anchor = cssWidth > 0 ? Math.min(1, Math.max(0, (clientX - rectLeft - CHART_PAD_L) / plotWidth(cssWidth))) : 0.5;
    if (ev.shiftKey || Math.abs(ev.deltaX) > Math.abs(ev.deltaY)) {
      const plotW = plotWidth(cssWidth);
      const delta = deltaBarsFromDrag(plotW, v.count, ev.deltaX + ev.deltaY);
      if (delta !== 0) setView(panViewport(candles.length, v, delta));
      return;
    }
    if (ev.deltaY < 0) setView(zoomViewport(candles.length, v, ZOOM_IN, anchor));
    else if (ev.deltaY > 0) setView(zoomViewport(candles.length, v, ZOOM_OUT, anchor));
  }, [candles.length]);

  useEffect(() => {
    const wrap = wrapRef.current;
    if (!wrap) return;
    const onWheel = (ev: WheelEvent) => {
      if (!chartHover || candles.length < 2) return;
      ev.preventDefault();
      ev.stopPropagation();
      const rect = wrap.getBoundingClientRect();
      applyWheel(ev.clientX, rect.left, rect.width, ev);
    };
    wrap.addEventListener("wheel", onWheel, { passive: false });
    return () => wrap.removeEventListener("wheel", onWheel);
  }, [chartHover, candles.length, applyWheel]);

  function indexFromEvent(ev: MouseEvent<HTMLCanvasElement>): number | null {
    const rect = ev.currentTarget.getBoundingClientRect();
    return barIndexAtX(candles.length, clampedView, rect.width, ev.clientX, rect.left);
  }

  function onPointerDown(ev: MouseEvent<HTMLCanvasElement>) {
    if (candles.length < 2 || ev.button !== 0) return;
    dragMovedRef.current = false;
    const rect = ev.currentTarget.getBoundingClientRect();
    const useRange = rangeMode || ev.altKey;
    if (useRange) {
      const x = plotX(ev.clientX, rect.left, rect.width);
      dragRef.current = { mode: "range", x0: x, x1: x, rectLeft: rect.left, cssWidth: rect.width };
      setRangeDrag({ x0: x, x1: x });
      setDragging(true);
      return;
    }
    dragRef.current = { mode: "pan", x0: ev.clientX, start0: clampedView.start };
    setDragging(true);
  }

  function onPointerMove(ev: MouseEvent<HTMLCanvasElement>) {
    setHover(indexFromEvent(ev));
    const drag = dragRef.current;
    if (!drag || candles.length < 2) return;
    const rect = ev.currentTarget.getBoundingClientRect();
    if (drag.mode === "range") {
      const x = plotX(ev.clientX, rect.left, rect.width);
      if (Math.abs(x - drag.x0) > 3) dragMovedRef.current = true;
      dragRef.current = { ...drag, x1: x };
      setRangeDrag({ x0: drag.x0, x1: x });
      return;
    }
    if (Math.abs(ev.clientX - drag.x0) > 3) dragMovedRef.current = true;
    const plotW = plotWidth(rect.width);
    const delta = deltaBarsFromDrag(plotW, clampedView.count, ev.clientX - drag.x0);
    if (delta !== 0) {
      setView(clampViewport(candles.length, { start: drag.start0 + delta, count: clampedView.count }));
    }
  }

  function endDrag(ev?: MouseEvent<HTMLCanvasElement>) {
    const drag = dragRef.current;
    if (drag?.mode === "range" && ev && candles.length >= 2) {
      const rect = ev.currentTarget.getBoundingClientRect();
      const x1 = plotX(ev.clientX, rect.left, rect.width);
      const w = Math.abs(x1 - drag.x0);
      if (w > 8) {
        const idx0 = barIndicesFromClientX(candles.length, clampedView, rect.width, rect.left + drag.x0, rect.left);
        const idx1 = barIndicesFromClientX(candles.length, clampedView, rect.width, rect.left + x1, rect.left);
        const next = viewportFromBarRange(candles.length, idx0, idx1);
        setView(next);
        const a = Math.min(idx0, idx1);
        const b = Math.max(idx0, idx1);
        setRangeLabel(`${fmtTime(candles[a].t)} → ${fmtTime(candles[b].t)}`);
        onRangeSelect?.({
          startIdx: a,
          endIdx: b,
          startTs: candles[a].t,
          endTs: candles[b].t,
        });
      }
    }
    dragRef.current = null;
    setRangeDrag(null);
    setDragging(false);
  }

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.target instanceof HTMLInputElement || ev.target instanceof HTMLTextAreaElement || ev.target instanceof HTMLSelectElement) {
        return;
      }
      if (ev.key === "+" || ev.key === "=") {
        ev.preventDefault();
        zoom(ZOOM_IN);
      } else if (ev.key === "-") {
        ev.preventDefault();
        zoom(ZOOM_OUT);
      } else if (ev.key === "ArrowLeft") {
        ev.preventDefault();
        pan(ev.shiftKey ? -10 : -3);
      } else if (ev.key === "ArrowRight") {
        ev.preventDefault();
        pan(ev.shiftKey ? 10 : 3);
      } else if (ev.key === "Home" || ev.key === "0") {
        ev.preventDefault();
        resetView();
      } else if (ev.key === "r" || ev.key === "R") {
        setRangeMode((m) => !m);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [zoom, pan, resetView]);

  const canPanLeft = clampedView.start > 0;
  const canPanRight = clampedView.start + clampedView.count < candles.length;
  const canZoomIn = clampedView.count > 12;
  const canZoomOut = clampedView.count < candles.length;

  return (
    <div
      className={`chart-wrap${chartHover ? " chart-hover" : ""}`}
      ref={wrapRef}
      onMouseEnter={() => setChartHover(true)}
      onMouseLeave={() => {
        setChartHover(false);
        endDrag();
        setHover(null);
      }}
    >
      <div className="chart-toolbar">
        <button type="button" title="Zoom in (+)" disabled={!canZoomIn} onClick={() => zoom(ZOOM_IN)}>
          +
        </button>
        <button type="button" title="Zoom out (−)" disabled={!canZoomOut} onClick={() => zoom(ZOOM_OUT)}>
          −
        </button>
        <button type="button" title="Reset view (0)" onClick={resetView}>
          Reset
        </button>
        <button
          type="button"
          className={rangeMode ? "primary" : ""}
          title="Drag on chart to select time range (R). Alt+drag works anytime."
          onClick={() => setRangeMode((m) => !m)}
        >
          Range
        </button>
        <button type="button" title="Pan left (←)" disabled={!canPanLeft} onClick={() => pan(-Math.max(3, Math.round(clampedView.count * 0.15)))}>
          ←
        </button>
        <button type="button" title="Pan right (→)" disabled={!canPanRight} onClick={() => pan(Math.max(3, Math.round(clampedView.count * 0.15)))}>
          →
        </button>
        {rangeLabel ? <span className="chart-range-badge">{rangeLabel}</span> : null}
        <span className="chart-toolbar-hint">
          Wheel zoom · drag pan · Range drag selects time · Alt+drag range · no page scroll over chart
          {candles.length >= 2 ? ` · ${clampedView.count}/${candles.length} bars` : ""}
        </span>
      </div>
      <canvas
        ref={canvasRef}
        className={dragging ? (rangeMode || rangeDrag ? "chart-range-select" : "chart-dragging") : rangeMode ? "chart-range-select" : undefined}
        height={height}
        onMouseDown={onPointerDown}
        onMouseMove={onPointerMove}
        onMouseUp={(e) => endDrag(e)}
        onMouseLeave={() => {
          endDrag();
          setHover(null);
        }}
        onDoubleClick={resetView}
        onClick={(e) => {
          if (dragMovedRef.current) return;
          const i = indexFromEvent(e);
          if (i == null) return;
          const t = candles[i].t;
          const newsHit = markers.find((mk) => {
            const ts = mk.ts < 1e11 ? mk.ts * 1000 : mk.ts;
            return Math.abs(ts - t) < 30 * 60 * 1000 && (mk.kind === "NEWS" || mk.title);
          });
          if (newsHit) setPickedNews(newsHit);
          let best: SignalOverlay | undefined;
          let dist = Infinity;
          for (const s of signals) {
            const ts = eventToMs(s.triggerTime) ?? eventToMs(s.createdAt);
            if (ts == null) continue;
            const d = Math.abs(ts - t);
            if (d < dist) {
              dist = d;
              best = s;
            }
          }
          if (best?.id && dist < 6 * 3600 * 1000) setPicked(best.id);
        }}
      />
      {signals.length ? (
        <div className="chart-legend">
          {signals.slice(0, 8).map((s) => (
            <button
              key={s.id || `${s.createdAt}-${s.direction}`}
              className={s.id && s.id === focus?.id ? "primary" : ""}
              type="button"
              onClick={() => setPicked(s.id)}
            >
              {s.direction} {s.status}
              {s.label ? ` · ${s.label}` : ""}
              {s.description?.generatedAtIso ? ` · ${formatClock(s.description.generatedAtIso)}` : ""}
            </button>
          ))}
        </div>
      ) : (
        <p style={{ color: "var(--muted)", fontSize: 12, margin: "8px 0 0" }}>No signal overlay on this view yet.</p>
      )}
      {pickedNews ? (
        <div className="card" style={{ marginTop: 8, fontSize: 13 }}>
          <b>{pickedNews.title || pickedNews.label}</b>
          <p style={{ color: "var(--muted)", margin: "4px 0 0" }}>
            {pickedNews.event} · {pickedNews.direction} · impact {pickedNews.impact ?? "—"} · confidence {pickedNews.confidence ?? "—"}
          </p>
          {pickedNews.newsId ? (
            <p style={{ margin: "4px 0 0" }}>
              <a href={`/news?id=${pickedNews.newsId}`}>Open news details</a>
            </p>
          ) : null}
        </div>
      ) : null}
      {focus && showStory ? <SignalStory signal={focus} /> : null}
    </div>
  );
}
