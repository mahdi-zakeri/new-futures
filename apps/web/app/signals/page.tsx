"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { fmtNum, fmtPrice, fmtScore } from "@/lib/format";
import { EmptyState, ErrorState } from "@/lib/ui/States";

type Sig = {
  id: string;
  symbol: string;
  direction: string;
  strategy: string;
  confidenceScore: number;
  entry: number;
  stopLoss: number;
  takeProfit: number;
  riskReward: number;
  timeframe: string;
  marketRegime: string;
  session: string;
  status: string;
  createdAt: number;
  setup?: string;
  quality?: string;
  aiContext?: {
    status?: string;
    aiConfidence?: number;
    newsConfidence?: number;
  };
};

export default function SignalsPage() {
  const [items, setItems] = useState<Sig[]>([]);
  const [status, setStatus] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => {
    const load = () => {
      const q = status ? `&status=${status}` : "";
      api<{ items: Sig[] }>(`/api/v1/trading/signals?${q}`)
        .then((r) => {
          setItems(r.items ?? []);
          setErr("");
        })
        .catch((e) => setErr(e.message));
    };
    load();
    const id = setInterval(load, 4000);
    return () => clearInterval(id);
  }, [status]);
  return (
    <main>
      <div className="page-head">
        <h1>Signals</h1>
        <p className="page-kicker">
          Confidence is rule-condition strength / 100, not a probability of profit. WAITING_ENTRY = valid, unfilled.
          TRIGGERED / ACTIVE = fill / open paper position.
        </p>
      </div>
      <div className="toolbar">
        {["", "WAITING_ENTRY", "TRIGGERED", "ACTIVE", "CANDIDATE", "INVALIDATED", "EXPIRED", "TP1_HIT", "SL_HIT"].map((s) => (
          <button key={s || "all"} type="button" className={s === status ? "primary" : ""} onClick={() => setStatus(s)}>
            {s || "all"}
          </button>
        ))}
      </div>
      {err ? <ErrorState>{err}</ErrorState> : null}
      {!err && items.length === 0 ? (
        <EmptyState>
          No rows yet. Wait for the worker to fetch klines. Signals are produced only when a strategy evaluates market data.
        </EmptyState>
      ) : null}
      <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Symbol</th>
            <th>Dir</th>
            <th>Strategy</th>
            <th>Setup</th>
            <th>Grade</th>
            <th className="num">Conf</th>
            <th className="num">Entry</th>
            <th className="num">Stop</th>
            <th className="num">Target</th>
            <th className="num">R:R</th>
            <th>TF</th>
            <th>Regime</th>
            <th>Session</th>
            <th>Status</th>
            <th>Rule</th>
            <th>AI</th>
            <th>News</th>
            <th>Policy</th>
          </tr>
        </thead>
        <tbody>
          {items.map((s) => (
            <tr key={s.id}>
              <td className="sym">
                <Link href={`/signals/${s.id}`}>{s.symbol}</Link>{" "}
                <Link href={`/chart?symbol=${s.symbol}`} style={{ color: "var(--muted)", fontSize: 11 }}>
                  chart
                </Link>
              </td>
              <td className={s.direction === "LONG" ? "up" : "down"}>{s.direction}</td>
              <td>{s.strategy}</td>
              <td>{s.setup ?? "—"}</td>
              <td>{s.quality ?? "—"}</td>
              <td className="num">{fmtScore(s.confidenceScore)}</td>
              <td className="num">{fmtPrice(s.entry)}</td>
              <td className="num">{fmtPrice(s.stopLoss)}</td>
              <td className="num">{fmtPrice(s.takeProfit)}</td>
              <td className="num">{fmtNum(s.riskReward)}</td>
              <td>{s.timeframe}</td>
              <td>{s.marketRegime}</td>
              <td>{s.session}</td>
              <td>{s.status}</td>
              <td className="num">{fmtScore(s.confidenceScore)}</td>
              <td className="num">{s.aiContext?.aiConfidence != null ? fmtScore(s.aiContext.aiConfidence) : "—"}</td>
              <td className="num">{s.aiContext?.newsConfidence != null ? fmtScore(s.aiContext.newsConfidence) : "—"}</td>
              <td>{s.aiContext?.status || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </main>
  );
}
