"use client";

import { useEffect, useMemo, useState } from "react";
import { chartTheme, withAlpha } from "@/lib/chartTheme";

export type CandleDirection = "BULLISH" | "BEARISH" | "FLAT";
export type CandleShape = "HAMMER_SHAPE" | "INVERTED_HAMMER_SHAPE" | "DOJI" | "NORMAL";
export type CandleTrendContext = "TREND_UP" | "TREND_DOWN" | "RANGE" | "UNKNOWN";
export type CandleLabel = "HAMMER" | "HANGING_MAN" | "INVERTED_HAMMER" | "SHOOTING_STAR" | null;

export type RollingPoint = {
  changeRate: number | null;
  anomalyRatio: number | null;
  volumeAnomalyRatio: number | null;
  streak: number;
  direction: CandleDirection;
  bodyPct: number;
  upperShadowPct: number;
  lowerShadowPct: number;
  upperToBody: number | null;
  lowerToBody: number | null;
  totalShadowToBody: number | null;
  isDoji: boolean;
  shape: CandleShape;
  trendContext: CandleTrendContext;
  label: CandleLabel;
};

export type RollingTimeframe = {
  sampleSize: number;
  points: RollingPoint[];
  streak: { current: number; best: number; direction: string | null };
} | null;

export type RollingResponse = {
  symbol: string;
  window: number;
  timeframes: Record<string, RollingTimeframe>;
};

type Mode = "price" | "volume";

/** A candle's shape "matched" something worth flagging — anything but a plain NORMAL body.
 * DOJI included: it's a real, distinct shape finding, not noise. */
function shapeMatched(p: RollingPoint): boolean {
  return p.shape !== "NORMAL";
}

const ROLLING_TF_ORDER = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "3h", "4h", "6h", "8h", "12h", "1d"];
const MINI_W = 220;
const MINI_H = 70;
const MINI_PAD = 6;
const EXPANDED_W = 880;
const EXPANDED_H = 300;
const EXPANDED_PAD = 34;

function modeLabel(mode: Mode): string {
  return mode === "price" ? "Rolling price change-rate" : "Rolling volume anomaly ratio";
}

/** Bars for one (timeframe, mode) series. Shared by the mini card and the expanded modal so
 * the two views can never drift — only size/interactivity differ. */
