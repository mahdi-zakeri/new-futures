"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/lib/ui/States";
import { formatDateTime } from "@/lib/time";

type Sig = {
  id: string;
  symbol: string;
  direction: string;
  strategy: string;
  confidenceScore: number;
  status: string;
  timeframe: string;
  createdAt: number;
  setup?: string;
};

export function SignalsTab({ symbol }: { symbol: string }) {
  const [items, setItems] = useState<Sig[]>([]);
  const [err, setErr] = useState("");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!symbol) return;
    api<{ items: Sig[] }>(`/api/v1/trading/signals?symbol=${symbol}`)
      .then((r) => {
        setItems(r.items || []);
        setErr("");
      })
      .catch((e) => setErr(e.message))
      .finally(() => setReady(true));
  }, [symbol]);

  if (err) return <ErrorState>{err}</ErrorState>;
  if (!ready) return <LoadingSkeleton />;
  if (items.length === 0) return <EmptyState>No signals for {symbol} yet.</EmptyState>;

  return (
    <section className="card table-scroll">
      <table>
        <thead>
          <tr>
            <th>Created</th>
            <th>Direction</th>
            <th>Strategy</th>
            <th>Setup</th>
            <th>Timeframe</th>
            <th>Confidence</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {items.map((s) => (
            <tr key={s.id}>
              <td>
                <Link href={`/signals/${s.id}`}>{formatDateTime(s.createdAt)}</Link>
              </td>
              <td className={s.direction === "LONG" ? "up" : s.direction === "SHORT" ? "down" : undefined}>{s.direction}</td>
              <td>{s.strategy}</td>
              <td>{s.setup || "—"}</td>
              <td>{s.timeframe}</td>
              <td>{s.confidenceScore != null ? s.confidenceScore.toFixed(0) : "—"}</td>
              <td>
                <span className="chip">{s.status}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
