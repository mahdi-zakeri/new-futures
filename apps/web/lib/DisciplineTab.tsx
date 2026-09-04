"use client";

/** Discipline tab: stop-loss counterfactual, volatility-based reference stop, and near-miss
 * (large-drawdown-then-win) trades. Diagnostic/retrospective only — nothing here places or
 * modifies a real order. Mirrors app/discovery/page.tsx's job-polling pattern for the
 * MAE-reconstruction background job. */

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { AnalyticBars, type BarItem } from "@/lib/AnalyticBars";
import { fmtMoney, fmtPct, fmtPrice } from "@/lib/format";
import { EmptyState, ErrorState } from "@/lib/ui/States";

const POLL_MS = 4000;

type RefStop = {
  available: boolean;
  refStopPct: number | null;
  atrPercentage: number | null;
  basis: string;
  disclaimer?: string;
};

type Counterfactual = {
  actualLossCash: number | null;
  cappedLossCash: number | null;
  avoidableCash: number | null;
  refStopPct: number | null;
  basis: string;
};

type WorstTradeRow = {
  tradeId: string;
  symbol: string;
  entryTime: number | null;
  exitTime: number | null;
  entryPrice: number | null;
  exitPrice: number | null;
  refStop: RefStop;
  counterfactual: Counterfactual;
};

type NearMissRow = {
  tradeId: string;
  symbol: string;
  entryTime: number | null;
  exitTime: number | null;
  netPnl: number | null;
  maeCash: number | null;
  maeEquityPct: number | null;
  equityAtTrade: number | null;
  equityBasis: string | null;
};

type DisciplineData = {
  meta: { tradesEvaluated: number; equityNow: number | null; note?: string | null };
  stopLossCounterfactual: {
    worstTrades: WorstTradeRow[];
    totals: { actualLossCash: number; cappedLossCash: number; avoidableCash: number };
    basis: string;
  };
  referenceStop: { worstTrades: WorstTradeRow[]; disclaimer: string };
  nearMissTrades: { available: boolean; reason: string | null; trades: NearMissRow[] };
};

type MaeJobDetail = {
  jobId: string;
  status: string;
  startedAt: number;
  finishedAt?: number | null;
  computed?: number | null;
  skipped?: number | null;
  total?: number | null;
  error?: string | null;
  elapsedS?: number;
};

function tradeLabel(row: { symbol: string; tradeId: string }) {
  return `${row.symbol} · ${row.tradeId.slice(-6)}`;
}

