"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/time";
import { EmptyState } from "@/lib/ui/States";

type Alert = {
  id?: string;
  type: string;
  symbol: string;
  severity: string;
  message: string;
  explanation?: string;
  score?: number;
  ts: number;
  acknowledged?: boolean;
};

function sevTone(s: string) {
  const u = (s || "").toUpperCase();
  if (u === "CRITICAL" || u === "HIGH") return "down";
  if (u === "WARNING") return "warn";
  return "";
}

export default function AlertsPage() {
  const [items, setItems] = useState<Alert[]>([]);
  const [notes, setNotes] = useState<{ type: string; message: string; ts: number }[]>([]);
  const [sev, setSev] = useState<string>("ALL");
  const [acked, setAcked] = useState<"active" | "acked" | "all">("all");
  const load = () => {
    api<{ items: Alert[] }>("/api/v1/alerts").then((r) => setItems(r.items)).catch(() => undefined);
    api<{ items: { type: string; message: string; ts: number }[] }>("/api/v1/trading/notifications")
      .then((r) => setNotes(r.items || []))
      .catch(() => undefined);
  };
  useEffect(() => {
    load();
    const id = setInterval(load, 4000);
    return () => clearInterval(id);
  }, []);
  async function ack(id?: string) {
    if (!id) return;
    await fetch("/api/v1/alerts/ack", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id }),
    });
    load();
  }
  const shown = useMemo(() => {
    return items.filter((a) => {
      if (sev !== "ALL" && (a.severity || "").toUpperCase() !== sev) return false;
      if (acked === "active" && a.acknowledged) return false;
      if (acked === "acked" && !a.acknowledged) return false;
      return true;
    });
  }, [items, sev, acked]);

  return (
    <main>
      <div className="page-head">
        <h1>Alert center</h1>
        <p className="page-kicker">Market and system warnings. Performance risk alerts live on Performance.</p>
      </div>
      <div className="toolbar">
        {["ALL", "CRITICAL", "HIGH", "WARNING", "INFO"].map((s) => (
          <button key={s} type="button" className={sev === s ? "primary" : ""} onClick={() => setSev(s)}>
            {s}
          </button>
        ))}
        <button type="button" className={acked === "active" ? "primary" : ""} onClick={() => setAcked("active")}>
          Active
        </button>
        <button type="button" className={acked === "acked" ? "primary" : ""} onClick={() => setAcked("acked")}>
          Acked
        </button>
        <button type="button" className={acked === "all" ? "primary" : ""} onClick={() => setAcked("all")}>
          All
        </button>
      </div>
      <section className="card table-scroll">
        {shown.length === 0 ? <EmptyState>No alerts for this filter.</EmptyState> : null}
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Sev</th>
              <th>Rule</th>
              <th>Symbol</th>
              <th className="num">Score</th>
              <th>Reason</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {shown.map((a, i) => (
              <tr key={a.id || i}>
                <td>{formatDateTime(a.ts)}</td>
                <td>
                  <span className={`chip ${sevTone(a.severity)}`}>{a.severity}</span>
                </td>
                <td>{a.type}</td>
                <td className="sym">
                  <Link href={`/symbol/${a.symbol}`}>{a.symbol}</Link>
                </td>
                <td className="num">{a.score}</td>
                <td>{a.explanation || a.message}</td>
                <td>
                  {a.acknowledged ? (
                    "acked"
                  ) : (
                    <button type="button" onClick={() => ack(a.id)}>
                      ack
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="card" style={{ marginTop: 12 }}>
        <h2>In-app notifications</h2>
        {notes.length === 0 ? <EmptyState>No notifications.</EmptyState> : null}
        <ul style={{ margin: 0, paddingLeft: 18 }}>
          {notes.map((n, i) => (
            <li key={i}>
              {n.ts ? `${formatDateTime(n.ts)} · ` : ""}
              {n.type}: {n.message}
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