function RollingBars({
  tfData,
  mode,
  width,
  height,
  pad,
  interactive,
}: {
  tfData: RollingTimeframe;
  mode: Mode;
  width: number;
  height: number;
  pad: number;
  interactive?: boolean;
}) {
  const t = chartTheme();
  const [hover, setHover] = useState<number | null>(null);
  if (!tfData || tfData.sampleSize === 0) return null;

  const pts = tfData.points;
  const n = pts.length;
  const vals = mode === "price" ? pts.map((p) => p.changeRate ?? 0) : pts.map((p) => p.volumeAnomalyRatio ?? 0);
  const maxAbs = Math.max(1e-9, ...vals.map((v) => Math.abs(v)));
  const min = mode === "price" ? -maxAbs : 0;
  const max = mode === "price" ? maxAbs : Math.max(1e-9, ...vals);
  const range = max - min || 1e-9;
  const x = (i: number) => pad + (i / Math.max(1, n - 1)) * (width - 2 * pad);
  const y = (v: number) => pad + (1 - (v - min) / range) * (height - 2 * pad);
  const zeroY = y(mode === "price" ? 0 : min);
  const barW = Math.max(1, (width - 2 * pad) / n - 1);
  const hi = interactive && hover != null ? Math.max(0, Math.min(n - 1, hover)) : null;
  const hp = hi != null ? pts[hi] : null;

  return (
    <div className={interactive ? "eq-wrap" : undefined}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        height={height}
        role="img"
        aria-label={`rolling ${mode} series`}
        onMouseMove={
          interactive
            ? (e) => {
                const box = e.currentTarget.getBoundingClientRect();
                const relX = ((e.clientX - box.left) / box.width) * width;
                const idx = Math.round(((relX - pad) / Math.max(1, width - 2 * pad)) * (n - 1));
                setHover(idx);
              }
            : undefined
        }
        onMouseLeave={interactive ? () => setHover(null) : undefined}
      >
        <line x1={pad} x2={width - pad} y1={zeroY} y2={zeroY} stroke={t.line} strokeWidth={1} />
        {interactive ? (
          <>
            <text x={2} y={pad + 4} fill={t.muted} fontSize="10">
              {mode === "price" ? `+${(max * 100).toFixed(2)}%` : max.toFixed(2)}
            </text>
            <text x={2} y={height - pad} fill={t.muted} fontSize="10">
              {mode === "price" ? `${(min * 100).toFixed(2)}%` : min.toFixed(2)}
            </text>
          </>
        ) : null}
        {pts.map((p, i) => {
          const v = mode === "price" ? p.changeRate ?? 0 : p.volumeAnomalyRatio ?? 0;
          const active = p.streak > 0;
          const color = mode === "price" ? (v >= 0 ? t.up : t.down) : active ? t.accent : t.muted;
          const yy = y(v);
          const barTop = Math.min(yy, zeroY);
          const barH = Math.max(1, Math.abs(yy - zeroY));
          const dimmed = hi != null && hi !== i;
          return (
            <rect
              key={i}
              x={x(i) - barW / 2}
              y={barTop}
              width={barW}
              height={barH}
              fill={active ? color : withAlpha(color, 0.55)}
              opacity={dimmed ? 0.35 : 1}
            />
          );
        })}
        {hi != null ? <line x1={x(hi)} x2={x(hi)} y1={pad} y2={height - pad} stroke={t.line} /> : null}
      </svg>
      {interactive && hp ? (
        <div className="eq-tip" style={{ left: pad, top: 4 }}>
          #{hi} · change {((hp.changeRate ?? 0) * 100).toFixed(3)}%
          {hp.anomalyRatio != null ? ` · anomaly ${hp.anomalyRatio.toFixed(2)}×` : ""}
          {hp.volumeAnomalyRatio != null ? ` · vol ${hp.volumeAnomalyRatio.toFixed(2)}×` : ""} · streak {hp.streak}
        </div>
      ) : null}
    </div>
  );
}

function MiniChart({
  tf,
  tfData,
  mode,
  onOpen,
}: {
  tf: string;
  tfData: RollingTimeframe;
  mode: Mode;
  onOpen: (tf: string, mode: Mode) => void;
}) {
  const t = chartTheme();
  if (!tfData || tfData.sampleSize === 0) {
    return (
      <div className="card" style={{ padding: "var(--space-6)" }}>
        <div style={{ fontSize: 11, color: t.muted, marginBottom: "var(--space-3)" }}>{tf}</div>
        <div style={{ fontSize: 10, color: t.muted }}>no data</div>
      </div>
    );
  }
  return (
    <div
      className="card rolling-card"
      style={{ padding: "var(--space-6)" }}
      role="button"
      tabIndex={0}
      onClick={() => onOpen(tf, mode)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") onOpen(tf, mode);
      }}
      title="Click to expand"
    >
      <div style={{ fontSize: 11, color: t.muted, marginBottom: "var(--space-3)" }}>
        {tf} · n={tfData.sampleSize}
        {tfData.streak.current > 0 ? ` · streak ${tfData.streak.current}` : ""}
      </div>
      <RollingBars tfData={tfData} mode={mode} width={MINI_W} height={MINI_H} pad={MINI_PAD} />
    </div>
  );
}

function RollingModal({
  tf,
  mode,
  tfData,
  onClose,
}: {
  tf: string;
  mode: Mode;
  tfData: RollingTimeframe;
  onClose: () => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  if (!tfData) return null;
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="toolbar" style={{ justifyContent: "space-between", marginBottom: "var(--space-6)" }}>
          <h4 style={{ margin: 0 }}>
            {tf} · {modeLabel(mode)} · n={tfData.sampleSize}
            {tfData.streak.current > 0 ? ` · streak ${tfData.streak.current} (${tfData.streak.direction ?? "—"})` : ""}
          </h4>
          <button type="button" onClick={onClose}>
            Close ✕
          </button>
        </div>
        <RollingBars tfData={tfData} mode={mode} width={EXPANDED_W} height={EXPANDED_H} pad={EXPANDED_PAD} interactive />
      </div>
    </div>
  );
}

