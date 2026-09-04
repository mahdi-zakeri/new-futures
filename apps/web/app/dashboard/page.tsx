"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, IntelRow } from "@/lib/api";
import { fmtUsd, fmtScore } from "@/lib/format";
import { RankTable } from "@/lib/table";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/lib/ui/States";
import { MetricCard } from "@/lib/ui/MetricCard";

type Sum = {
  universe: number;
  unusualCount: number;
  breakoutCount?: number;
  volumeAnomalyCount?: number;
  trendingCount?: number;
  alertCount?: number;
  scored: number;
  signalsActive?: number;
  paperEquity?: number;
};

type Overview = {
  session?: { active: string[]; next: string; countdownSeconds: number };
  signalsActive?: number;
  paperEquity?: number;
  provider?: string;
  totalVolume24hUsdt?: number;
  tickerCount?: number;
};

export default function DashboardPage() {
  const [rows, setRows] = useState<IntelRow[]>([]);
  const [sum, setSum] = useState<Sum | null>(null);
  const [ov, setOv] = useState<Overview | null>(null);
  const [err, setErr] = useState("");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const load = () =>
      Promise.all([
        api<{ items: IntelRow[] }>("/api/v1/markets?limit=80"),
        api<Sum>("/v1/intel/summary"),
        api<Overview>("/api/v1/trading/overview").catch(() => null),
      ])
        .then(([m, s, o]) => {
          setRows(m.items ?? []);
          setSum(s);
          setOv(o);
          setErr("");
          setReady(true);
        })
        .catch((e) => {
          setErr(e.message);
          setReady(true);
        });
    load();
    const id = setInterval(load, 4000);
    return () => clearInterval(id);
  }, []);

  return (
    <main>
      <div className="page-head">
        <h1>Market overview</h1>
        <p className="page-kicker">
          Rule overlay · {ov?.provider || "RuleBasedIntelligenceProvider"} · no ML ·{" "}
          <Link href="/performance">Trader performance →</Link>
        </p>
      </div>
      <div className="kpis kpis6">
        <MetricCard
          primary
          label="Exchange volume (24h, USDT)"
          value={ov?.totalVolume24hUsdt != null ? fmtUsd(ov.totalVolume24hUsdt) : "—"}
          context={ov?.tickerCount != null ? `based on ${ov.tickerCount} symbols` : undefined}
          title="Sum of exchange-reported amount24 (USDT notional) across STORE tickers. Rolling 24h, refreshed with overview — not an instantaneous tape."
        />
        <MetricCard label="Universe" value={fmtScore(sum?.universe ?? 0)} context="scored symbols" />
        <MetricCard label="High volatility" value={fmtScore(sum?.unusualCount ?? 0)} />
        <MetricCard label="Breakouts" value={fmtScore(sum?.breakoutCount ?? 0)} />
        <MetricCard label="Active signals" value={fmtScore(ov?.signalsActive ?? sum?.signalsActive ?? 0)} />
        <MetricCard label="Session" value={(ov?.session?.active || []).join("+") || "—"} />
        <MetricCard label="Paper equity (simulated)" value={ov?.paperEquity != null ? fmtUsd(ov.paperEquity) : "—"} context="not live account" />
      </div>
      {err ? <ErrorState>{err}</ErrorState> : null}
      {!ready && !err ? <LoadingSkeleton /> : null}
      {ready && !err && rows.length === 0 ? <EmptyState>No market rows yet. Wait for ingest.</EmptyState> : null}
      {rows.length ? <RankTable rows={rows} /> : null}
    </main>
  );
}
