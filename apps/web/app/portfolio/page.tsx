"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { fmtLeverage, fmtMoney, fmtPct, fmtPrice, fmtQty, fmtR, fmtUsd, signedClass } from "@/lib/format";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/lib/ui/States";
import { MetricCard } from "@/lib/ui/MetricCard";

type Pos = {
  id?: string;
  symbol?: string;
  direction?: string;
  entry?: number;
  stopLoss?: number;
  takeProfit?: number;
  qty?: number;
  realizedR?: number;
  maxFavorableR?: number;
  maxAdverseR?: number;
  leverage?: number;
  strategy?: string;
  exit?: number;
  pnl?: number;
  reason?: string;
};

export default function PortfolioPage() {
  const [book, setBook] = useState<Record<string, unknown> | null>(null);
  const [cmp, setCmp] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const load = () => {
      api<Record<string, unknown>>("/api/v1/trading/paper")
        .then((r) => {
          setBook(r);
          setErr("");
        })
        .catch((e) => setErr(e.message));
      api<Record<string, unknown>>("/api/v1/trading/compare").then(setCmp).catch(() => undefined);
    };
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, []);

  const open = ((book?.positions as Pos[]) || []);
  const closed = ((book?.closed as Pos[]) || []);

  return (
    <main>
      <div className="page-head">
        <h1>Paper portfolio</h1>
        <p className="page-kicker">
          Simulated fills only. Ourbit private order paths stay denied.{" "}
          <Link href="/performance">Trader performance →</Link>
        </p>
      </div>
      {err ? <ErrorState>{err}</ErrorState> : null}
      {!book && !err ? <LoadingSkeleton /> : null}
      {book ? (
        <>
          <div className="kpis">
            <MetricCard primary label="Equity" value={fmtUsd(Number(book.equity))} />
            <MetricCard label="Balance" value={fmtUsd(Number(book.balance))} />
            <MetricCard label="Drawdown" value={fmtPct(Number(book.drawdown))} tone={Number(book.drawdown) > 0.05 ? "warn" : ""} />
            <MetricCard label="Open" value={String(book.openCount ?? open.length)} />
          </div>
          <section className="card table-scroll" style={{ marginBottom: 12 }}>
            <h2>Open</h2>
            {open.length === 0 ? <EmptyState>No open paper positions.</EmptyState> : null}
            {open.length ? (
              <table>
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th>Dir</th>
                    <th className="num">Entry</th>
                    <th className="num">Stop</th>
                    <th className="num">Target</th>
                    <th className="num">Qty</th>
                    <th className="num">Lev</th>
                    <th className="num">MFE</th>
                    <th className="num">MAE</th>
                  </tr>
                </thead>
                <tbody>
                  {open.map((p) => (
                    <tr key={String(p.id)}>
                      <td className="sym">
                        <Link href={`/chart?symbol=${p.symbol}`}>{p.symbol}</Link>
                      </td>
                      <td>{p.direction}</td>
                      <td className="num">{fmtPrice(p.entry)}</td>
                      <td className="num">{fmtPrice(p.stopLoss)}</td>
                      <td className="num">{fmtPrice(p.takeProfit)}</td>
                      <td className="num">{fmtQty(p.qty)}</td>
                      <td className="num">{fmtLeverage(p.leverage)}</td>
                      <td className="num">{fmtR(p.maxFavorableR)}</td>
                      <td className="num">{fmtR(p.maxAdverseR)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : null}
          </section>
          <section className="card table-scroll" style={{ marginBottom: 12 }}>
            <h2>Closed</h2>
            {closed.length === 0 ? <EmptyState>No closed paper trades yet.</EmptyState> : null}
            {closed.length ? (
              <table>
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th>Dir</th>
                    <th>Reason</th>
                    <th className="num">Entry</th>
                    <th className="num">Exit</th>
                    <th className="num">PnL</th>
                    <th className="num">MFE</th>
                    <th className="num">MAE</th>
                  </tr>
                </thead>
                <tbody>
                  {closed.map((p, i) => (
                    <tr key={String(p.id || i)}>
                      <td className="sym">{p.symbol}</td>
                      <td>{p.direction}</td>
                      <td>{p.reason || "—"}</td>
                      <td className="num">{fmtPrice(p.entry)}</td>
                      <td className="num">{fmtPrice(p.exit)}</td>
                      <td className={`num ${signedClass(p.pnl)}`}>{fmtMoney(p.pnl)}</td>
                      <td className="num">{fmtR(p.maxFavorableR)}</td>
                      <td className="num">{fmtR(p.maxAdverseR)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : null}
          </section>
          <section className="card">
            <h2>Vs recent backtests</h2>
            {cmp && Object.keys(cmp).length ? (
              <div className="qa">
                {Object.entries(cmp)
                  .filter(([, v]) => v == null || ["string", "number", "boolean"].includes(typeof v))
                  .slice(0, 16)
                  .map(([k, v]) => (
                    <div key={k}>
                      <b>{k}</b>
                      <span>{v == null ? "—" : String(v)}</span>
                    </div>
                  ))}
              </div>
            ) : (
              <EmptyState>No comparison payload.</EmptyState>
            )}
          </section>
        </>
      ) : null}
    </main>
  );
}
