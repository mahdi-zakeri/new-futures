"use client";

import { useEffect, useMemo, useState } from "react";
import { chartTheme, withAlpha, type ChartTheme } from "@/lib/chartTheme";

export type MomentumFlowPoint = {
  timestamp?: number | null;
  momentumFlowPct?: number | null;
  state?: string | null;
};

function useChartPalette(): ChartTheme {
  const [t, setT] = useState<ChartTheme>(() => chartTheme());
  useEffect(() => {
    const apply = () => setT(chartTheme());
    apply();
    const obs = new MutationObserver(apply);
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "class"] });
    return () => obs.disconnect();
  }, []);
  return t;
}

function transitions(items: MomentumFlowPoint[]): { i: number; state: string }[] {
  const out: { i: number; state: string }[] = [];
  let prev: string | null = null;
  items.forEach((p, i) => {
    const s = p.state || "";
    if (s && s !== prev) {
      if (prev != null) out.push({ i, state: s });
      prev = s;
    }
  });
  return out;
}

/** Signed area of acceleration vs own baseline. Teal above zero, amber below — same tokens as PriceChart. */
export function MomentumFlowChart({ items }: { items: MomentumFlowPoint[] }) {
  const palette = useChartPalette();
  const [hover, setHover] = useState<number | null>(null);
  const pts = useMemo(
    () => items.filter((p) => p.momentumFlowPct != null && Number.isFinite(p.momentumFlowPct as number)),
    [items],
  );

  if (pts.length < 2) {
    return <p className="page-kicker">No momentum-flow series yet — waiting for scored snapshots.</p>;
  }

  const vals = pts.map((p) => Number(p.momentumFlowPct));
  const maxAbs = Math.max(100, ...vals.map((v) => Math.abs(v)), 1e-9);
  const w = 720;
  const h = 160;
  const padL = 44;
  const padT = 18;
  const padB = 10;
  const plotH = h - padT - padB;
  const xy = (v: number, i: number) => {
    const x = padL + (i / (pts.length - 1)) * (w - padL);
    const y = padT + ((maxAbs - v) / (2 * maxAbs)) * plotH;
    return [x, y] as const;
  };
  const zeroY = xy(0, 0)[1];
  const line = vals.map((v, i) => `${i === 0 ? "M" : "L"}${xy(v, i)[0].toFixed(1)},${xy(v, i)[1].toFixed(1)}`).join(" ");
  const upArea = `${line} L${xy(vals[vals.length - 1], vals.length - 1)[0].toFixed(1)},${zeroY.toFixed(1)} L${xy(vals[0], 0)[0].toFixed(1)},${zeroY.toFixed(1)} Z`;
  const marks = transitions(pts);
  const hi = hover != null ? Math.max(0, Math.min(pts.length - 1, hover)) : null;
  const hp = hi != null ? pts[hi] : null;

  return (
    <div className="eq-wrap">
      <svg
        viewBox={`0 0 ${w} ${h}`}
        width="100%"
        height={h}
        role="img"
        aria-label="Momentum flow. Area above zero is accelerating versus baseline; below is decelerating."
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          const x = ((e.clientX - box.left) / box.width) * (pts.length - 1);
          setHover(Math.round(x));
        }}
      >
        <defs>
          <clipPath id="mf-up">
            <rect x={padL} y={padT} width={w - padL} height={Math.max(0, zeroY - padT)} />
          </clipPath>
          <clipPath id="mf-down">
            <rect x={padL} y={zeroY} width={w - padL} height={Math.max(0, padT + plotH - zeroY)} />
          </clipPath>
        </defs>
        {[-100, 0, 100, 200, 300].filter((g) => Math.abs(g) <= maxAbs + 1).map((g) => {
          const y = xy(g, 0)[1];
          return (
            <g key={g}>
              <line x1={padL} x2={w} y1={y} y2={y} stroke={g === 0 ? palette.line : withAlpha(palette.line, 0.5)} strokeWidth={g === 0 ? 1.4 : 1} />
              <text x={2} y={y + 3} fill={palette.muted} fontSize="10">
                {g > 0 ? `+${g}` : `${g}`}
              </text>
            </g>
          );
        })}
        <path d={upArea} fill={withAlpha(palette.up, 0.28)} clipPath="url(#mf-up)" />
        <path d={upArea} fill={withAlpha(palette.down, 0.28)} clipPath="url(#mf-down)" />
        <path d={line} fill="none" stroke={palette.text} strokeWidth="1.5" opacity="0.85" />
        {marks.map((m) => {
          const [x, y] = xy(vals[m.i], m.i);
          return (
            <g key={`${m.i}-${m.state}`}>
              <circle cx={x} cy={y} r={3.5} fill={palette.accent} stroke={palette.bg} strokeWidth="1" />
              <text x={x} y={Math.max(10, y - 8)} textAnchor="middle" fill={palette.muted} fontSize="9">
                → {m.state}
              </text>
            </g>
          );
        })}
        {hi != null ? (
          <line x1={xy(vals[hi], hi)[0]} x2={xy(vals[hi], hi)[0]} y1={padT} y2={h - padB} stroke={palette.line} />
        ) : null}
      </svg>
      {hp ? (
        <div className="eq-tip" style={{ left: padL, top: 8 }}>
          {hp.timestamp ? new Date(hp.timestamp).toISOString().slice(11, 19) : "—"} UTC · {hp.state || "—"} ·{" "}
          {Number(hp.momentumFlowPct).toFixed(1)}%
        </div>
      ) : null}
      <div className="eq-legend">
        <span>
          <i style={{ background: "var(--color-chart-up)" }} /> Accelerating
        </span>
        <span>
          <i style={{ background: "var(--color-chart-down)" }} /> Decelerating
        </span>
        <span>
          <i style={{ background: "var(--line)", height: 8 }} /> Zero baseline
        </span>
      </div>
    </div>
  );
}