const SHAPE_MARKER_COLOR: Record<string, string> = {
  DOJI: "#c9a227",
  HAMMER_SHAPE: "#4c9f70",
  INVERTED_HAMMER_SHAPE: "#c96b4c",
};

/** Candle-shape series — a separate rendering path from RollingBars/MiniChart/RollingModal
 * above (never reused for "shape" mode) so price/volume stay byte-identical. Each candle is a
 * bar sized by bodyPct, colored by direction; a matched shape (isDoji or a hammer/inverted-
 * hammer shape) gets a marker above it. */
function ShapeBars({
  tfData,
  width,
  height,
  pad,
  interactive,
}: {
  tfData: RollingTimeframe;
  width: number;
  height: number;
  pad: number;
  interactive?: boolean;
}) {
  const t = chartTheme();
  const [hover, setHover] = useState<number | null>(null);
  if (!tfData || tfData.sampleSize === 0) return null;

  const pts = tfData.points;
  const n = pts.length;
  const x = (i: number) => pad + (i / Math.max(1, n - 1)) * (width - 2 * pad);
  const baseY = height - pad;
  const barH = (bodyPct: number) => Math.max(1, bodyPct * (height - 2 * pad - 10));
  const barW = Math.max(1, (width - 2 * pad) / n - 1);
  const hi = interactive && hover != null ? Math.max(0, Math.min(n - 1, hover)) : null;
  const hp = hi != null ? pts[hi] : null;

  return (
    <div className={interactive ? "eq-wrap" : undefined}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        height={height}
        role="img"
        aria-label="rolling shape series"
        onMouseMove={
          interactive
            ? (e) => {
                const box = e.currentTarget.getBoundingClientRect();
                const relX = ((e.clientX - box.left) / box.width) * width;
                const idx = Math.round(((relX - pad) / Math.max(1, width - 2 * pad)) * (n - 1));
                setHover(idx);
              }
            : undefined
        }
        onMouseLeave={interactive ? () => setHover(null) : undefined}
      >
        <line x1={pad} x2={width - pad} y1={baseY} y2={baseY} stroke={t.line} strokeWidth={1} />
        {pts.map((p, i) => {
          const color = p.direction === "BULLISH" ? t.up : p.direction === "BEARISH" ? t.down : t.muted;
          const h = barH(p.bodyPct);
          const dimmed = hi != null && hi !== i;
          const matched = shapeMatched(p);
          return (
            <g key={i} opacity={dimmed ? 0.35 : 1}>
              <rect x={x(i) - barW / 2} y={baseY - h} width={barW} height={h} fill={color} />
              {matched ? (
                <circle cx={x(i)} cy={baseY - h - 6} r={3} fill={SHAPE_MARKER_COLOR[p.shape] || t.accent} />
              ) : null}
            </g>
          );
        })}
        {hi != null ? <line x1={x(hi)} x2={x(hi)} y1={pad} y2={height - pad} stroke={t.line} /> : null}
      </svg>
      {interactive && hp ? (
        <div className="eq-tip" style={{ left: pad, top: 4 }}>
          #{hi} · {hp.direction} · body {(hp.bodyPct * 100).toFixed(1)}%
          {hp.isDoji
            ? " · DOJI (ratio undefined)"
            : ` · shadow:body ${hp.totalShadowToBody != null ? hp.totalShadowToBody.toFixed(2) : "—"}×`}
          {" · shape "}
          {hp.shape}
          {" · trend "}
          {hp.trendContext}
          {hp.label ? ` · ${hp.label}` : ""}
        </div>
      ) : null}
    </div>
  );
}

