"use client";

import { useMemo, useState } from "react";
import { fmtPct } from "@/lib/format";
import { sliceEquityRange, type EquityPoint, type EquityRange } from "./EquityCurve";

/** Drawdown series from existing equity points. Does not recompute drawdown. */
export function DrawdownCurve({ curve }: { curve: EquityPoint[] }) {
  const [range, setRange] = useState<EquityRange>("ALL");
  const [hover, setHover] = useState<number | null>(null);
  const pts = useMemo(() => sliceEquityRange(curve, range), [curve, range]);

  if (pts.length < 2) {
    return <p className="page-kicker">No drawdown series yet.</p>;
  }

  const dds = pts.map((p) => Math.max(0, Number(p.drawdown || 0)));
  const max = Math.max(...dds, 1e-9);
  const w = 720;
  const h = 120;
  const xy = (v: number, i: number) => {
    const x = (i / (pts.length - 1)) * w;
    const y = 8 + (v / max) * (h - 16);
    return [x, y] as const;
  };
  const line = dds.map((v, i) => `${i === 0 ? "M" : "L"}${xy(v, i)[0].toFixed(1)},${xy(v, i)[1].toFixed(1)}`).join(" ");
  const area = `${line} L${w},${h - 8} L0,${h - 8} Z`;
  const hi = hover != null ? Math.max(0, Math.min(pts.length - 1, hover)) : null;
  const hp = hi != null ? pts[hi] : null;

  return (
    <div>
      <div className="chart-toolbar" role="group" aria-label="Drawdown period">
        {(["7D", "30D", "90D", "YTD", "ALL"] as EquityRange[]).map((r) => (
          <button key={r} type="button" className={range === r ? "primary" : ""} onClick={() => setRange(r)}>
            {r}
          </button>
        ))}
      </div>
      <div className="eq-wrap">
        <svg
          viewBox={`0 0 ${w} ${h}`}
          width="100%"
          height={h}
          role="img"
          aria-label="Drawdown from peak. Larger area means deeper loss from high-water mark."
          onMouseLeave={() => setHover(null)}
          onMouseMove={(e) => {
            const box = e.currentTarget.getBoundingClientRect();
            const x = ((e.clientX - box.left) / box.width) * (pts.length - 1);
            setHover(Math.round(x));
          }}
        >
          {[0, 0.5, 1].map((g) => {
            const y = 8 + g * (h - 16);
            return (
              <g key={g}>
                <line x1={0} x2={w} y1={y} y2={y} stroke="var(--line)" strokeWidth="1" />
                <text x={4} y={y - 2} fill="var(--muted)" fontSize="10">
                  {fmtPct(max * g)}
                </text>
              </g>
            );
          })}
          <path d={area} fill="color-mix(in srgb, var(--secondary) 18%, transparent)" />
          <path d={line} fill="none" stroke="var(--secondary)" strokeWidth="1.5" opacity="0.55" />
          {hi != null ? (
            <line x1={xy(dds[hi], hi)[0]} x2={xy(dds[hi], hi)[0]} y1={0} y2={h} stroke="var(--line)" />
          ) : null}
        </svg>
        {hp ? (
          <div className="eq-tip" style={{ left: 48, top: 8 }}>
            Drawdown {fmtPct(hp.drawdown)}
          </div>
        ) : null}
      </div>
    </div>
  );
}
