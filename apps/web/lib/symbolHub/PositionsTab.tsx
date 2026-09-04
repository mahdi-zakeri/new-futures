"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/lib/ui/States";
import { PayloadTable, asTableRows } from "@/lib/ui/PayloadTable";
import { SourceBanner } from "@/lib/ui/SourceBanner";

type PaperResp = { items?: unknown[]; closed?: unknown[] };
type LiveResp = Record<string, unknown>;

function bySymbol(payload: unknown, symbol: string): unknown[] {
  return asTableRows(payload).filter((r) => String((r as Record<string, unknown>).symbol || "").toUpperCase() === symbol);
}

export function PositionsTab({ symbol }: { symbol: string }) {
  const [paper, setPaper] = useState<PaperResp | null>(null);
  const [live, setLive] = useState<LiveResp | null>(null);
  const [err, setErr] = useState("");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!symbol) return;
    Promise.all([
      api<PaperResp>("/api/v1/trading/positions").catch(() => null),
      api<LiveResp>("/api/v1/positions").catch(() => null),
    ])
      .then(([p, l]) => {
        setPaper(p);
        setLive(l);
        setErr("");
      })
      .catch((e) => setErr(e.message))
      .finally(() => setReady(true));
  }, [symbol]);

  if (err) return <ErrorState>{err}</ErrorState>;
  if (!ready) return <LoadingSkeleton />;

  const paperOpen = bySymbol(paper?.items, symbol);
  const paperClosed = bySymbol(paper?.closed, symbol);
  const liveOpen = bySymbol(live?.open, symbol);
  const liveHistory = bySymbol(live?.history, symbol);

  return (
    <>
      <section className="card">
        <SourceBanner source="paper" />
        <h3 style={{ marginTop: "var(--space-16)" }}>Open</h3>
        {paperOpen.length ? <PayloadTable payload={paperOpen} empty="No open paper positions for this symbol." /> : <EmptyState>No open paper positions for this symbol.</EmptyState>}
        <h3 style={{ marginTop: "var(--space-16)" }}>Closed</h3>
        {paperClosed.length ? <PayloadTable payload={paperClosed} empty="No closed paper positions for this symbol." /> : <EmptyState>No closed paper positions for this symbol.</EmptyState>}
      </section>
      <section className="card" style={{ marginTop: "var(--space-16)" }}>
        <SourceBanner source="live" />
        <h3 style={{ marginTop: "var(--space-16)" }}>Open</h3>
        {liveOpen.length ? <PayloadTable payload={liveOpen} empty="No open live positions for this symbol." /> : <EmptyState>No open live positions for this symbol.</EmptyState>}
        <h3 style={{ marginTop: "var(--space-16)" }}>History</h3>
        {liveHistory.length ? <PayloadTable payload={liveHistory} empty="No closed live positions for this symbol." /> : <EmptyState>No closed live positions for this symbol.</EmptyState>}
      </section>
    </>
  );
}
