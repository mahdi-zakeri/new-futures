"use client";

import { useEffect, useState } from "react";
import { api } from "./api";
import { formatDateTime } from "./time";

export type AiContext = {
  status?: string;
  bias?: string;
  aiConfidence?: number;
  newsConfidence?: number;
  marketContext?: string;
  summary?: string;
  contradictions?: string[];
  recommendation?: string;
  alignment?: string;
  analyzedAt?: number;
  ruleScore?: number;
};

export type AiAnalysis = {
  id?: string;
  symbol?: string;
  task?: string;
  asOfTs?: number;
  data?: {
    bias?: string;
    confidence?: number;
    summary?: string;
    recommendation?: string;
    contradictions?: string[];
    news?: string;
  };
};

type NewsRow = {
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
};

export function AiPanel({
  symbol,
  signalId,
  aiContext,
}: {
  symbol: string;
  signalId?: string;
  aiContext?: AiContext | null;
}) {
  const [analysis, setAnalysis] = useState<AiAnalysis | null>(null);
  const [news, setNews] = useState<NewsRow[]>([]);
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const [explain, setExplain] = useState("");

  function load() {
    api<{ latest?: AiAnalysis }>(`/api/v1/ai/coins/${symbol}/analysis`)
      .then((r) => setAnalysis(r.latest || null))
      .catch(() => undefined);
    api<{ items: NewsRow[] }>(`/api/v1/ai/coins/${symbol}/news`)
      .then((r) => setNews(r.items || []))
      .catch(() => undefined);
    api<Record<string, unknown>>("/api/v1/ai/status")
      .then(setStatus)
      .catch(() => undefined);
  }

  useEffect(() => {
    load();
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, [symbol]);

  async function run(kind: "coin" | "chart" | "explain") {
    setBusy(kind);
    setErr("");
    try {
      if (kind === "coin") {
        const r = await api<{ analysis?: AiAnalysis }>("/api/v1/ai/analyze/coin", {
          method: "POST",
          body: JSON.stringify({ symbol }),
        });
        if (r.analysis) setAnalysis(r.analysis);
      } else if (kind === "chart") {
        const r = await api<{ analysis?: AiAnalysis }>("/api/v1/ai/analyze/chart", {
          method: "POST",
          body: JSON.stringify({ symbol, timeframe: "15m" }),
        });
        if (r.analysis) setAnalysis(r.analysis);
      } else if (signalId) {
        const r = await api<{ explanation?: { summary?: string } }>(`/api/v1/ai/explain/signal/${signalId}`, {
          method: "POST",
        });
        setExplain(r.explanation?.summary || "");
      }
      load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "AI unavailable");
    } finally {
      setBusy("");
    }
  }

  const data = analysis?.data;
  const ctx = aiContext;
  const stamp = ctx?.status || "—";
  const unavailable = status && status.status === "UNAVAILABLE";

  return (
    <section className="card">
      <h2>AI Intelligence</h2>
      <p style={{ color: "var(--muted)", fontSize: 12 }}>
        Analysis / news signal / confirmation — not a trade. Rule engine still arms and fills on its own.
        {unavailable ? " Status: UNAVAILABLE (no key or circuit open)." : ""}
      </p>
      <div className="qa">
        <div>
          <b>policy</b>
          <span>{stamp}</span>
        </div>
        <div>
          <b>bias</b>
          <span>{ctx?.bias || data?.bias || "—"}</span>
        </div>
        <div>
          <b>AI conf</b>
          <span>{ctx?.aiConfidence != null ? ctx.aiConfidence : data?.confidence ?? "—"}</span>
        </div>
        <div>
          <b>news conf</b>
          <span>{ctx?.newsConfidence ?? "—"}</span>
        </div>
        <div>
          <b>market</b>
          <span>{ctx?.marketContext || "—"}</span>
        </div>
        <div>
          <b>align</b>
          <span>{ctx?.alignment || "—"}</span>
        </div>
      </div>
      <p>{ctx?.summary || data?.summary || "No analysis yet."}</p>
      {(ctx?.contradictions || data?.contradictions || []).length ? (
        <p className="err">Contradictions: {(ctx?.contradictions || data?.contradictions || []).join("; ")}</p>
      ) : null}
      {explain ? <p>{explain}</p> : null}
      {ctx?.analyzedAt ? <p style={{ color: "var(--muted)", fontSize: 12 }}>Last run {formatDateTime(ctx.analyzedAt)}</p> : null}
      <div className="toolbar">
        <button type="button" className="primary" disabled={!!busy} onClick={() => run("coin")}>
          {busy === "coin" ? "…" : "Analyze coin"}
        </button>
        <button type="button" disabled={!!busy} onClick={() => run("chart")}>
          {busy === "chart" ? "…" : "Analyze chart"}
        </button>
        {signalId ? (
          <button type="button" disabled={!!busy} onClick={() => run("explain")}>
            {busy === "explain" ? "…" : "Explain this signal"}
          </button>
        ) : null}
      </div>
      {err ? <p className="err">{err}</p> : null}
      <h2>News</h2>
      {news.length === 0 ? (
        <p style={{ color: "var(--muted)", fontSize: 12 }}>No clustered news for this symbol.</p>
      ) : (
        <ul>
          {news.slice(0, 6).map((n) => (
            <li key={n.id}>
              {n.eventType} · {n.direction} · {n.impactNow || n.impact} · {n.summary || n.title}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
