"use client";

import { useMemo, useState } from "react";
import { fmtMoney, fmtPct, fmtUsd } from "@/lib/format";

export type EquityPoint = { t?: number | null; equity?: number; peak?: number; drawdown?: number; pnl?: number };

export type EquityRange = "7D" | "30D" | "90D" | "YTD" | "ALL";

/** Filter existing points by timestamp. Does not recompute equity or drawdown. */
export function sliceEquityRange(curve: EquityPoint[], range: EquityRange): EquityPoint[] {
  if (range === "ALL" || curve.length < 2) return curve;
  const times = curve.map((p) => Number(p.t || 0)).filter((t) => t > 0);
  if (times.length < 2) return curve;
  const last = Math.max(...times);
  const cut =
    range === "YTD"
      ? Date.UTC(new Date().getUTCFullYear(), 0, 1) / 1000
      : last - (range === "7D" ? 7 : range === "30D" ? 30 : 90) * 86400;
  const filtered = curve.filter((p) => !p.t || Number(p.t) >= cut);
  return filtered.length >= 2 ? filtered : curve;
}

export function EquityCurve({ curve }: { curve: EquityPoint[] }) {
  const [range, setRange] = useState<EquityRange>("ALL");
  const [hover, setHover] = useState<number | null>(null);
  const pts = useMemo(() => sliceEquityRange(curve, range), [curve, range]);

  if (pts.length < 2) {
    return <p className="page-kicker">No equity series yet.</p>;
  }

  const eqs = pts.map((p) => Number(p.equity || 0));
  const peaks = pts.map((p) => Number(p.peak ?? p.equity ?? 0));
  const min = Math.min(...eqs, ...peaks);
  const max = Math.max(...eqs, ...peaks);
  const span = max - min || 1;
  const w = 720;
  const h = 176;
  const padL = 52;
  const xy = (v: number, i: number) => {
    const x = padL + (i / (pts.length - 1)) * (w - padL);
    const y = h - ((v - min) / span) * (h - 20) - 10;
    return [x, y] as const;
  };
  const eqPath = eqs.map((e, i) => `${i === 0 ? "M" : "L"}${xy(e, i)[0].toFixed(1)},${xy(e, i)[1].toFixed(1)}`).join(" ");
  const pkPath = peaks.map((e, i) => `${i === 0 ? "M" : "L"}${xy(e, i)[0].toFixed(1)},${xy(e, i)[1].toFixed(1)}`).join(" ");
  const ddArea = `${pkPath} ${[...eqs]
    .reverse()
    .map((e, ri) => `L${xy(e, eqs.length - 1 - ri)[0].toFixed(1)},${xy(e, eqs.length - 1 - ri)[1].toFixed(1)}`)
    .join(" ")} Z`;
  const hi = hover != null ? Math.max(0, Math.min(pts.length - 1, hover)) : null;
  const hp = hi != null ? pts[hi] : null;

  return (
    <div>
      <div className="chart-toolbar" role="group" aria-label="Equity period">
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
          aria-label="Equity curve with high-water mark. Shaded regions are drawdown from peak."
          onMouseLeave={() => setHover(null)}
          onMouseMove={(e) => {
            const box = e.currentTarget.getBoundingClientRect();
            const x = ((e.clientX - box.left) / box.width) * (pts.length - 1);
            setHover(Math.round(x));
          }}
        >
          {[0, 0.33, 0.66, 1].map((g) => {
            const val = min + span * (1 - g);
            const y = 10 + g * (h - 20);
            return (
              <g key={g}>
                <line x1={padL} x2={w} y1={y} y2={y} stroke="var(--line)" strokeWidth="1" />
                <text x={2} y={y + 3} fill="var(--muted)" fontSize="9">
                  {fmtUsd(val)}
                </text>
              </g>
            );
          })}
          <path d={ddArea} fill="color-mix(in srgb, var(--secondary) 12%, transparent)" />
          <path d={pkPath} fill="none" stroke="var(--muted)" strokeWidth="1" strokeDasharray="4 3" />
          <path d={eqPath} fill="none" stroke="var(--text)" strokeWidth="2" />
          {hi != null ? (
            <>
              <line x1={xy(eqs[hi], hi)[0]} x2={xy(eqs[hi], hi)[0]} y1={0} y2={h} stroke="var(--line)" />
              <circle cx={xy(eqs[hi], hi)[0]} cy={xy(eqs[hi], hi)[1]} r={3} fill="var(--text)" />
            </>
          ) : null}
        </svg>
        {hp ? (
          <div className="eq-tip" style={{ left: padL, top: 8 }}>
            <div>Equity {fmtUsd(hp.equity)}</div>
            <div>Peak {fmtUsd(hp.peak ?? hp.equity)}</div>
            <div>Drawdown {fmtPct(hp.drawdown)}</div>
            {hp.pnl != null ? <div>Trade PnL {fmtMoney(hp.pnl)}</div> : null}
          </div>
        ) : null}
      </div>
      <div className="eq-legend">
        <span>
          <i style={{ background: "var(--text)" }} /> Equity
        </span>
        <span>
          <i style={{ background: "var(--muted)" }} /> High-water mark
        </span>
        <span>
          <i style={{ background: "var(--secondary)", opacity: 0.35, height: 8 }} /> Drawdown
        </span>
      </div>
    </div>
  );
}
