"use client";

import { FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function WatchlistsPage() {
  const [items, setItems] = useState<Record<string, string[]>>({});
  const [name, setName] = useState("My Favorites");
  const [symbol, setSymbol] = useState("");
  const [matrix, setMatrix] = useState<Record<string, Record<string, { activityScore?: number | null } | null>>>({});
  const [newsScore, setNewsScore] = useState<Record<string, number>>({});
  const load = () => api<{ items: Record<string, string[]> }>("/api/v1/watchlists").then((r) => setItems(r.items));
  useEffect(() => {
    load().catch(() => undefined);
  }, []);
  useEffect(() => {
    const symbols = [...new Set(Object.values(items).flat())];
    if (!symbols.length) return;
    api<{ items: { symbol: string; "1m"?: { activityScore?: number }; "5m"?: { activityScore?: number }; "15m"?: { activityScore?: number }; "1h"?: { activityScore?: number } }[] }>(
      `/api/v1/trading/activity/matrix?symbols=${symbols.join(",")}`
    )
      .then((r) => {
        const next: Record<string, Record<string, { activityScore?: number | null } | null>> = {};
        for (const row of r.items || []) next[row.symbol] = row as Record<string, { activityScore?: number | null } | null>;
        setMatrix(next);
        api<{ items: { symbol: string; newsScore?: number }[] }>("/api/v1/news/watchlist")
          .then((nr) => {
            const scores: Record<string, number> = {};
            for (const row of nr.items || []) scores[row.symbol] = Number(row.newsScore || 0);
            setNewsScore(scores);
          })
          .catch(() => undefined);
      })
      .catch(() => undefined);
  }, [items]);
  async function add(e: FormEvent) {
    e.preventDefault();
    await fetch("/api/v1/watchlists/add", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, symbol }),
    });
    load();
  }
  return (
    <main className="card">
      <h2>Watchlists</h2>
      <form className="toolbar" onSubmit={add}>
        <select value={name} onChange={(e) => setName(e.target.value)}>
          {Object.keys(items).map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
        <input value={symbol} onChange={(e) => setSymbol(e.target.value)} placeholder="BTW_USDT" />
        <button className="primary">Add</button>
      </form>
      {Object.entries(items).map(([k, v]) => (
        <div key={k}>
          <p>
            <b>{k}</b>
          </p>
          <table>
            <thead>
              <tr>
                <th>Symbol</th>
                <th>1m</th>
                <th>5m</th>
                <th>15m</th>
                <th>1h</th>
                <th>News</th>
              </tr>
            </thead>
            <tbody>
              {v.map((s) => (
                <tr key={s}>
                  <td className="sym">{s}</td>
                  {(["1m", "5m", "15m", "1h"] as const).map((tf) => (
                    <td key={tf}>{matrix[s]?.[tf]?.activityScore ?? "—"}</td>
                  ))}
                  <td>{newsScore[s] ? newsScore[s].toFixed(0) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {v.length === 0 ? <p style={{ color: "var(--muted)" }}>empty</p> : null}
        </div>
      ))}
    </main>
  );
}
