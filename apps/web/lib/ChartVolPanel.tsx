"use client";

import Link from "next/link";
import { AnalyticBars } from "./AnalyticBars";
import { pct, type ChartVolInsight, type ExpansionEvent } from "./chartAnalytics";
import { formatChartTime } from "./time";

type VeRow = {
  symbol?: string;
  signalScore?: number | null;
  signalState?: string;
  direction?: string;
  volatilityRatio?: number | null;
  volumeRatio?: number | null;
  directionalEfficiency?: number | null;
  oiChange?: number | null;
  coverage?: string;
  dataFreshness?: string;
  avgAbsoluteChange?: number | null;
  historicalBaseline7d?: number | null;
  scoreBreakdown?: Record<string, { points?: number | null; maxPoints?: number; status?: string }>;
};

type Props = {
  symbol: string;
  insight: ChartVolInsight | null;
  ve: VeRow | null;
  veErr?: string;
  selectedEvent?: ExpansionEvent | null;
  onSelectEvent?: (e: ExpansionEvent) => void;
};

export function ChartVolPanel({ symbol, insight, ve, veErr, selectedEvent, onSelectEvent }: Props) {
  const events = insight?.events || [];
  const live = insight?.liveWatch;
  const range = insight?.range;

  return (
    <section className="card" style={{ marginTop: 12 }}>
      <div className="toolbar" style={{ justifyContent: "space-between", alignItems: "baseline" }}>
        <h3 style={{ margin: 0 }}>Vol expansion · predictive watch</h3>
        <Link className="chip" href={`/symbol/${symbol}?tab=vol-expansion`}>
          Full analysis →
        </Link>
      </div>
      <p style={{ color: "var(--muted)", fontSize: 12, marginTop: 6 }}>
        Quiet compression then a jump candle (e.g. avg |Δ| &lt; 0.2% for many bars → one bar expands). Analytical watch —
        not a BUY/SELL. Use <b>Range</b> drag on the chart to measure a quiet window.
      </p>

      {insight?.note ? <p style={{ fontSize: 13 }}>{insight.note}</p> : null}

      {range ? (
        <div className="qa" style={{ marginBottom: 12 }}>
          <div>
            <b>Selected range</b>
            <span>
              {formatChartTime(range.startTs)} → {formatChartTime(range.endTs)} · {range.bars} bars
            </span>
          </div>
          <div>
            <b>Avg |Δ|</b>
            <span className={range.avgAbsChange != null && range.avgAbsChange < 0.002 ? "up" : ""}>
              {pct(range.avgAbsChange)}
              {range.avgAbsChange != null && range.avgAbsChange < 0.002 ? " · quiet" : ""}
            </span>
          </div>
          <div>
            <b>Max bar |Δ|</b>
            <span>{pct(range.maxAbsChange)}</span>
          </div>
          <div>
            <b>Net</b>
            <span className={range.signedNet != null && range.signedNet >= 0 ? "up" : "down"}>{pct(range.signedNet)}</span>
          </div>
        </div>
      ) : null}

      {live ? (
        <div className="banner" style={{ marginBottom: 12, padding: 12, border: "1px solid var(--line)" }}>
          <div className="toolbar" style={{ justifyContent: "space-between" }}>
            <span>
              <span className="chip">{live.label}</span>{" "}
              <span className="chip">{live.direction}</span> watch score <b>{live.watchScore}</b>/100
            </span>
            <span style={{ color: "var(--muted)", fontSize: 12 }}>{formatChartTime(live.ts)}</span>
          </div>
          <p style={{ margin: "8px 0 0", fontSize: 13 }}>
            Quiet avg {pct(live.quietAvgAbs)} → jump {pct(live.jumpAbs)} ({live.expansionRatio.toFixed(1)}×)
            {live.volumeRatio != null ? ` · volume ${live.volumeRatio.toFixed(1)}× quiet` : ""}
          </p>
        </div>
      ) : null}

      <div className="grid2">
        <div>
          <h4 style={{ marginTop: 0 }}>Auto compression→expansion</h4>
          {events.length === 0 ? (
            <p style={{ color: "var(--muted)", fontSize: 12 }}>No quiet→jump events in loaded candles yet.</p>
          ) : (
            <ul style={{ listStyle: "none", margin: 0, padding: 0, maxHeight: 200, overflow: "auto" }}>
              {events
                .slice()
                .reverse()
                .slice(0, 12)
                .map((e) => (
                  <li key={`${e.jumpIdx}-${e.ts}`}>
                    <button
                      type="button"
                      className={selectedEvent?.jumpIdx === e.jumpIdx ? "primary" : ""}
                      style={{ width: "100%", textAlign: "left", marginBottom: 4 }}
                      onClick={() => onSelectEvent?.(e)}
                    >
                      {formatChartTime(e.ts)} · {e.label} · score {e.watchScore} · {e.direction} · quiet{" "}
                      {pct(e.quietAvgAbs)} → {pct(e.jumpAbs)}
                    </button>
                  </li>
                ))}
            </ul>
          )}
        </div>
        <div>
          <h4 style={{ marginTop: 0 }}>Live Ourbit vol board</h4>
          {veErr ? <p className="err">{veErr}</p> : null}
          {!ve && !veErr ? <p style={{ color: "var(--muted)", fontSize: 12 }}>Waiting for vol-expansion ingest…</p> : null}
          {ve ? (
            <>
              <div className="qa">
                <div>
                  <b>State</b>
                  <span>
                    <span className="chip">{ve.signalState}</span> {ve.direction}
                  </span>
                </div>
                <div>
                  <b>Score</b>
                  <span>{ve.signalScore != null ? `${Number(ve.signalScore).toFixed(0)}/100` : "—"}</span>
                </div>
                <div>
                  <b>Vol×</b>
                  <span>{ve.volatilityRatio != null ? `${Number(ve.volatilityRatio).toFixed(2)}×` : "—"}</span>
                </div>
                <div>
                  <b>Volume×</b>
                  <span>{ve.volumeRatio != null ? `${Number(ve.volumeRatio).toFixed(2)}×` : "—"}</span>
                </div>
                <div>
                  <b>Efficiency</b>
                  <span>{pct(ve.directionalEfficiency, 0)}</span>
                </div>
                <div>
                  <b>Coverage</b>
                  <span>
                    {ve.coverage} · {ve.dataFreshness}
                  </span>
                </div>
              </div>
              {ve.scoreBreakdown ? (
                <AnalyticBars
                  title="Score components"
                  mode="magnitude"
                  items={Object.entries(ve.scoreBreakdown).map(([k, v]) => ({
                    label: k.replace(/([A-Z])/g, " $1").trim().slice(0, 14),
                    value: v.status === "AVAILABLE" ? v.points ?? 0 : null,
                  }))}
                  format={(x) => x.toFixed(0)}
                />
              ) : null}
            </>
          ) : null}
        </div>
      </div>
    </section>
  );
}