export function DisciplineTab() {
  const [data, setData] = useState<DisciplineData | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [maeJob, setMaeJob] = useState<MaeJobDetail | null>(null);
  const [maeErr, setMaeErr] = useState("");
  const running = maeJob?.status === "RUNNING";

  function load() {
    setLoading(true);
    api<DisciplineData>("/api/v1/trading/performance/discipline")
      .then((r) => {
        setData(r);
        setErr("");
      })
      .catch((e) => setErr((e as Error).message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (!maeJob?.jobId || maeJob.status !== "RUNNING") return;
    const tick = () => {
      api<MaeJobDetail>(`/api/v1/trading/performance/mae-reconstruction/${maeJob.jobId}`)
        .then((next) => {
          setMaeJob(next);
          if (next.status !== "RUNNING") load();
        })
        .catch((e) => setMaeErr((e as Error).message));
    };
    const id = setInterval(tick, POLL_MS);
    tick();
    return () => clearInterval(id);
  }, [maeJob?.jobId, maeJob?.status]);

  async function startReconstruction() {
    setMaeErr("");
    try {
      const rec = await api<MaeJobDetail>("/api/v1/trading/performance/mae-reconstruction", { method: "POST" });
      setMaeJob({ ...rec, status: rec.status || "RUNNING" });
    } catch (e) {
      setMaeErr((e as Error).message);
    }
  }

  if (loading && !data) return <p className="page-kicker">Loading discipline analytics…</p>;
  if (err) return <ErrorState>{err}</ErrorState>;
  if (!data) return null;

  const worst = data.stopLossCounterfactual.worstTrades;
  const actualItems: BarItem[] = worst.map((r) => ({
    id: r.tradeId,
    label: tradeLabel(r),
    value: r.counterfactual.actualLossCash,
  }));
  const cappedItems: BarItem[] = worst.map((r) => ({
    id: r.tradeId,
    label: tradeLabel(r),
    value: r.counterfactual.cappedLossCash ?? r.counterfactual.actualLossCash,
    note: r.counterfactual.basis !== "capped_at_reference_atr_stop_cash" ? `(${r.counterfactual.basis})` : undefined,
  }));

  const totals = data.stopLossCounterfactual.totals;
  const nearMiss = data.nearMissTrades;

  return (
    <>
      <div className="banner">
        <p>
          <span className="chip warn">RETROSPECTIVE_ONLY</span> Every figure below is diagnostic history — a
          look back at trades that already closed. Nothing here places, modifies, or cancels any live order, and
          none of it is personalized advice for a future trade.
        </p>
      </div>

      <section className="card" style={{ marginBottom: "var(--space-8)" }}>
        <h2>Stop-loss counterfactual</h2>
        <p className="page-kicker">
          Of {data.meta.tradesEvaluated} closed live trades, these are the worst losses that had no stop-loss set.
          &ldquo;Capped&rdquo; shows what the loss would have been if it had been cut at a volatility-based reference
          stop (basis: <code>{totals.avoidableCash >= 0 ? data.stopLossCounterfactual.basis : "n/a"}</code>) — the
          exact same reference stop shown in the section below, not a separately invented rule.
        </p>
        {worst.length === 0 ? (
          <EmptyState>No unstopped losing trades found in this sample.</EmptyState>
        ) : (
          <>
            <div className="grid2">
              <AnalyticBars title="Actual realized loss" items={actualItems} mode="signed" format={fmtMoney} />
              <AnalyticBars title="Capped at reference stop" items={cappedItems} mode="signed" format={fmtMoney} />
            </div>
            <div className="qa" style={{ marginTop: 10 }}>
              <div>
                <b>Actual total loss</b>
                <span>{fmtMoney(totals.actualLossCash)}</span>
              </div>
              <div>
                <b>Capped total loss</b>
                <span>{fmtMoney(totals.cappedLossCash)}</span>
              </div>
              <div>
                <b>Amount avoidable</b>
                <span>{fmtMoney(totals.avoidableCash)}</span>
              </div>
            </div>
          </>
        )}
      </section>

      <section className="card" style={{ marginBottom: "var(--space-8)" }}>
        <h2>Suggested stop reference</h2>
        <p className="page-kicker">{data.referenceStop.disclaimer}</p>
        {worst.length === 0 ? (
          <EmptyState>No trades to show.</EmptyState>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th className="num">Entry</th>
                  <th className="num">Exit</th>
                  <th className="num">ATR%</th>
                  <th className="num">Reference stop</th>
                </tr>
              </thead>
              <tbody>
                {worst.map((r) => (
                  <tr key={r.tradeId}>
                    <td>{r.symbol}</td>
                    <td className="num">{fmtPrice(r.entryPrice)}</td>
                    <td className="num">{fmtPrice(r.exitPrice)}</td>
                    <td className="num">{r.refStop.available ? `${r.refStop.atrPercentage?.toFixed(2)}%` : "—"}</td>
                    <td className="num">{r.refStop.available ? fmtPct(r.refStop.refStopPct) : `— (${r.refStop.basis})`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card">
        <h2>Near-miss trades</h2>
        <p className="page-kicker">
          Wins that reached a large adverse excursion (as % of account equity at the time) before eventually closing
          in profit. Requires per-trade MFE/MAE reconstructed from historical candles (below) and a working
          capital-at-risk equity basis.
        </p>

        <div className="toolbar" style={{ marginBottom: "var(--space-5)" }}>
          <button type="button" className="primary" disabled={running} onClick={startReconstruction}>
            {running ? "Reconstructing…" : "Run MFE/MAE reconstruction"}
          </button>
          {maeJob ? (
            <span className="page-kicker">
              {maeJob.status}
              {maeJob.status === "DONE" ? ` · computed ${maeJob.computed ?? 0}/${maeJob.total ?? 0} (skipped ${maeJob.skipped ?? 0})` : ""}
            </span>
          ) : null}
        </div>
        {maeErr ? <ErrorState>{maeErr}</ErrorState> : null}
        {maeJob?.status === "FAILED" ? <ErrorState>{maeJob.error || "Reconstruction failed."}</ErrorState> : null}

        {!nearMiss.available ? (
          <EmptyState>{nearMiss.reason || "Unavailable."}</EmptyState>
        ) : nearMiss.trades.length === 0 ? (
          <EmptyState>No near-miss trades found — no win reached a large adverse excursion in this sample.</EmptyState>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th className="num">Net PnL</th>
                  <th className="num">Worst point (cash)</th>
                  <th className="num">Worst point (% of equity)</th>
                  <th>Equity basis</th>
                </tr>
              </thead>
              <tbody>
                {nearMiss.trades.map((r) => (
                  <tr key={r.tradeId}>
                    <td>{r.symbol}</td>
                    <td className="num">{fmtMoney(r.netPnl)}</td>
                    <td className="num">{fmtMoney(r.maeCash)}</td>
                    <td className="num">{r.maeEquityPct != null ? `${r.maeEquityPct.toFixed(2)}%` : "—"}</td>
                    <td>{r.equityBasis || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
