"use client";

import { useEffect, useState } from "react";
import { api, IntelRow, ourbitExchangeUrl } from "@/lib/api";
import { SignalPriceChart } from "@/lib/SignalPriceChart";

export default function SymbolPage({ params }: { params: { symbol: string } }) {
  const symbol = params.symbol.toUpperCase();
  const [row, setRow] = useState<IntelRow | null>(null);
  const [book, setBook] = useState<unknown>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    const load = () => {
      api<IntelRow>(`/api/v1/markets/${symbol}`)
        .then(setRow)
        .catch((e) => setErr(e.message));
      api(`/api/v1/markets/${symbol}/orderbook`).then(setBook).catch(() => undefined);
    };
    load();
    const id = window.setInterval(load, 3000);
    return () => window.clearInterval(id);
  }, [symbol]);

  if (err) return <p className="err">{err}</p>;
  if (!row) return <p>Loading {symbol}…</p>;
  const s = row.scores || {};
  const pos = row.reasons?.positive || [];
  const neg = row.reasons?.negative || [];
  return (
    <main>
      <SignalPriceChart symbol={symbol} timeframe="15m" loadSymbolSignals />
      <div className="grid2" style={{ marginTop: "var(--space-16)" }}>
        <section className="card">
          <h2>
            {symbol} · overall {(s.overall ?? s.opportunity)?.toFixed?.(1)}
          </h2>
          <p>
            Last {row.last} · 24h{" "}
            <span className={row.change24h >= 0 ? "up" : "down"}>{(row.change24h * 100).toFixed(2)}%</span> · funding{" "}
            {row.fundingRate} · OI {row.openInterest}
          </p>
          <p>
            <a className="primary" href={ourbitExchangeUrl(symbol)} target="_blank" rel="noopener noreferrer">
              Open on Ourbit
            </a>
          </p>
          <p>
            {(row.tags || []).map((t) => (
              <span key={t} className="chip">
                {t}
              </span>
            ))}
          </p>
          <h2>Scores</h2>
          <div className="qa">
            {Object.entries(s).map(([k, v]) => (
              <div key={k}>
                <b>{k}</b>
                <span>{typeof v === "number" ? v.toFixed(1) : String(v)}</span>
              </div>
            ))}
          </div>
          <h2>Features</h2>
          <pre style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>{JSON.stringify(row.features, null, 2)}</pre>
        </section>
        <section className="card">
          <h2>Why this score</h2>
          <p style={{ color: "var(--muted)" }}>Positive</p>
          <ul>
            {pos.map((x) => (
              <li key={x}>+ {x}</li>
            ))}
          </ul>
          <p style={{ color: "var(--muted)" }}>Negative</p>
          <ul>
            {neg.map((x) => (
              <li key={x}>- {x}</li>
            ))}
          </ul>
          <h2>Automatic answers</h2>
          <div className="qa">
            {Object.entries(row.answers || {}).map(([k, v]) => (
              <div key={k}>
                <b>{k.replaceAll("_", " ")}</b>
                <span>{v}</span>
              </div>
            ))}
          </div>
          <h2>Order book</h2>
          <pre style={{ maxHeight: 240, overflow: "auto", fontSize: 11 }}>{JSON.stringify(book, null, 2)}</pre>
        </section>
      </div>
    </main>
  );
}
