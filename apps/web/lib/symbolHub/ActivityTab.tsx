"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Breakdown = Record<string, { points?: number | null; maxPoints?: number; status?: string; score?: number | null }>;

type Item = {
  symbol: string;
  timeframe?: string;
  activityScore?: number | null;
  state?: string;
  direction?: string;
  relativeVolume?: number | null;
  relativePercentile?: number | null;
  activityAcceleration?: boolean;
  activityBreakout?: boolean;
  oiChange?: number | null;
  category?: string;
  pattern?: string | null;
  coverage?: string;
};

type AiContext = Record<string, unknown> | null;

function num(v: number | null | undefined, d = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return v.toFixed(d);
}
function pct(v: number | null | undefined, d = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${(v * 100).toFixed(d)}%`;
}

const TFS = ["1m", "5m", "15m", "30m", "1h", "4h", "1d"];

export function ActivityTab({ symbol }: { symbol: string }) {
  const [tf, setTf] = useState("15m");
  const [item, setItem] = useState<Item | null>(null);
  const [breakdown, setBreakdown] = useState<Breakdown>({});
  const [aiContext, setAiContext] = useState<AiContext>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!symbol) return;
    let cancelled = false;
    const pull = () => {
      api<{ item: Item; aiContext: AiContext; breakdown: Breakdown }>(`/api/v1/trading/activity/${symbol}?timeframe=${tf}`)
        .then((r) => {
          if (cancelled) return;
          setItem(r.item);
          setBreakdown(r.breakdown || {});
          setAiContext(r.aiContext);
          setErr("");
        })
        .catch((e) => {
          if (!cancelled) setErr(e.message);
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
      <div className="toolbar">
        {TFS.map((x) => (
          <button key={x} type="button" className={x === tf ? "primary" : ""} onClick={() => setTf(x)}>
            {x}
          </button>
        ))}
      </div>

      {err ? <p className="err">{err}</p> : null}
      {!item && !err ? <p style={{ color: "var(--muted)" }}>Loading {symbol} activity on {tf}…</p> : null}

      {item ? (
        <>
          <section className="card" style={{ marginTop: "var(--space-16)" }}>
            <h3>Activity · {num(item.activityScore, 0)}/100</h3>
            <div className="qa">
              <div>
                <b>State</b>
                <span className="chip">{item.state}</span>
              </div>
              <div>
                <b>Direction</b>
                <span>{item.direction}</span>
              </div>
              <div>
                <b>Category</b>
                <span>{item.category}</span>
              </div>
              <div>
                <b>Pattern</b>
                <span>{item.pattern || "—"}</span>
              </div>
              <div>
                <b>Relative volume</b>
                <span>{num(item.relativeVolume)}×</span>
              </div>
              <div>
                <b>Volatility percentile</b>
                <span>{num(item.relativePercentile, 0)}</span>
              </div>
              <div>
                <b>OI change</b>
                <span>{pct(item.oiChange)}</span>
              </div>
              <div>
                <b>Acceleration</b>
                <span>{item.activityAcceleration ? "yes" : "no"}</span>
              </div>
              <div>
                <b>Breakout</b>
                <span>{item.activityBreakout ? "yes" : "no"}</span>
              </div>
              <div>
                <b>Coverage</b>
                <span>{item.coverage}</span>
              </div>
            </div>
          </section>

          <section className="card" style={{ marginTop: "var(--space-16)" }}>
            <h3>Score breakdown</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-5)" }}>
              {Object.entries(breakdown).map(([k, v]) => (
                <div key={k} className="score-row">
                  <span>{k}</span>
                  <span className="bar meter-bar" style={{ width: "100%" }}>
                    <i style={{ width: `${((v.points || 0) / (v.maxPoints || 1)) * 100}%` }} />
                  </span>
                  <span style={{ textAlign: "right" }}>
                    {v.status !== "AVAILABLE" ? "n/a" : `${num(v.points, 1)}/${v.maxPoints}`}
                  </span>
                </div>
              ))}
              {Object.keys(breakdown).length === 0 ? <p style={{ color: "var(--muted)" }}>No breakdown on this snapshot.</p> : null}
            </div>
          </section>

          {aiContext ? (
            <section className="card" style={{ marginTop: "var(--space-16)" }}>
              <h3>AI context</h3>
              <div className="qa">
                {Object.entries(aiContext).map(([k, v]) => (
                  <div key={k}>
                    <b>{k.replaceAll("_", " ")}</b>
                    <span>{typeof v === "number" ? v.toFixed(2) : String(v ?? "—")}</span>
                  </div>
                ))}
              </div>
            </section>
          ) : null}
        </>
      ) : null}
    </>
  );
}
