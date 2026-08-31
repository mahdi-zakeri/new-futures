"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

const TFS = ["1m", "5m", "15m", "30m", "1h", "4h", "1d"];
const BOARDS = [
  ["flow", "Flow"],
  ["inflow", "Inflow"],
  ["outflow", "Outflow"],
  ["covering", "Covering"],
  ["divergence", "Divergence"],
  ["leverage", "Leverage"],
  ["oi_anomaly", "OI anomaly"],
  ["volume_anomaly", "Volume"],
];

type Row = {
  rank?: number;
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
  activityScore?: number | null;
  priceOiHypothesis?: string;
  positiveEvidence?: string[];
  negativeEvidence?: string[];
  decision?: { action?: string; long?: string; short?: string; reason?: string; required?: string[] };
  note?: string;
  venue?: string;
  marketScope?: string;
  mtfSummary?: Record<string, string | null>;
};

export default function FlowPage() {
  const [tf, setTf] = useState("15m");
  const [board, setBoard] = useState("flow");
  const [rows, setRows] = useState<Row[]>([]);
  const [picked, setPicked] = useState<Row | null>(null);
  const [detail, setDetail] = useState<Row | null>(null);
  const [timeline, setTimeline] = useState<{ ts?: number; score?: number; state?: string; bias?: string }[]>([]);
  const [err, setErr] = useState("");

  useEffect(() => {
    api<{ items: Row[] }>(`/api/v1/trading/flow?timeframe=${tf}&board=${board}&limit=80`)
      .then((r) => {
        setRows(r.items || []);
        setErr("");
      })
      .catch((e) => setErr(e.message));
  }, [tf, board]);

  useEffect(() => {
    if (!picked?.symbol) {
      setDetail(null);
      setTimeline([]);
      return;
    }
    api<{ item: Row }>(`/api/v1/trading/flow/${picked.symbol}?timeframe=${tf}`)
      .then((r) => setDetail(r.item))
      .catch(() => setDetail(picked));
    api<{ items: typeof timeline }>(`/api/v1/trading/flow/timeline/${picked.symbol}?timeframe=${tf}`)
      .then((r) => setTimeline(r.items || []))
      .catch(() => setTimeline([]));
  }, [picked, tf]);

  const shown = useMemo(() => detail || picked, [detail, picked]);

  return (
    <main>
      <h2>Capital Flow Intelligence</h2>
      <p style={{ color: "var(--muted)" }}>
        Participation and positioning hypotheses on Ourbit futures. Not activity (تحرک). Not smart money. Score and
        confidence are separate. Liquidations and spot are not in this feed.
      </p>
      <div className="toolbar">
        {TFS.map((x) => (
          <button key={x} className={x === tf ? "primary" : ""} type="button" onClick={() => setTf(x)}>
            {x}
          </button>
        ))}
      </div>
      <div className="toolbar">
        {BOARDS.map(([id, label]) => (
          <button key={id} className={id === board ? "primary" : ""} type="button" onClick={() => setBoard(id)}>
            {label}
          </button>
        ))}
      </div>
      {err ? <p className="err">{err}</p> : null}
      <div className="grid2">
        <section className="card">
          <h3>Scanner</h3>
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Symbol</th>
                <th>Score</th>
                <th>Conf</th>
                <th>State</th>
                <th>Bias</th>
                <th>RVOL</th>
                <th>OI</th>
                <th>Lev</th>
                <th>Q</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.symbol} onClick={() => setPicked(r)} style={{ cursor: "pointer" }}>
                  <td>{r.rank}</td>
                  <td>
                    <Link href={`/chart?symbol=${r.symbol}`}>{r.symbol}</Link>
                  </td>
                  <td>{r.capitalFlowScore ?? "—"}</td>
                  <td>{r.confidence ?? "—"}</td>
                  <td>{r.flowState}</td>
                  <td>{r.flowBias}</td>
                  <td>{r.relativeVolume != null ? r.relativeVolume.toFixed(2) : "—"}</td>
                  <td>{r.oiChange != null ? `${(r.oiChange * 100).toFixed(1)}%` : "n/a"}</td>
                  <td>{r.leveragePressure}</td>
                  <td>{r.dataQuality}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card">
          <h3>Coin detail</h3>
          {!shown ? (
            <p style={{ color: "var(--muted)" }}>Select a row.</p>
          ) : (
            <>
              <p>
                <b>{shown.symbol}</b> · {shown.flowState} · score {shown.capitalFlowScore ?? "—"} / conf {shown.confidence ?? "—"}
              </p>
              <p style={{ color: "var(--muted)" }}>
                {shown.marketScope} ({shown.venue || "ourbit"}). Activity {shown.activityScore ?? "—"}. Hypothesis:{" "}
                {shown.priceOiHypothesis}
              </p>
              <p>
                Position analysis — LONG {shown.decision?.long || "WAIT"} · SHORT {shown.decision?.short || "WAIT"} ·{" "}
                {shown.decision?.action}
              </p>
              <p>{shown.decision?.reason}</p>
              <h4>Positive evidence</h4>
              <ul>
                {(shown.positiveEvidence || []).map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
              <h4>Contradictions / gaps</h4>
              <ul>
                {(shown.negativeEvidence || []).map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
              {shown.mtfSummary ? (
                <>
                  <h4>Multi-timeframe</h4>
                  <p>{TFS.map((t) => `${t}: ${shown.mtfSummary?.[t] || "—"}`).join(" · ")}</p>
                </>
              ) : null}
              <h4>Timeline</h4>
              <ul>
                {timeline.slice(-12).map((e, i) => (
                  <li key={i}>
                    {e.state} · score {e.score} · {e.bias}
                  </li>
                ))}
              </ul>
              <p style={{ color: "var(--muted)", fontSize: 12 }}>{shown.note}</p>
            </>
          )}
        </section>
      </div>
    </main>
  );
}