function ShapeMiniChart({ tf, tfData, onOpen }: { tf: string; tfData: RollingTimeframe; onOpen: (tf: string) => void }) {
  const t = chartTheme();
  if (!tfData || tfData.sampleSize === 0) {
    return (
      <div className="card" style={{ padding: "var(--space-6)" }}>
        <div style={{ fontSize: 11, color: t.muted, marginBottom: "var(--space-3)" }}>{tf}</div>
        <div style={{ fontSize: 10, color: t.muted }}>no data</div>
      </div>
    );
  }
  const matches = tfData.points.filter(shapeMatched).length;
  return (
    <div
      className="card rolling-card"
      style={{ padding: "var(--space-6)" }}
      role="button"
      tabIndex={0}
      onClick={() => onOpen(tf)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") onOpen(tf);
      }}
      title="Click to expand"
    >
      <div style={{ fontSize: 11, color: t.muted, marginBottom: "var(--space-3)" }}>
        {tf} · n={tfData.sampleSize} · {matches} match{matches === 1 ? "" : "es"}
      </div>
      <ShapeBars tfData={tfData} width={MINI_W} height={MINI_H} pad={MINI_PAD} />
    </div>
  );
}

function ShapeModal({ tf, tfData, onClose }: { tf: string; tfData: RollingTimeframe; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  if (!tfData) return null;
  const matches = tfData.points.filter(shapeMatched).length;
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="toolbar" style={{ justifyContent: "space-between", marginBottom: "var(--space-6)" }}>
          <h4 style={{ margin: 0 }}>
            {tf} · Candle shape · n={tfData.sampleSize} · {matches} match{matches === 1 ? "" : "es"}
          </h4>
          <button type="button" onClick={onClose}>
            Close ✕
          </button>
        </div>
        <ShapeBars tfData={tfData} width={EXPANDED_W} height={EXPANDED_H} pad={EXPANDED_PAD} interactive />
      </div>
    </div>
  );
}

/** Small-multiples: one compact chart per timeframe, own x-axis each — never a shared axis
 * across wildly different point densities (rejected in design discussion as unreadable).
 * Click any card to open the same series larger, with per-bar hover detail. */
export function RollingActivityGrid({ data }: { data: RollingResponse | null }) {
  const tfs = useMemo(() => ROLLING_TF_ORDER.filter((tf) => data?.timeframes?.[tf] !== undefined), [data]);
  const [expanded, setExpanded] = useState<{ tf: string; mode: Mode } | null>(null);
  const [expandedShape, setExpandedShape] = useState<string | null>(null);
  if (!data || tfs.length === 0) {
    return <p style={{ color: "var(--muted)" }}>No rolling series yet.</p>;
  }
  const expandedData = expanded ? data.timeframes[expanded.tf] : null;
  const expandedShapeData = expandedShape ? data.timeframes[expandedShape] : null;
  return (
    <div>
      <h4 style={{ margin: "0 0 var(--space-5) 0" }}>Rolling price change-rate (last {data.window} candles)</h4>
      <div className="rolling-grid">
        {tfs.map((tf) => (
          <MiniChart key={`p-${tf}`} tf={tf} tfData={data.timeframes[tf]} mode="price" onOpen={(t, m) => setExpanded({ tf: t, mode: m })} />
        ))}
      </div>
      <h4 style={{ margin: "var(--space-16) 0 var(--space-5) 0" }}>Rolling volume anomaly ratio</h4>
      <div className="rolling-grid">
        {tfs.map((tf) => (
          <MiniChart key={`v-${tf}`} tf={tf} tfData={data.timeframes[tf]} mode="volume" onOpen={(t, m) => setExpanded({ tf: t, mode: m })} />
        ))}
      </div>
      <h4 style={{ margin: "var(--space-16) 0 var(--space-5) 0" }}>
        Candle shape (direction, shadow:body, doji/hammer-shape — descriptive only, not a signal)
      </h4>
      <div className="rolling-grid">
        {tfs.map((tf) => (
          <ShapeMiniChart key={`s-${tf}`} tf={tf} tfData={data.timeframes[tf]} onOpen={(t) => setExpandedShape(t)} />
        ))}
      </div>
      {expanded && expandedData ? (
        <RollingModal tf={expanded.tf} mode={expanded.mode} tfData={expandedData} onClose={() => setExpanded(null)} />
      ) : null}
      {expandedShape && expandedShapeData ? (
        <ShapeModal tf={expandedShape} tfData={expandedShapeData} onClose={() => setExpandedShape(null)} />
      ) : null}
    </div>
  );
}
