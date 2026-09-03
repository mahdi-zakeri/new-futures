"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, IntelRow } from "@/lib/api";
import { squarify, layoutSignature, type TreemapInput, type TreemapRect } from "@/lib/treemap";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/lib/ui/States";

// Fixed logical canvas, scaled to the container by the SVG viewBox (same approach as
// EquityCurve.tsx's fixed w/h constants) — no ResizeObserver needed.
const W = 960;
const H = 540;

type ColorMode = "activity" | "change24h" | "relativeVolume";

const COLOR_MODES: [ColorMode, string][] = [
  ["activity", "Activity score"],
  ["change24h", "24h change"],
  ["relativeVolume", "Relative volume"],
];

type ActivityRow = {
  symbol: string;
  activityScore?: number | null;
  relativeVolume?: number | null;
};

type Joined = {
  symbol: string;
  amount24h: number;
  change24h: number | null;
  activityScore: number | null;
  relativeVolume: number | null;
  hasActivity: boolean;
};

function colorValueFor(mode: ColorMode, row: Joined): number | null {
  if (mode === "change24h") return row.change24h;
  if (mode === "relativeVolume") return row.relativeVolume;
  return row.activityScore;
}

/** Sequential (activity/relativeVolume) or diverging (change24h) intensity on top of the
 * theme's existing tokens — no new colors introduced. Missing data renders as a flat panel
 * color that visually recedes, rather than being silently omitted from the map. */
function boxFill(mode: ColorMode, colorValue: number | null): string {
  if (colorValue == null) return "var(--bg-elev)";
  if (mode === "change24h") {
    const token = colorValue >= 0 ? "var(--up)" : "var(--down)";
    const pct = 15 + Math.max(0, Math.min(1, Math.abs(colorValue) / 0.15)) * 65;
    return `color-mix(in srgb, ${token} ${pct.toFixed(0)}%, var(--bg-elev))`;
  }
  const norm = mode === "relativeVolume" ? Math.max(0, Math.min(1, colorValue / 3)) : Math.max(0, Math.min(1, colorValue / 100));
  const pct = 10 + norm * 70;
  return `color-mix(in srgb, var(--primary) ${pct.toFixed(0)}%, var(--bg-elev))`;
}

