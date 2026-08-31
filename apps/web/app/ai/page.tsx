"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/time";

type Status = {
  enabled?: boolean;
  status?: string;
  circuitOpen?: boolean;
  provider?: string;
  spendToday?: number;
  budgetUsd?: number;
  queueDepth?: number;
  dropped?: number;
  requests?: number;
  cacheHits?: number;
  failures?: number;
};

type News = {
  id?: string;
  title?: string;
  summary?: string;
  eventType?: string;
  direction?: string;
  impactNow?: string;
  impact?: string;
  confirmation?: string;
  publishedAt?: number;
  source?: string;
  symbol?: string;
  assets?: string[];
};

type AiSig = {
  id: string;
  symbol: string;
  direction: string;
  status: string;
  ruleScore?: number;
  aiContext?: {
    status?: string;
    bias?: string;
    aiConfidence?: number;
    newsConfidence?: number;
    summary?: string;
  };
};

export default function AiPage() {
  const [st, setSt] = useState<Status | null>(null);
  const [news, setNews] = useState<News[]>([]);
  const [events, setEvents] = useState<News[]>([]);
  const [sigs, setSigs] = useState<AiSig[]>([]);
  const [cost, setCost] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState("");
  const [q, setQ] = useState("");
  const [answer, setAnswer] = useState("");

  function load() {
    Promise.all([
      api<Status>("/api/v1/ai/status"),
      api<{ items: News[] }>("/api/v1/ai/news"),
      api<{ items: News[] }>("/api/v1/ai/events"),
      api<{ items: AiSig[] }>("/api/v1/ai/signals"),
      api<Record<string, unknown>>("/api/v1/ai/cost"),
    ])
      .then(([a, b, c, d, e]) => {
        setSt(a);
        setNews(b.items || []);
        setEvents(c.items || []);
        setSigs(d.items || []);
        setCost(e);
        setErr("");
      })
      .catch((e) => setErr(e.message));
  }

  useEffect(() => {
    load();
    const id = setInterval(load, 6000);
    return () => clearInterval(id);
  }, []);

  async function research() {
    if (!q.trim()) return;
    setAnswer("…");
    try {
      const r = await api<{ research?: { answer?: string } }>("/api/v1/ai/research", {
        method: "POST",
        body: JSON.stringify({ question: q }),
      });
      setAnswer(r.research?.answer || "no answer");
    } catch (e) {
      setAnswer(e instanceof Error ? e.message : "unavailable");
    }
  }

  const remain = Math.max(0, Number(st?.budgetUsd || 0) - Number(st?.spendToday || 0));

  return (
    <main>
      <h2>AI Intelligence</h2>
      <p style={{ color: "var(--muted)" }}>
        Side-car analysis on top of the rule engine. Labels are confirmation / contradiction / news — never a buy order.
      </p>
      {err ? <p className="err">{err}</p> : null}
      <div className="kpis kpis6">
        <div className="kpi">
          <span>Status</span>
          <strong>{st?.status || "—"}</strong>
        </div>
        <div className="kpi">
          <span>Spend today</span>
          <strong>${Number(st?.spendToday || 0).toFixed(4)}</strong>
        </div>
        <div className="kpi">
          <span>Budget left</span>
          <strong>${remain.toFixed(2)}</strong>
        </div>
        <div className="kpi">
          <span>Queue</span>
          <strong>{st?.queueDepth ?? 0}</strong>
        </div>
        <div className="kpi">
          <span>Cache hits</span>
          <strong>{st?.cacheHits ?? 0}</strong>
        </div>
        <div className="kpi">
          <span>Failures</span>
          <strong>{st?.failures ?? 0}</strong>
        </div>
      </div>
      <div className="grid2">
        <section className="card">
          <h2>News signals</h2>
          {events.length === 0 ? (
            <p style={{ color: "var(--muted)" }}>No clustered events yet. RSS is idle until feeds are configured.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>When</th>
                  <th>Type</th>
                  <th>Dir</th>
                  <th>Impact</th>
                  <th>Conf</th>
                  <th>Summary</th>
                </tr>
              </thead>
              <tbody>
                {events.slice(0, 20).map((n) => (
                  <tr key={n.id}>
                    <td>{n.publishedAt ? formatDateTime(n.publishedAt) : "—"}</td>
                    <td>{n.eventType}</td>
                    <td className={n.direction === "BULLISH" ? "up" : n.direction === "BEARISH" ? "down" : ""}>
                      {n.direction}
                    </td>
                    <td>{n.impactNow || n.impact}</td>
                    <td>{n.confirmation}</td>
                    <td>{n.summary || n.title}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <section className="card">
          <h2>Cost / health</h2>
          <p>
            Provider {String(st?.provider || "—")} · circuit {st?.circuitOpen ? "OPEN" : "closed"} · dropped {st?.dropped ?? 0}
          </p>
          <p style={{ color: "var(--muted)", fontSize: 12 }}>
            Daily cap {st?.budgetUsd} USD. P3/P4 tasks drop first when the queue or budget is hot.
          </p>
          <pre style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>{JSON.stringify(cost?.byTask || {}, null, 2)}</pre>
        </section>
      </div>
      <section className="card" style={{ marginTop: "var(--space-16)" }}>
        <h2>AI-stamped signals</h2>
        <table>
          <thead>
            <tr>
              <th>Symbol</th>
              <th>Dir</th>
              <th>Rule</th>
              <th>AI</th>
              <th>News</th>
              <th>Policy</th>
              <th>Summary</th>
            </tr>
          </thead>
          <tbody>
            {sigs.map((s) => (
              <tr key={s.id}>
                <td className="sym">
                  <Link href={`/signals/${s.id}`}>{s.symbol}</Link>
                </td>
                <td className={s.direction === "LONG" ? "up" : "down"}>{s.direction}</td>
                <td>{s.ruleScore ?? "—"}</td>
                <td>{s.aiContext?.aiConfidence ?? "—"}</td>
                <td>{s.aiContext?.newsConfidence ?? "—"}</td>
                <td>{s.aiContext?.status || "—"}</td>
                <td>{s.aiContext?.summary}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="card" style={{ marginTop: "var(--space-16)" }}>
        <h2>Research (read-only)</h2>
        <div className="toolbar">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="What is the news context for BTC?" style={{ minWidth: 320 }} />
          <button className="primary" type="button" onClick={research}>
            Ask
          </button>
        </div>
        {answer ? <p>{answer}</p> : null}
        <h2>Raw articles</h2>
        <ul>
          {news.slice(0, 12).map((n) => (
            <li key={n.id}>
              {n.title} <span style={{ color: "var(--muted)" }}>{n.source}</span>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
