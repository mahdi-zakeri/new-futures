"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/time";

type Row = {
  symbol: string;
  capitalFlowScore?: number | null;
  confidence?: number | null;
  flowState?: string;
  flowBias?: string;
  relativeVolume?: number | null;
  oiChange?: number | null;
  leveragePressure?: string;
  dataQuality?: string;
  chaseRisk?: boolean;
  priceOiHypothesis?: string;
  positiveEvidence?: string[];
  negativeEvidence?: string[];
  decision?: { action?: string; long?: string; short?: string; reason?: string; required?: string[] };
  note?: string;
  venue?: string;
  marketScope?: string;
  mtfSummary?: Record<string, string | null>;
};

type TimelinePoint = { ts?: number; score?: number; state?: string; bias?: string };

const TFS = ["1m", "5m", "15m", "30m", "1h", "4h", "1d"];

function num(v: number | null | undefined, d = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return v.toFixed(d);
}
function pct(v: number | null | undefined, d = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${(v * 100).toFixed(d)}%`;
}

export function FlowTab({ symbol }: { symbol: string }) {
  const [tf, setTf] = useState("15m");
  const [item, setItem] = useState<Row | null>(null);
  const [timeline, setTimeline] = useState<TimelinePoint[]>([]);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!symbol) return;
    let cancelled = false;
    const pull = () => {
      api<{ item: Row }>(`/api/v1/trading/flow/${symbol}?timeframe=${tf}`)
        .then((r) => {
          if (cancelled) return;
          setItem(r.item);
          setErr("");
        })
        .catch((e) => {
          if (!cancelled) setErr(e.message);
        });
      api<{ items: TimelinePoint[] }>(`/api/v1/trading/flow/timeline/${symbol}?timeframe=${tf}`)
        .then((r) => {
          if (!cancelled) setTimeline(r.items || []);
        })
        .catch(() => {
          if (!cancelled) setTimeline([]);
        });
    };
    pull();
    const id = setInterval(pull, 8000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [symbol, tf]);

  return (
    <>
      <p style={{ color: "var(--muted)" }}>
        Participation and positioning hypotheses. Not activity (تحرک). Not smart money. Liquidations and spot are not in
        this feed.
      </p>
      <div className="toolbar">
        {TFS.map((x) => (
          <button key={x} type="button" className={x === tf ? "primary" : ""} onClick={() => setTf(x)}>
            {x}
          </button>
        ))}
      </div>

      {err ? <p className="err">{err}</p> : null}
      {!item && !err ? <p style={{ color: "var(--muted)" }}>Loading {symbol} flow on {tf}…</p> : null}

      {item ? (
        <>
          <section className="card" style={{ marginTop: "var(--space-16)" }}>
            <h3>Capital flow · {num(item.capitalFlowScore, 0)}/100 · confidence {num(item.confidence, 0)}</h3>
            <div className="qa">
              <div>
                <b>State</b>
                <span className="chip">{item.flowState}</span>
              </div>
              <div>
                <b>Bias</b>
                <span>{item.flowBias}</span>
              </div>
              <div>
                <b>Hypothesis</b>
                <span>{item.priceOiHypothesis}</span>
              </div>
              <div>
                <b>Relative volume</b>
                <span>{num(item.relativeVolume)}×</span>
              </div>
              <div>
                <b>OI change</b>
                <span>{pct(item.oiChange)}</span>
              </div>
              <div>
                <b>Leverage pressure</b>
                <span>{item.leveragePressure}</span>
              </div>
              <div>
                <b>Data quality</b>
                <span>{item.dataQuality}</span>
              </div>
              <div>
                <b>Chase risk</b>
                <span className={item.chaseRisk ? "down" : undefined}>{item.chaseRisk ? "yes" : "no"}</span>
              </div>
            </div>
            {item.note ? <p style={{ color: "var(--muted)", fontSize: 12 }}>{item.note}</p> : null}
          </section>

          {item.decision ? (
            <section className="card" style={{ marginTop: "var(--space-16)" }}>
              <h3>Decision (analytical, not executed)</h3>
              <p>
                <span className="chip">{item.decision.action}</span> {item.decision.reason}
              </p>
              <p style={{ color: "var(--muted)", fontSize: 12 }}>
                Long: {item.decision.long || "—"} · Short: {item.decision.short || "—"}
              </p>
            </section>
          ) : null}

          <div className="grid2" style={{ marginTop: "var(--space-16)" }}>
            <section className="card">
              <h3>Positive evidence</h3>
              <ul>
                {(item.positiveEvidence || []).map((x) => (
                  <li key={x}>+ {x}</li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h3>Negative evidence</h3>
              <ul>
                {(item.negativeEvidence || []).map((x) => (
                  <li key={x}>- {x}</li>
                ))}
              </ul>
            </section>
          </div>

          {item.mtfSummary ? (
            <section className="card" style={{ marginTop: "var(--space-16)" }}>
              <h3>Multi-timeframe summary</h3>
              <div className="qa">
                {Object.entries(item.mtfSummary).map(([k, v]) => (
                  <div key={k}>
                    <b>{k}</b>
                    <span>{v || "—"}</span>
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          <section className="card" style={{ marginTop: "var(--space-16)" }}>
            <h3>Score/bias timeline</h3>
            {timeline.length === 0 ? (
              <p style={{ color: "var(--muted)" }}>No timeline samples yet.</p>
            ) : (
              <ul style={{ margin: 0, paddingLeft: 18, maxHeight: 240, overflow: "auto" }}>
                {timeline
                  .slice()
                  .reverse()
                  .slice(0, 40)
                  .map((t, i) => (
                    <li key={t.ts ?? i}>
                      {formatDateTime(t.ts)} · score {num(t.score, 0)} · {t.state} · {t.bias}
                    </li>
                  ))}
              </ul>
            )}
          </section>
        </>
      ) : null}
    </>
  );
}