function fmtUsdCompact(v: number): string {
  if (v >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
  if (v >= 1e6) return `$${(v / 1e6).toFixed(2)}M`;
  if (v >= 1e3) return `$${(v / 1e3).toFixed(1)}K`;
  return `$${v.toFixed(0)}`;
}

function fmtColorValue(mode: ColorMode, v: number | null): string {
  if (v == null) return "no data";
  if (mode === "change24h") return `${(v * 100).toFixed(2)}%`;
  if (mode === "relativeVolume") return `${v.toFixed(2)}×`;
  return v.toFixed(0);
}

export function MarketTreemap() {
  const router = useRouter();
  const [colorMode, setColorMode] = useState<ColorMode>("activity");
  const [rows, setRows] = useState<Joined[]>([]);
  const [activityCoverage, setActivityCoverage] = useState<{ matched: number; total: number } | null>(null);
  const [err, setErr] = useState("");
  const [ready, setReady] = useState(false);
  const [initialLoad, setInitialLoad] = useState(true);
  const [hover, setHover] = useState<{ row: Joined; x: number; y: number } | null>(null);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;

    function load() {
      Promise.all([
        api<{ items: IntelRow[]; universe: number }>("/api/v1/markets?limit=1000"),
        api<{ items: ActivityRow[] }>("/api/v1/trading/activity?limit=200"),
      ])
        .then(([markets, activity]) => {
          if (cancelled) return;
          const activityBySymbol = new Map(activity.items.map((a) => [a.symbol, a]));
          const joined: Joined[] = markets.items
            .filter((r) => Number.isFinite(r.amount24h) && r.amount24h > 0)
            .map((r) => {
              const a = activityBySymbol.get(r.symbol);
              return {
                symbol: r.symbol,
                amount24h: r.amount24h,
                change24h: Number.isFinite(r.change24h) ? r.change24h : null,
                activityScore: a?.activityScore ?? null,
                relativeVolume: a?.relativeVolume ?? null,
                hasActivity: a != null,
              };
            });
          setRows(joined);
          setActivityCoverage({ matched: joined.filter((r) => r.hasActivity).length, total: joined.length });
          setErr("");
        })
        .catch((e) => {
          if (!cancelled) setErr(e.message);
        })
        .finally(() => {
          if (!cancelled) {
            setReady(true);
            setInitialLoad(false);
          }
        });
    }

    load();
    const ms = rows.length === 0 && initialLoad ? 3000 : 8000;
    const id = setInterval(load, ms);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows.length, initialLoad]);

  const items: TreemapInput[] = useMemo(
    () => rows.map((r) => ({ symbol: r.symbol, value: r.amount24h, colorValue: colorValueFor(colorMode, r) })),
    [rows, colorMode]
  );
  const signature = useMemo(() => layoutSignature(items), [items]);
  const byRowSymbol = useMemo(() => new Map(rows.map((r) => [r.symbol, r])), [rows]);
  const rects: TreemapRect[] = useMemo(() => squarify(items, W, H), [signature]); // eslint-disable-line react-hooks/exhaustive-deps

  function moveTip(e: React.MouseEvent, row: Joined) {
    const wrap = wrapRef.current;
    if (!wrap) return;
    const box = wrap.getBoundingClientRect();
    setHover({ row, x: e.clientX - box.left, y: e.clientY - box.top });
  }

  if (err) return <ErrorState>{err}</ErrorState>;
  if (!ready) return <LoadingSkeleton rows={6} />;
  if (rows.length === 0) return <EmptyState>No symbols with 24h volume data yet.</EmptyState>;

  return (
    <div>
      <div className="toolbar">
        {COLOR_MODES.map(([id, label]) => (
          <button key={id} type="button" className={id === colorMode ? "primary" : ""} onClick={() => setColorMode(id)}>
            {label}
          </button>
        ))}
        {colorMode !== "change24h" && activityCoverage ? (
          <span className="chip" title="Activity board is a scored subset, not the full universe — see report">
            Activity data: {activityCoverage.matched}/{activityCoverage.total} symbols
          </span>
        ) : null}
      </div>
      <div className="eq-wrap" ref={wrapRef} onMouseLeave={() => setHover(null)}>
        <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label="Market treemap: box size = 24h USDT volume">
          {rects.map((r) => {
            const row = byRowSymbol.get(r.symbol);
            if (!row) return null;
            const colorValue = colorValueFor(colorMode, row);
            const showLabel = r.width >= 34 && r.height >= 18;
            const fontSize = Math.max(8, Math.min(14, Math.min(r.width / 5, r.height / 2)));
            return (
              <g
                key={r.symbol}
                style={{ cursor: "pointer" }}
                onMouseEnter={(e) => moveTip(e, row)}
                onMouseMove={(e) => moveTip(e, row)}
                onClick={() => router.push(`/symbol/${r.symbol}`)}
              >
                <rect
                  x={r.x}
                  y={r.y}
                  width={r.width}
                  height={r.height}
                  fill={boxFill(colorMode, colorValue)}
                  stroke="var(--line)"
                  strokeWidth={1}
                />
                {showLabel ? (
                  <text
                    x={r.x + r.width / 2}
                    y={r.y + r.height / 2}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fontSize={fontSize}
                    fill="var(--text)"
                    style={{ pointerEvents: "none", userSelect: "none" }}
                  >
                    {r.symbol.replace("_USDT", "")}
                  </text>
                ) : null}
              </g>
            );
          })}
        </svg>
        {hover ? (
          <div className="eq-tip" style={{ left: hover.x + 12, top: hover.y + 12 }}>
            <div>
              <b>{hover.row.symbol}</b>
            </div>
            <div>Volume {fmtUsdCompact(hover.row.amount24h)}</div>
            <div>Activity {hover.row.activityScore != null ? hover.row.activityScore.toFixed(0) : "no data"}</div>
            <div>24h {hover.row.change24h != null ? `${(hover.row.change24h * 100).toFixed(2)}%` : "—"}</div>
            {colorMode === "relativeVolume" ? <div>Rel. volume {fmtColorValue("relativeVolume", hover.row.relativeVolume)}</div> : null}
          </div>
        ) : null}
      </div>
      <p style={{ color: "var(--muted)", fontSize: 12, marginTop: "var(--space-4)" }}>
        Box size = 24h USDT volume (amount24h). Box color = {COLOR_MODES.find(([id]) => id === colorMode)?.[1].toLowerCase()}.
        {colorMode !== "change24h" ? " Uncolored boxes have no activity-board match yet." : ""}
      </p>
    </div>
  );
}
