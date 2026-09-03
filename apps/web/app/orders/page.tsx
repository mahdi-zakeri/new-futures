"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/lib/ui/States";
import { PayloadTable } from "@/lib/ui/PayloadTable";
import { SourceBanner } from "@/lib/ui/SourceBanner";

export default function OrdersPage() {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState("");
  const [symbol, setSymbol] = useState("BTC_USDT");
  const [ready, setReady] = useState(false);
  useEffect(() => {
    setReady(false);
    api<Record<string, unknown>>(`/api/v1/orders?symbol=${symbol}`)
      .then((r) => {
        setData(r);
        setErr("");
      })
      .catch((e) => {
        setErr(e.message);
        setData(null);
      })
      .finally(() => setReady(true));
  }, [symbol]);
  return (
    <main>
      <div className="page-head">
        <h1>Live account orders</h1>
        <p className="page-kicker">Read-only Ourbit orders. Not paper simulation. Private order writes remain blocked on the API.</p>
      </div>
      <SourceBanner source="live" />
      <div className="toolbar">
        <label>
          <span className="sr-only">Symbol</span>
          <input value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} aria-label="Symbol" />
        </label>
      </div>
      {err ? <ErrorState>{err}</ErrorState> : null}
      {!ready && !err ? <LoadingSkeleton /> : null}
      {data ? (
        <>
          <section className="card" style={{ marginBottom: 12 }}>
            <h2>LIVE ACCOUNT · Open</h2>
            <PayloadTable payload={data.open} empty="No open orders." />
          </section>
          <section className="card" style={{ marginBottom: 12 }}>
            <h2>LIVE ACCOUNT · History</h2>
            <PayloadTable payload={data.history} empty="No order history." />
          </section>
          <section className="card">
            <h2>LIVE ACCOUNT · Deals</h2>
            <PayloadTable payload={data.deals} empty="No deals." />
          </section>
        </>
      ) : null}
      {ready && !data && !err ? <EmptyState>No order payload for {symbol}.</EmptyState> : null}
    </main>
  );
}
