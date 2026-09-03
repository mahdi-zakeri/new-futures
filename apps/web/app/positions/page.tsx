"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/lib/ui/States";
import { PayloadTable } from "@/lib/ui/PayloadTable";
import { SourceBanner } from "@/lib/ui/SourceBanner";

type RiskTrade = {
  id?: string;
  symbol?: string;
  direction?: string;
  entryPrice?: number | null;
  stopLoss?: number | null;
  leverage?: number | null;
  notional?: number | null;
  capitalAtRiskPct?: number | null;
  capitalAtRiskBasis?: string | null;
  equityBasis?: string | null;
  flaggedHighRisk?: boolean;
};

type RiskSummary = {
  count: number;
  withStopLoss: number;
  fullNotionalFallback: number;
  unavailable: number;
  minPct: number | null;
  medianPct: number | null;
  maxPct: number | null;
  flaggedCount: number;
  safeThresholdPct: number;
  equityNow: number | null;
};

type RiskAnalysis = {
  available: boolean;
  reason?: string;
  trades?: RiskTrade[];
  summary?: RiskSummary | null;
  note?: string;
};

function CapitalAtRiskSection({ risk }: { risk: RiskAnalysis | undefined }) {
  if (!risk) return null;
  if (!risk.available) {
    return (
      <section className="card" style={{ marginTop: "var(--space-16)" }}>
        <h2>Capital at risk (LIVE ACCOUNT)</h2>
        <p style={{ color: "var(--muted)" }}>Unavailable right now{risk.reason ? ` (${risk.reason})` : ""}.</p>
      </section>
    );
  }
  const trades = risk.trades || [];
  const s = risk.summary;
  return (
    <section className="card" style={{ marginTop: "var(--space-16)" }}>
      <h2>Capital at risk (LIVE ACCOUNT)</h2>
      <p style={{ color: "var(--muted)", fontSize: 12 }}>
        % of account equity actually exposed on each real closed trade — from the real stop-loss when retrievable, otherwise the full position
        notional as a conservative upper bound. Equity is backsolved from the current real balance (no historical equity endpoint exists), so this
        is a derived approximation, not an exact historical figure. {risk.note}
      </p>
      {s ? (
        <p style={{ fontSize: 13 }}>
          {s.count} trades · {s.withStopLoss} with a real stop · {s.fullNotionalFallback} full-notional fallback · {s.unavailable} unavailable ·
          min {s.minPct ?? "—"}% · median {s.medianPct ?? "—"}% · max {s.maxPct ?? "—"}% ·{" "}
          <span className={s.flaggedCount > 0 ? "down" : undefined}>{s.flaggedCount} flagged above {s.safeThresholdPct}%</span>
        </p>
      ) : null}
      <div style={{ overflowX: "auto" }}>
        <table>
          <thead>
            <tr>
              <th>Symbol</th>
              <th>Dir</th>
              <th>Entry</th>
              <th>Stop</th>
              <th>Leverage</th>
              <th>Notional</th>
              <th>Capital at risk</th>
              <th>Basis</th>
              <th>Equity basis</th>
            </tr>
          </thead>
          <tbody>
            {trades.map((t, i) => (
              <tr key={t.id || i}>
                <td className="sym">{t.symbol}</td>
                <td className={t.direction === "LONG" ? "up" : t.direction === "SHORT" ? "down" : undefined}>{t.direction}</td>
                <td>{t.entryPrice ?? "—"}</td>
                <td>{t.stopLoss ?? "none"}</td>
                <td>{t.leverage ?? "—"}x</td>
                <td>{t.notional != null ? t.notional.toFixed(2) : "—"}</td>
                <td className={t.flaggedHighRisk ? "down" : undefined}>{t.capitalAtRiskPct != null ? `${t.capitalAtRiskPct}%` : "—"}</td>
                <td style={{ fontSize: 11, color: "var(--muted)" }}>{t.capitalAtRiskBasis ?? "—"}</td>
                <td style={{ fontSize: 11, color: "var(--muted)" }}>{t.equityBasis ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {trades.length === 0 ? <p style={{ color: "var(--muted)" }}>No closed real trades in this response.</p> : null}
      </div>
    </section>
  );
}

export default function PositionsPage() {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState("");
  const [ready, setReady] = useState(false);
  useEffect(() => {
    api<Record<string, unknown>>("/api/v1/positions")
      .then((r) => {
        setData(r);
        setErr("");
      })
      .catch((e) => setErr(e.message))
      .finally(() => setReady(true));
  }, []);
  return (
    <main>
      <div className="page-head">
        <h1>Live account positions</h1>
        <p className="page-kicker">Read-only Ourbit snapshot. Not the paper book. Secrets stay on the API. No order placement from this UI.</p>
      </div>
      <SourceBanner source="live" />
      {err ? <ErrorState>{err}</ErrorState> : null}
      {!ready && !err ? <LoadingSkeleton /> : null}
      {data ? (
        <>
          <section className="card" style={{ marginBottom: 12 }}>
            <h2>LIVE ACCOUNT · Open</h2>
            <PayloadTable payload={data.open} empty="No open positions in this response." />
          </section>
          <section className="card">
            <h2>LIVE ACCOUNT · History (page 1)</h2>
            <PayloadTable payload={data.history} empty="No closed-position history in this response." />
          </section>
          <CapitalAtRiskSection risk={data.riskAnalysis as RiskAnalysis | undefined} />
        </>
      ) : null}
      {ready && !data && !err ? <EmptyState>No position payload.</EmptyState> : null}
    </main>
  );
}
