"use client";

import { FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { chartTheme } from "@/lib/chartTheme";

type Bar = { t: number; o: number; h: number; l: number; c: number; a: number };
type ShapeAnno = {
  direction: "BULLISH" | "BEARISH" | "FLAT";
  bodyPct: number;
  upperShadowPct: number;
  lowerShadowPct: number;
  upperToBody: number | null;
  lowerToBody: number | null;
  totalShadowToBody: number | null;
  isDoji: boolean;
  shape: string;
  trendContext: string;
  label: string | null;
};
type Level = { interval: string; bars: Bar[]; shapes: ShapeAnno[] };
type PathStep = { bar: Bar; anno: ShapeAnno };

const DURATION_SECONDS: Record<string, number> = {
  Week1: 604800,
  Day1: 86400,
  Hour4: 14400,
  Min60: 3600,
  Min15: 900,
  Min5: 300,
  Min1: 60,
};
const LEVEL_LABEL: Record<string, string> = {
  Week1: "1W",
  Day1: "1D",
  Hour4: "4H",
  Min60: "1H",
  Min15: "15m",
  Min5: "5m",
  Min1: "1m",
};
const ROOT_CANDLES = 26;

// ---- client-side TTL cache, keyed by (symbol, interval, window) — re-drilling the same path
// (e.g. via the breadcrumb) never refetches within the TTL. ----
const CACHE_TTL_MS = 60_000;
const cache = new Map<string, { entry: { bars: Bar[]; shapes: ShapeAnno[] }; at: number }>();

function cacheKey(symbol: string, interval: string, start?: number, end?: number): string {
  return `${symbol}:${interval}:${start ?? ""}:${end ?? ""}`;
}

async function fetchLevel(symbol: string, interval: string, start?: number, end?: number): Promise<{ bars: Bar[]; shapes: ShapeAnno[] }> {
  const key = cacheKey(symbol, interval, start, end);
  const hit = cache.get(key);
  if (hit && Date.now() - hit.at < CACHE_TTL_MS) return hit.entry;

  let url = `/api/v1/markets/${symbol}/candles?interval=${interval}`;
  if (start != null && end != null) url += `&start=${start}&end=${end}`;
  const raw = await api<{ data?: { time?: number[]; open?: number[]; high?: number[]; low?: number[]; close?: number[]; amount?: number[] } }>(url);
  const d = raw.data || {};
  const times = d.time || [];
  const bars: Bar[] = times.map((t, i) => ({
    t,
    o: d.open?.[i] ?? 0,
    h: d.high?.[i] ?? 0,
    l: d.low?.[i] ?? 0,
    c: d.close?.[i] ?? 0,
    a: d.amount?.[i] ?? 0,
  }));
  bars.sort((x, y) => x.t - y.t);

  let shapes: ShapeAnno[] = [];
  if (bars.length) {
    const shapeRes = await api<{ items: ShapeAnno[] }>("/api/v1/trading/candle-shapes", {
      method: "POST",
      body: JSON.stringify({ bars: bars.map((b) => ({ t: b.t, o: b.o, h: b.h, l: b.l, c: b.c })) }),
    });
    shapes = shapeRes.items;
  }
  const entry = { bars, shapes };
  cache.set(key, { entry, at: Date.now() });
  return entry;
}

function fmtUsd(a: number): string {
  if (a >= 1e9) return (a / 1e9).toFixed(2) + "B";
  if (a >= 1e6) return (a / 1e6).toFixed(0) + "M";
  return Math.round(a).toLocaleString();
}
function fmtPrice(p: number): string {
  return p.toLocaleString(undefined, { maximumFractionDigits: p >= 1 ? 4 : 8 });
}
function fmtDate(t: number, interval: string): string {
  const d = new Date(t * 1000);
  if (interval === "Hour4" || interval === "Min60" || interval === "Min15" || interval === "Min5" || interval === "Min1") {
    return d.toUTCString().slice(5, 22);
  }
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}
function shapeLabel(s: string): string {
  return s.replace(/_/g, " ").replace(/\bshape\b/i, "shape").toLowerCase().replace(/^./, (c) => c.toUpperCase());
}

/** One candle-set render: wicks/bodies, optional parent-high/low reference lines with a marker
 * on the child that produced each extreme, staggered rise-in when `animate`. Ported from the
 * approved docs/candle-drill-down-mockup.html reference — same visual language, real data. */
function CandleSet({
  bars,
  shapes,
  parent,
  width,
  height,
  pad,
  animate,
  onHover,
  onClick,
  clickable,
}: {
  bars: Bar[];
  shapes: ShapeAnno[];
  parent?: Bar | null;
  width: number;
  height: number;
  pad: number;
  animate: boolean;
  onHover?: (i: number | null) => void;
  onClick?: (i: number) => void;
  clickable?: boolean;
}) {
  const t = chartTheme();
  if (bars.length === 0) return null;
  const lo = Math.min(...bars.map((b) => b.l), parent ? parent.l : Infinity);
  const hi = Math.max(...bars.map((b) => b.h), parent ? parent.h : -Infinity);
  const sp = hi - lo || 1;
  const Y = (p: number) => pad + ((hi - p) / sp) * (height - pad * 2);
  const n = bars.length;
  const slot = width / n;
  const cw = Math.max(5, Math.min(26, slot * 0.5));

  return (
    <svg width="100%" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="candle set">
      {parent ? (
        <>
          <line
            className="drill-refl"
            x1={0}
            y1={Y(parent.h)}
            x2={width}
            y2={Y(parent.h)}
            stroke={t.muted}
            strokeWidth={1}
            strokeDasharray="4 4"
            opacity={0.6}
          />
          <line
            className="drill-refl"
            x1={0}
            y1={Y(parent.l)}
            x2={width}
            y2={Y(parent.l)}
            stroke={t.muted}
            strokeWidth={1}
            strokeDasharray="4 4"
            opacity={0.6}
          />
          <text x={2} y={Y(parent.h) - 4} fontSize="9.5" fill={t.muted}>
            parent high
          </text>
          <text x={2} y={Y(parent.l) + 11} fontSize="9.5" fill={t.muted}>
            parent low
          </text>
        </>
      ) : null}
      {bars.map((b, i) => {
        const anno = shapes[i];
        const bull = anno ? anno.direction === "BULLISH" : b.c >= b.o;
        const col = bull ? t.up : t.down;
        const cx = slot * i + slot / 2;
        const yo = Y(b.o);
        const yc = Y(b.c);
        const yt = Math.min(yo, yc);
        const bh = Math.max(1.5, Math.abs(yc - yo));
        const isHi = parent != null && Math.abs(b.h - parent.h) < 1e-6;
        const isLo = parent != null && Math.abs(b.l - parent.l) < 1e-6;
        return (
          <g
            key={i}
            className={animate ? "drill-anim-c" : undefined}
            style={animate ? { animationDelay: `${(i * 0.03).toFixed(3)}s` } : undefined}
            onMouseEnter={() => onHover?.(i)}
            onMouseLeave={() => onHover?.(null)}
            onClick={() => clickable && onClick?.(i)}
            cursor={clickable ? "pointer" : undefined}
          >
            <rect x={cx - slot / 2} y={0} width={slot} height={height} fill={t.text} opacity={0} />
            <line x1={cx} y1={Y(b.h)} x2={cx} y2={Y(b.l)} stroke={col} strokeWidth={1.4} />
            <rect x={cx - cw / 2} y={yt} width={cw} height={bh} fill={col} rx={1.5} />
            {isHi ? <circle cx={cx} cy={Y(b.h)} r={3.4} fill="none" stroke={col} strokeWidth={1.6} /> : null}
            {isLo ? <circle cx={cx} cy={Y(b.l)} r={3.4} fill="none" stroke={col} strokeWidth={1.6} /> : null}
          </g>
        );
      })}
    </svg>
  );
}

function VolRow({ bars, shapes, width, height }: { bars: Bar[]; shapes: ShapeAnno[]; width: number; height: number }) {
  const t = chartTheme();
  const mx = Math.max(...bars.map((b) => b.a), 1e-9);
  const n = bars.length;
  const slot = width / n;
  const cw = Math.max(5, Math.min(26, slot * 0.5));
  return (
    <svg width="100%" viewBox={`0 0 ${width} ${height}`}>
      {bars.map((b, i) => {
        const anno = shapes[i];
        const bull = anno ? anno.direction === "BULLISH" : b.c >= b.o;
        const bh = Math.max(1.5, (b.a / mx) * (height - 4));
        return <rect key={i} x={slot * i + slot / 2 - cw / 2} y={height - bh} width={cw} height={bh} fill={bull ? t.up : t.down} opacity={0.38} rx={1.5} />;
      })}
    </svg>
  );
}

function DateLabels({ bars, width, interval }: { bars: Bar[]; width: number; interval: string }) {
  const t = chartTheme();
  const n = bars.length;
  const slot = width / n;
  return (
    <svg width="100%" viewBox={`0 0 ${width} 14`}>
      {bars.map((b, i) => {
        if (n > 14 && i % 2 === 1) return null;
        return (
          <text key={i} x={slot * i + slot / 2} y={10} fontSize="9.5" textAnchor="middle" fill={t.muted}>
            {fmtDate(b.t, interval).slice(0, interval === "Week1" || interval === "Day1" ? 6 : 5)}
          </text>
        );
      })}
    </svg>
  );
}

/** The compact ~20%-width single-candle card — the "parent" pane. */
function ParentCard({ bar, anno, interval }: { bar: Bar; anno: ShapeAnno; interval: string }) {
  const t = chartTheme();
  const bull = anno.direction === "BULLISH";
  const col = bull ? t.up : t.down;
  const w = 110;
  const h = 180;
  const pad = 14;
  const range = bar.h - bar.l || 1;
  const Y = (p: number) => pad + ((bar.h - p) / range) * (h - pad * 2);
  const yo = Y(bar.o);
  const yc = Y(bar.c);
  const yt = Math.min(yo, yc);
  const bh = Math.max(2, Math.abs(yc - yo));
  const cx = w / 2 - 8;
  const cw = 26;
  return (
    <div className="card drill-parent">
      <div className="lab">
        {LEVEL_LABEL[interval] || interval} candle · {fmtDate(bar.t, interval)}
      </div>
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="drill-anim-p">
        <line x1={cx} y1={Y(bar.h)} x2={cx} y2={Y(bar.l)} stroke={col} strokeWidth={1.6} />
        <rect x={cx - cw / 2} y={yt} width={cw} height={bh} fill={col} rx={2} />
      </svg>
      <div className="badges">
        <span className={`chip ${bull ? "up" : "down"}`}>{bull ? "Bullish" : anno.direction === "BEARISH" ? "Bearish" : "Flat"}</span>
        <span className="chip">{shapeLabel(anno.shape)}</span>
        {anno.label ? <span className="chip warn">{anno.label}</span> : null}
      </div>
      <div className="qa" style={{ marginTop: 10 }}>
        <div>
          <b>Open</b>
          <span>{fmtPrice(bar.o)}</span>
        </div>
        <div>
          <b>High</b>
          <span>{fmtPrice(bar.h)}</span>
        </div>
        <div>
          <b>Low</b>
          <span>{fmtPrice(bar.l)}</span>
        </div>
        <div>
          <b>Close</b>
          <span>{fmtPrice(bar.c)}</span>
        </div>
        <div>
          <b>Shadow:body</b>
          <span>{anno.totalShadowToBody != null ? `${anno.totalShadowToBody.toFixed(2)}×` : "—"}</span>
        </div>
        <div>
          <b>USDT</b>
          <span>{fmtUsd(bar.a)}</span>
        </div>
      </div>
    </div>
  );
}

export default function CandleDrillPage() {
  const [chain, setChain] = useState<string[]>([]);
  const [symbolInput, setSymbolInput] = useState("BTC_USDT");
  const [symbol, setSymbol] = useState<string | null>(null);
  const [root, setRoot] = useState<Level | null>(null);
  const [path, setPath] = useState<PathStep[]>([]);
  const [children, setChildren] = useState<Level | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    api<{ chain: string[] }>("/api/v1/trading/candle-drill/config")
      .then((r) => setChain(r.chain))
      .catch((e) => setErr((e as Error).message));
  }, []);

  useEffect(() => {
    if (!symbol || path.length === 0 || chain.length === 0) {
      setChildren(null);
      return;
    }
    const levelIdx = path.length - 1;
    const interval = chain[levelIdx];
    const nextInterval = chain[levelIdx + 1];
    if (!nextInterval) {
      setChildren(null);
      return;
    }
    const parent = path[path.length - 1].bar;
    const dur = DURATION_SECONDS[interval];
    let cancelled = false;
    setLoading(true);
    setErr("");
    fetchLevel(symbol, nextInterval, parent.t, parent.t + dur - 1)
      .then(({ bars, shapes }) => {
        if (!cancelled) setChildren({ interval: nextInterval, bars, shapes });
      })
      .catch((e) => {
        if (!cancelled) setErr((e as Error).message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [symbol, path, chain]);

  async function loadSymbol(e: FormEvent) {
    e.preventDefault();
    if (!chain.length) return;
    const sym = symbolInput.trim().toUpperCase();
    if (!sym) return;
    setErr("");
    setLoading(true);
    setPath([]);
    setChildren(null);
    try {
      const { bars, shapes } = await fetchLevel(sym, chain[0]);
      setRoot({ interval: chain[0], bars: bars.slice(-ROOT_CANDLES), shapes: shapes.slice(-ROOT_CANDLES) });
      setSymbol(sym);
    } catch (ex) {
      setErr((ex as Error).message);
      setRoot(null);
      setSymbol(null);
    } finally {
      setLoading(false);
    }
  }

  const activeLevel: Level | null = path.length === 0 ? root : children;
  const parentStep = path.length ? path[path.length - 1] : null;
  const nextLevelExists = path.length > 0 && chain[path.length] != null;
  const w = path.length === 0 ? 700 : 520;
  const h = 200;

  return (
    <main>
      <div className="page-head">
        <h1>Candle Drill Down</h1>
        <p className="page-kicker">
          Pick a symbol, start at the weekly candle, click any candle to decompose it into the timeframe below. Structural —
          what a large candle is made of — not a price chart, and not a trade signal.
        </p>
      </div>

      <form className="toolbar" onSubmit={loadSymbol} style={{ marginBottom: "var(--space-8)" }}>
        <input value={symbolInput} onChange={(e) => setSymbolInput(e.target.value)} placeholder="BTC_USDT" style={{ textTransform: "uppercase" }} />
        <button type="submit" className="primary" disabled={loading || !chain.length}>
          {loading ? "Loading…" : "Load"}
        </button>
        {loading ? <span className="page-kicker">fetching…</span> : null}
      </form>

      {err ? <p className="err">{err}</p> : null}

      {symbol ? (
        <div className="drill-crumbs">
          {chain.slice(0, path.length + 1).map((iv, i) => (
            <span key={iv}>
              {i > 0 ? <span className="drill-sep">›</span> : null}
              <button type="button" className={`drill-crumb ${i === path.length ? "on" : ""}`} onClick={() => setPath((p) => p.slice(0, i))}>
                {LEVEL_LABEL[iv] || iv}
              </button>
            </span>
          ))}
        </div>
      ) : null}

      {!symbol ? (
        <p className="page-kicker">Enter a symbol and click Load to start at the weekly timeframe.</p>
      ) : path.length === 0 ? (
        root && root.bars.length > 0 ? (
          <section className="card">
            <div className="lab">{root.bars.length} weekly candles · click one to decompose</div>
            <CandleSet
              bars={root.bars}
              shapes={root.shapes}
              width={w}
              height={h}
              pad={10}
              animate
              onHover={setHover}
              clickable
              onClick={(i) => setPath([{ bar: root.bars[i], anno: root.shapes[i] }])}
            />
            <VolRow bars={root.bars} shapes={root.shapes} width={w} height={26} />
            <DateLabels bars={root.bars} width={w} interval={root.interval} />
            <div className="drill-det">{hover != null && root.bars[hover] ? hoverLine(root.bars[hover], root.shapes[hover], root.interval) : ""}</div>
          </section>
        ) : (
          <section className="card">
            <p className="page-kicker">
              No weekly candles returned for {symbol} — this symbol may be too newly listed, or delisted. Real sampleSize: 0.
            </p>
          </section>
        )
      ) : (
        <>
          <div className="drill-panes">
            {parentStep ? <ParentCard bar={parentStep.bar} anno={parentStep.anno} interval={chain[path.length - 1]} /> : null}
            <section className="card">
              {children && children.bars.length > 0 ? (
                <>
                  <div className="lab">
                    {children.bars.length} × {LEVEL_LABEL[children.interval] || children.interval} inside it
                  </div>
                  <CandleSet
                    bars={children.bars}
                    shapes={children.shapes}
                    parent={parentStep?.bar}
                    width={w}
                    height={h}
                    pad={10}
                    animate
                    onHover={setHover}
                    clickable={nextLevelExists}
                    onClick={(i) => setPath((p) => [...p, { bar: children.bars[i], anno: children.shapes[i] }])}
                  />
                  <VolRow bars={children.bars} shapes={children.shapes} width={w} height={26} />
                  <DateLabels bars={children.bars} width={w} interval={children.interval} />
                  <div className="drill-det">{hover != null && children.bars[hover] ? hoverLine(children.bars[hover], children.shapes[hover], children.interval) : ""}</div>
                </>
              ) : (
                <p className="page-kicker">
                  No {chain[path.length]} candles available below this {LEVEL_LABEL[chain[path.length - 1]]} candle — likely
                  outside what Ourbit has cached at that granularity this far back. Real sampleSize: 0.
                </p>
              )}
            </section>
          </div>
          {children && children.bars.length > 0 && parentStep ? (
            <div className="drill-proof">
              <ProofRow ok={Math.abs(children.bars[0].o - parentStep.bar.o) < 1e-6} label="Open = first child open" />
              <ProofRow ok={Math.abs(children.bars[children.bars.length - 1].c - parentStep.bar.c) < 1e-6} label="Close = last child close" />
              <ProofRow
                ok={Math.abs(children.bars.reduce((a, b) => (b.h > a.h ? b : a)).h - parentStep.bar.h) < 1e-6}
                label={`High from ${fmtDate(children.bars.reduce((a, b) => (b.h > a.h ? b : a)).t, children.interval)}`}
              />
              <ProofRow
                ok={Math.abs(children.bars.reduce((a, b) => (b.l < a.l ? b : a)).l - parentStep.bar.l) < 1e-6}
                label={`Low from ${fmtDate(children.bars.reduce((a, b) => (b.l < a.l ? b : a)).t, children.interval)}`}
              />
            </div>
          ) : null}
          <p className="page-kicker" style={{ marginTop: "var(--space-6)" }}>
            {nextLevelExists ? "Click a child candle to go one level deeper" : "Deepest level in the chain — no further drill."}
          </p>
        </>
      )}
    </main>
  );
}

function hoverLine(b: Bar, anno: ShapeAnno | undefined, interval: string): string {
  const ratio = anno?.totalShadowToBody != null ? `${anno.totalShadowToBody.toFixed(2)}×` : anno?.isDoji ? "— (doji)" : "—";
  const extra = anno?.label ? ` · ${anno.label}` : anno ? ` · ${shapeLabel(anno.shape)}` : "";
  return `${fmtDate(b.t, interval)} · O ${fmtPrice(b.o)}  H ${fmtPrice(b.h)}  L ${fmtPrice(b.l)}  C ${fmtPrice(b.c)} · shadow:body ${ratio} · ${fmtUsd(b.a)} USDT${extra}`;
}

function ProofRow({ ok, label }: { ok: boolean; label: string }) {
  return (
    <div className="drill-proof-row">
      <span className={`drill-dot ${ok ? "ok" : "bad"}`} />
      {label}
      {!ok ? " — MISMATCH" : ""}
    </div>
  );
}
