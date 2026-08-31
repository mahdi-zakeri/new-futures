"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/time";

const BOARDS = [
  ["BREAKING", "Breaking"],
  ["HIGH_IMPACT", "High impact"],
  ["BULLISH", "Bullish"],
  ["BEARISH", "Bearish"],
  ["MARKET_WIDE", "Market wide"],
  ["BTC", "BTC"],
  ["ETH", "ETH"],
  ["WATCHLIST", "Watchlist"],
  ["TRENDING", "Trending"],
];

type Article = {
  id?: string;
  title?: string;
  source?: string;
  source_name?: string;
  publishedAt?: number;
  publishedTs?: number;
  discovered_at?: number;
  assets?: string[];
  eventType?: string;
  direction?: string;
  impactScore?: number;
  confidenceScore?: number;
  trust_score?: number;
  sourceCount?: number;
  marketWide?: boolean;
  analyzer?: string;
  url?: string;
};

export default function NewsPage() {
  const [board, setBoard] = useState("BREAKING");
  const [q, setQ] = useState("");
  const [event, setEvent] = useState("");
  const [direction, setDirection] = useState("");
  const [minImpact, setMinImpact] = useState("");
  const [rows, setRows] = useState<Article[]>([]);
  const [sources, setSources] = useState<{ source_id: string; name: string; enabled?: boolean; last_error?: string; trust_score?: number; last_success?: number }[]>([]);
  const [picked, setPicked] = useState<Article | null>(null);
  const [err, setErr] = useState("");
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const params = new URLSearchParams({ board, limit: "80" });
    if (q) params.set("q", q);
    if (event) params.set("event", event);
    if (direction) params.set("direction", direction);
    if (minImpact) params.set("min_impact", minImpact);
    api<{ items: Article[] }>(`/api/v1/news?${params}`)
      .then((r) => {
        setRows(r.items || []);
        setErr("");
      })
      .catch((e) => setErr(e.message));
  }, [board, q, event, direction, minImpact, tick]);

  useEffect(() => {
    api<{ items: typeof sources }>("/api/v1/news/sources")
      .then((r) => setSources(r.items || []))
      .catch(() => undefined);
  }, []);

  const detail = useMemo(() => picked, [picked]);

  return (
    <main>
      <h2>News Intelligence</h2>
      <p style={{ color: "var(--muted)" }}>
        Rule-based RSS context. Not a trade. Impact and confidence are separate. LLM analysis can plug in later.
      </p>
      {err ? <p style={{ color: "tomato" }}>{err}</p> : null}
      <div className="toolbar">
        {BOARDS.map(([id, label]) => (
          <button key={id} className={id === board ? "primary" : ""} type="button" onClick={() => setBoard(id)}>
            {label}
          </button>
        ))}
      </div>
      <div className="toolbar">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="search BTC ETF, hack, listing" />
        <input value={event} onChange={(e) => setEvent(e.target.value)} placeholder="event type" />
        <select value={direction} onChange={(e) => setDirection(e.target.value)}>
          <option value="">direction</option>
          <option>BULLISH</option>
          <option>BEARISH</option>
          <option>NEUTRAL</option>
          <option>MIXED</option>
        </select>
        <input value={minImpact} onChange={(e) => setMinImpact(e.target.value)} placeholder="min impact" style={{ width: 100 }} />
        <button
          type="button"
          onClick={() =>
            api("/api/v1/news/poll", { method: "POST" })
              .then(() => setTick((n) => n + 1))
              .catch((e) => setErr(e.message))
          }
        >
          Poll now
        </button>
      </div>
      <div className="grid2">
        <section className="card">
          <table>
            <thead>
              <tr>
                <th>Title</th>
                <th>Source</th>
                <th>When</th>
                <th>Assets</th>
                <th>Event</th>
                <th>Dir</th>
                <th>Impact</th>
                <th>Conf</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((n) => (
                <tr key={n.id} onClick={() => setPicked(n)} style={{ cursor: "pointer" }}>
                  <td>{n.title}</td>
                  <td>{n.source_name || n.source}</td>
                  <td>{formatDateTime(n.publishedAt || n.publishedTs || 0)}</td>
                  <td>{(n.assets || []).join(", ")}</td>
                  <td>{n.eventType}</td>
                  <td>{n.direction}</td>
                  <td>{n.impactScore ?? "—"}</td>
                  <td>{n.confidenceScore ?? n.trust_score ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 ? <p style={{ color: "var(--muted)" }}>No articles yet. Enable RSS sources or set NEWS_RSS_URLS.</p> : null}
        </section>
        <section className="card">
          <h3>Details</h3>
          {detail ? (
            <>
              <p>
                <b>{detail.title}</b>
              </p>
              <p style={{ color: "var(--muted)" }}>
                {detail.eventType} · {detail.direction} · analyzer {detail.analyzer || "rules"}
              </p>
              <p>Assets: {(detail.assets || []).join(", ") || "market-wide"}</p>
              {detail.url ? (
                <p>
                  <a href={detail.url} target="_blank" rel="noreferrer">
                    Open source
                  </a>
                </p>
              ) : null}
              <p>
                <Link href="/chart">Chart</Link>
              </p>
            </>
          ) : (
            <p style={{ color: "var(--muted)" }}>Select an article.</p>
          )}
          <h3>Sources</h3>
          <ul>
            {sources.map((s) => (
              <li key={s.source_id}>
                {s.enabled ? "●" : "○"} {s.name} · trust {s.trust_score}
                {s.last_error ? <span style={{ color: "tomato" }}> · {s.last_error}</span> : null}
              </li>
            ))}
          </ul>
          <p style={{ fontSize: 12, color: "var(--muted)" }}>
            <Link href="/ai">AI sidecar</Link> stays optional. News ingest does not require OpenRouter.
          </p>
        </section>
      </div>
    </main>
  );
}
