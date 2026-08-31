"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";

export default function BacktestDetailPage() {
  const params = useParams<{ id: string }>();
  const [row, setRow] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api<Record<string, unknown>>(`/api/v1/trading/backtests/${params.id}`)
      .then(setRow)
      .catch((e) => setErr(e.message));
  }, [params.id]);
  if (err) return <p className="err">{err}</p>;
  if (!row) return <p>Loading…</p>;
  const curve = (row.equity_curve as { equity?: number }[]) || [];
  const ys = curve.map((p) => Number(p.equity || 0));
  const min = Math.min(...ys, 0);
  const max = Math.max(...ys, 1);
  const w = 420;
  const h = 120;
  const pts = ys
    .map((y, i) => {
      const x = ys.length > 1 ? (i / (ys.length - 1)) * w : 0;
      const yy = h - ((y - min) / (max - min || 1)) * h;
      return `${x},${yy}`;
    })
    .join(" ");
  return (
    <main className="grid2">
      <section className="card">
        <h2>Results {String(row.symbol)}</h2>
        <div className="qa">
          {["assumptionsVersion", "total_return", "win_rate", "profit_factor", "sharpe", "sortino", "max_drawdown", "number_of_trades", "fees", "slippage_paid", "funding", "leverage", "dataGaps"].map((k) => (
            <div key={k}>
              <b>{k}</b>
              <span>{String(row[k] ?? (k === "assumptionsVersion" ? 1 : ""))}</span>
            </div>
          ))}
        </div>
        <h2>Session</h2>
        <pre style={{ fontSize: 11 }}>{JSON.stringify(row.by_session, null, 2)}</pre>
        <h2>Regime</h2>
        <pre style={{ fontSize: 11 }}>{JSON.stringify(row.by_regime, null, 2)}</pre>
      </section>
      <section className="card">
        <h2>Equity</h2>
        {ys.length ? (
          <svg viewBox={`0 0 ${w} ${h}`} width="100%" height={h} role="img" aria-label="equity curve">
            <polyline fill="none" stroke="var(--primary)" strokeWidth="2" points={pts} />
          </svg>
        ) : (
          <p>No curve</p>
        )}
        <h2>Monthly</h2>
        <pre style={{ fontSize: 11 }}>{JSON.stringify(row.monthly_returns, null, 2)}</pre>
        <h2>Trades</h2>
        <pre style={{ fontSize: 11, maxHeight: 280, overflow: "auto" }}>{JSON.stringify(row.trades, null, 2)}</pre>
      </section>
    </main>
  );
}
