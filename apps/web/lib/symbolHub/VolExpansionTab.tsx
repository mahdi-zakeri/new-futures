"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { AnalyticBars, FreshnessBadge } from "@/lib/AnalyticBars";
import { MomentumFlowChart, type MomentumFlowPoint } from "@/lib/ui/MomentumFlowChart";
import { RollingActivityGrid, type RollingResponse } from "@/lib/ui/RollingActivityGrid";

type Breakdown = Record<
  string,
  { status?: string; points?: number | null; maxPoints?: number; raw?: number | null }
>;

type KeyMaTest = {
  period: number;
  type: string;
  role: string;
  distance_atr: number;
  test_bars: number;
} | null;

type Item = {
  symbol: string;
  exchange?: string;
  price?: number;
  change24h?: number | null;
  signalScore?: number | null;
  signalState?: string;
  direction?: string;
  lastUpdate?: number;
  dataFreshness?: string;
  mtfChanges?: Record<string, { signedChange?: number | null; absoluteChange?: number | null; rangePct?: number | null; status?: string; source?: string }>;
  avgAbsoluteChange?: number | null;
  historicalBaseline7d?: number | null;
  historicalBaseline30d?: number | null;
  volatilityRatio?: number | null;
  volatilityBand?: string;
  horizonVolatility?: Record<string, number | null>;
  accelerationLadder?: { series?: [string, number][]; changes?: { from: string; to: string; delta: number; ratio: number }[]; accelerating?: boolean; acceleration?: number | null };
  directionalEfficiency?: number | null;
  directionalNet?: number | null;
  directionalTotal?: number | null;
  volume?: number | null;
  avgVolume?: number | null;
  volumeRatio?: number | null;
  volumeZscore?: number | null;
  openInterest?: number | null;
  oiChange?: number | null;
  oiChanges?: Record<string, number | null>;
  oiRegime?: string | null;
  scoreBreakdown?: Breakdown;
  timeline?: { ts?: number; state?: string; score?: number; momentumFlowPct?: number | null }[];
  accelerationComposite?: number | null;
  maxLeverage?: number | null;
  leverageTier?: string;
  minRelevantRangePct?: number | null;
  entryOverlay?: { id?: string; status?: string; direction?: string; entry?: number; stopLoss?: number; takeProfit?: number; setup?: string; createdAt?: number }[];
  performance?: { status?: string; note?: string };
  alertQuality?: { status?: string; earlyToPeakMs?: number | null; note?: string; earlyTs?: number; confirmedTs?: number; extremeTs?: number };
  coverage?: string;
  atrByTimeframe?: Record<string, { atr?: number | null; atrPercentage?: number | null; status?: string }>;
  keyMaTest?: KeyMaTest;
  compressionWarning?: boolean | null;
  compressionRatio?: number | null;
};

const MTF = ["5m", "15m", "1h", "4h", "12h", "24h"] as const;
const BREAKDOWN_ANCHORS: Record<string, string> = {
  volatilityExpansion: "chart-vol-regime",
  volatilityAcceleration: "chart-momentum-flow",
  mtfDirection: "chart-mtf",
  directionalEfficiency: "chart-efficiency",
  volumeExpansion: "chart-volume",
  oiConfirmation: "chart-oi",
  liquiditySqueeze: "chart-oi",
};

function pct(v: number | null | undefined, d = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${(v * 100).toFixed(d)}%`;
}
/** ATR_percentage is already percent-of-price (atr_pct ×100). */
function pctPoints(v: number | null | undefined, d = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${v.toFixed(d)}%`;
}
function num(v: number | null | undefined, d = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return v.toFixed(d);
}

export function VolExpansionTab({ symbol }: { symbol: string }) {
  const [tf, setTf] = useState("15m");
  const [mode, setMode] = useState<"signed" | "abs" | "range">("signed");
  const [item, setItem] = useState<Item | null>(null);
  const [flow, setFlow] = useState<MomentumFlowPoint[]>([]);
  const [rolling, setRolling] = useState<RollingResponse | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!symbol) return;
    let cancelled = false;
    api<RollingResponse>(`/api/v1/trading/activity/${symbol}/rolling`)
      .then((r) => {
        if (!cancelled) setRolling(r);
      })
      .catch(() => {
        if (!cancelled) setRolling(null);
      });
    return () => {
      cancelled = true;
    };
  }, [symbol]);

  useEffect(() => {
    if (!symbol) return;
    let cancelled = false;
    const pull = () => {
      api<{ item: Item }>(`/api/v1/trading/vol-expansion/${symbol}?timeframe=${tf}`)
        .then((r) => {
          if (!cancelled) {
            setItem(r.item);
            setErr("");
          }
        })
        .catch((e) => {
          if (!cancelled) setErr(e.message);
        });
      api<{ items: MomentumFlowPoint[] }>(`/api/v1/trading/vol-expansion/${symbol}/momentum-flow?timeframe=${tf}`)
        .then((r) => {
          if (!cancelled) setFlow(r.items || []);
        })
        .catch(() => {
          if (!cancelled) setFlow([]);
        });
    };
    pull();
    const id = setInterval(pull, 5000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [symbol, tf]);

  const mtfBars = useMemo(() => {
    const packs = item?.mtfChanges || {};
    return MTF.map((t) => {
      const p = packs[t] || {};
      const v = mode === "signed" ? p.signedChange : mode === "abs" ? p.absoluteChange : p.rangePct;
      return { label: t, value: v ?? null, note: p.source === "derived_min60" ? "≈" : undefined };
    });
  }, [item, mode]);

  const horizonBars = useMemo(() => {
    const h = item?.horizonVolatility || {};
    return ["1h", "6h", "12h", "24h", "7D", "30D"].map((k) => ({ label: k, value: h[k] != null ? (h[k] as number) * 100 : null }));
  }, [item]);

  function scrollTo(anchor: string) {
    document.getElementById(BREAKDOWN_ANCHORS[anchor] || anchor)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  if (err) {
    return <p className="err">{err}</p>;
  }
  if (!item) {
    return <p style={{ color: "var(--muted)" }}>Loading {symbol}… waiting for Min15 klines if this persists.</p>;
  }

  const bd = item.scoreBreakdown || {};
  const km = item.keyMaTest;

  return (
    <>
      <header className="banner" style={{ marginBottom: "var(--space-16)" }}>
        <div className="toolbar" style={{ justifyContent: "space-between" }}>
          <div>
            <h2 style={{ margin: 0 }}>
              {item.symbol} <span style={{ color: "var(--muted)", fontSize: 14 }}>{item.exchange || "Ourbit"}</span>
            </h2>
            <p style={{ margin: "6px 0 0", color: "var(--muted)" }}>
              Price {num(item.price, 6)} · 24h <span className={item.change24h != null && item.change24h >= 0 ? "up" : "down"}>{pct(item.change24h)}</span> ·
              Coverage {item.coverage}
              {item.leverageTier ? ` · Leverage ${item.leverageTier}${item.maxLeverage != null ? ` (${num(item.maxLeverage, 0)}x)` : ""}` : ""}
            </p>
          </div>
          <div style={{ textAlign: "right" }}>
            <div>
              Signal Score: <b>{num(item.signalScore, 0)}/100</b>
            </div>
            <div>
              State: <span className="chip">{item.signalState}</span>
              {item.compressionWarning ? (
                <span className="chip warn" title="Range has been narrowing over the lookback window — a warning, not a signal or a direction call">
                  {" "}
                  Compressing
                </span>
              ) : null}
            </div>
            <div>Direction: {item.direction}</div>
            <FreshnessBadge freshness={item.dataFreshness} lastUpdate={item.lastUpdate} />
          </div>
        </div>
      </header>

      <div className="toolbar">
        {["5m", "15m", "1h", "4h", "24h"].map((x) => (
          <button key={x} type="button" className={x === tf ? "primary" : ""} onClick={() => setTf(x)}>
            {x}
          </button>
        ))}
      </div>

      <section className="card" id="chart-score" style={{ marginBottom: "var(--space-16)" }}>
        <h3>Score breakdown · {num(item.signalScore, 0)}/100</h3>
        <p style={{ color: "var(--muted)", fontSize: 12 }}>Click a component to jump to its chart. High volatility alone does not max the score.</p>
        <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-5)" }}>
          {Object.entries(bd).map(([k, v]) => (
            <button
              key={k}
              type="button"
              onClick={() => scrollTo(k)}
              className="score-row"
            >
              <span>{k}</span>
              <span className="bar meter-bar" style={{ width: "100%" }}>
                <i style={{ width: `${((v.points || 0) / (v.maxPoints || 1)) * 100}%` }} />
              </span>
              <span style={{ textAlign: "right" }}>
                {v.status !== "AVAILABLE" ? "n/a" : `${num(v.points, 1)}/${v.maxPoints}`}
              </span>
            </button>
          ))}
        </div>
      </section>

      <div className="toolbar">
        {(
          [
            ["signed", "Signed %"],
            ["abs", "Absolute %"],
            ["range", "High-Low %"],
          ] as const
        ).map(([id, label]) => (
          <button key={id} type="button" className={id === mode ? "primary" : ""} onClick={() => setMode(id)}>
            {label}
          </button>
        ))}
      </div>
      <AnalyticBars
        id="chart-mtf"
        title="Multi-timeframe change"
        mode={mode === "signed" ? "signed" : "magnitude"}
        items={mtfBars}
        format={(v) => `${(v * 100).toFixed(2)}%`}
      />

      <section className="card" id="chart-atr" style={{ marginTop: "var(--space-16)", marginBottom: "var(--space-16)" }}>
        <h3>ATR by timeframe</h3>
        <p style={{ color: "var(--muted)", fontSize: 12 }}>
          Same 14-period ATR as strategy features. ATR is in price units (not comparable across symbols). ATR% is ATR/price,
          comparable. Higher-timeframe ATR is usually larger in absolute terms — a trail on 4h/24h is wider than one on 5m/15m.
          Trailing-stop timeframe is set on the signal via <code>lifecyclePolicy.trail_atr_timeframe</code> (no policy editor in the UI yet). Default: unset = entry-timeframe ATR.
        </p>
        <table>
          <thead>
            <tr>
              <th>TF</th>
              <th className="num">ATR</th>
              <th className="num">ATR%</th>
              <th>Coverage</th>
            </tr>
          </thead>
          <tbody>
            {(["5m", "15m", "1h", "4h", "24h"] as const).map((t) => {
              const pack = item.atrByTimeframe?.[t];
              const ok = pack?.status === "AVAILABLE";
              return (
                <tr key={t}>
                  <td>{t}</td>
                  <td className="num">{ok ? num(pack?.atr, 4) : "—"}</td>
                  <td className="num">{ok ? pctPoints(pack?.atrPercentage) : "—"}</td>
                  <td>
                    <span className="chip">{pack?.status || "UNAVAILABLE"}</span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      <div className="grid2" style={{ marginTop: "var(--space-16)" }}>
        <AnalyticBars
          id="chart-vol-regime"
          title={`Volatility regime · ${item.volatilityBand || "?"} · ${num(item.volatilityRatio)}×`}
          mode="ratio"
          thresholds={[1.25, 1.75, 2.5]}
          items={[
            { label: "Current", value: item.avgAbsoluteChange != null ? item.avgAbsoluteChange * 100 : null },
            { label: "7D base", value: item.historicalBaseline7d != null ? item.historicalBaseline7d * 100 : null },
            { label: "30D base", value: item.historicalBaseline30d != null ? item.historicalBaseline30d * 100 : null },
            { label: "Ratio×", value: item.volatilityRatio },
          ]}
          format={(v) => (v > 5 ? `${v.toFixed(2)}×` : `${v.toFixed(2)}%`)}
        />
        <AnalyticBars
          id="chart-expansion"
          title="Volatility expansion (horizons)"
          mode="magnitude"
          items={horizonBars}
          format={(v) => `${v.toFixed(2)}%`}
        />
      </div>

      <div className="grid2" style={{ marginTop: "var(--space-16)" }}>
        <section className="card" id="chart-accel">
          <h3>Volatility acceleration {item.accelerationLadder?.accelerating ? "· ACCELERATING" : ""}</h3>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {(item.accelerationLadder?.series || []).map(([k, v]) => (
              <li key={k}>
                {k}: {v != null ? `${(Number(v) * 100).toFixed(2)}%` : "—"}
              </li>
            ))}
          </ul>
          <p style={{ color: "var(--muted)", fontSize: 12 }}>
            Δ accel {num(item.accelerationLadder?.acceleration, 5)} — detect expansion before peak when short windows rise vs 7D.
          </p>
        </section>
        <section className="card" id="chart-efficiency">
          <h3>Directional efficiency</h3>
          <p>
            Efficiency <b>{pct(item.directionalEfficiency, 0)}</b>
          </p>
          <p>
            Net {pct(item.directionalNet)} · Total absolute {pct(item.directionalTotal)}
          </p>
          <p style={{ color: "var(--muted)", fontSize: 12 }}>
            Low efficiency = noisy range. High efficiency = directional volatility. Threshold ~22% marks NOISE bias.
          </p>
        </section>
      </div>

      <div className="grid2" style={{ marginTop: "var(--space-16)" }}>
        <AnalyticBars
          id="chart-volume"
          title={`Volume confirmation · ${num(item.volumeRatio)}× · z=${num(item.volumeZscore)}`}
          mode="ratio"
          thresholds={[1.5, 2, 3]}
          items={[
            { label: "Current (USDT)", value: item.volume },
            { label: "Avg (USDT)", value: item.avgVolume },
            { label: "Ratio×", value: item.volumeRatio },
          ]}
        />
        <section className="card" id="chart-oi">
          <h3>Open interest confirmation</h3>
          {item.openInterest == null ? (
            <p style={{ color: "var(--muted)" }}>OI UNAVAILABLE on this snapshot</p>
          ) : (
            <>
              <p>
                OI {num(item.openInterest, 0)} · Δ {pct(item.oiChange)}
              </p>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {Object.entries(item.oiChanges || {}).map(([k, v]) => (
                  <li key={k}>
                    {k}: {pct(v)}
                  </li>
                ))}
              </ul>
              <p>
                Analytical regime: <span className="chip">{item.oiRegime || "—"}</span>
              </p>
              <p style={{ color: "var(--muted)", fontSize: 12 }}>Labels are hypotheses, not confirmed positioning facts.</p>
            </>
          )}
        </section>
      </div>

      <section className="card" style={{ marginTop: "var(--space-16)" }} id="chart-key-ma">
        <h3>Key MA test</h3>
        <p style={{ color: "var(--muted)", fontSize: 12 }}>
          ATR-normalized distance to the nearest configured key moving average. Filterable/sortable dimension only — not a
          strategy or funnel gate.
        </p>
        {km ? (
          <p>
            <span className="chip">{km.role === "RESISTANCE_TEST" ? "Resistance test" : "Support test"}</span> {km.type}
            {km.period} · distance {num(km.distance_atr, 3)} ATR · {km.test_bars} of last bars within threshold
          </p>
        ) : (
          <p style={{ color: "var(--muted)" }}>Not currently testing any key MA.</p>
        )}
      </section>

      <section className="card" style={{ marginTop: "var(--space-16)" }} id="chart-compression">
        <h3>
          Pre-breakout compression{" "}
          {item.compressionWarning ? <span className="chip warn">Compressing</span> : null}
        </h3>
        <p style={{ color: "var(--muted)", fontSize: 12 }}>
          Direction-agnostic early warning — range narrowing over the last 20 closed 1h bars, both below its own
          window average and trending down. Not a signal, not a direction call, not a strategy gate.
        </p>
        {item.compressionRatio != null ? (
          <p>
            Recent-half range is <b>{(item.compressionRatio * 100).toFixed(0)}%</b> of the older-half range over the
            lookback window.
          </p>
        ) : (
          <p style={{ color: "var(--muted)" }}>Not enough closed 1h bars yet to evaluate.</p>
        )}
      </section>

      <section className="card" style={{ marginTop: "var(--space-16)" }} id="chart-momentum-flow">
        <h3>Momentum flow</h3>
        <p style={{ color: "var(--muted)", fontSize: 12 }}>
          Signed acceleration versus this symbol’s own baseline
          {item.accelerationComposite != null ? ` · composite ${num(item.accelerationComposite)}×` : ""}.
          Markers are regime-state transitions — not BUY/SELL.
        </p>
        <MomentumFlowChart
          items={
            flow.length
              ? flow
              : (item.timeline || []).map((t) => ({
                  timestamp: t.ts,
                  momentumFlowPct: t.momentumFlowPct,
                  state: t.state,
                }))
          }
        />
      </section>

      <section className="card" style={{ marginTop: "var(--space-16)" }} id="chart-rolling-activity">
        <h3>Rolling activity (all timeframes)</h3>
        <p style={{ color: "var(--muted)", fontSize: 12 }}>
          Last 100 closed candles per timeframe, own baseline — degrades gracefully where less history exists.
        </p>
        <RollingActivityGrid data={rolling} />
      </section>

      <section className="card" style={{ marginTop: "var(--space-16)" }}>
        <h3>Entry analysis overlay</h3>
        {(item.entryOverlay || []).length === 0 ? (
          <p style={{ color: "var(--muted)" }}>No linked strategy signals for this symbol yet.</p>
        ) : (
          <ul>
            {(item.entryOverlay || []).map((e) => (
              <li key={e.id}>
                <Link href={`/signals/${e.id}`}>{e.id}</Link> {e.setup} {e.direction} {e.status} · entry {num(e.entry, 4)} SL{" "}
                {num(e.stopLoss, 4)} TP {num(e.takeProfit, 4)}
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="grid2" style={{ marginTop: "var(--space-16)" }}>
        <section className="card">
          <h3>Historical signal performance</h3>
          <p style={{ color: "var(--muted)" }}>{item.performance?.note || item.performance?.status}</p>
        </section>
        <section className="card">
          <h3>Alert quality</h3>
          <p style={{ color: "var(--muted)" }}>{item.alertQuality?.note}</p>
          <p>
            Early→peak:{" "}
            {item.alertQuality?.earlyToPeakMs != null ? `${Math.round(item.alertQuality.earlyToPeakMs / 60000)}m` : "—"}
          </p>
        </section>
      </div>
    </>
  );
}
