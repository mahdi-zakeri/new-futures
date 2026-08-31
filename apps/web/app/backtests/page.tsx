"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

type Run = { id: string; strategyId: string; symbol: string; total_return: number; win_rate: number; sharpe: number; max_drawdown: number; number_of_trades: number };

export default function BacktestsPage() {
  const [items, setItems] = useState<Run[]>([]);
  const [strategyId, setStrategyId] = useState("momentum_breakout_long");
  const [symbol, setSymbol] = useState("BTC_USDT");
  const [msg, setMsg] = useState("");
  const load = () => api<{ items: Run[] }>("/api/v1/trading/backtests").then((r) => setItems(r.items as Run[]));
  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);
  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setMsg("running…");
    try {
      const rec = await api<Run>("/api/v1/trading/backtests", {
        method: "POST",
        body: JSON.stringify({ strategyId, symbol, timeframe: "15m" }),
      });
      setMsg(`done ${rec.id} return ${(rec.total_return * 100).toFixed(2)}%`);
      await load();
    } catch (err) {
      setMsg(String((err as Error).message));
    }
  }
  return (
    <main>
      <h2>Backtests</h2>
      <p style={{ color: "var(--muted)" }}>Uses stored Ourbit candles. Fees and slippage are required. Same engines as paper/live signals.</p>
      <form className="toolbar" onSubmit={onSubmit}>
        <select value={strategyId} onChange={(e) => setStrategyId(e.target.value)}>
          <option value="momentum_breakout_long">MomentumBreakoutLong</option>
          <option value="momentum_breakdown_short">MomentumBreakdownShort</option>
          <option value="mean_reversion">MeanReversion</option>
        </select>
        <input value={symbol} onChange={(e) => setSymbol(e.target.value)} />
        <button className="primary" type="submit">
          Run
        </button>
      </form>
      {msg ? <p>{msg}</p> : null}
      <table>
        <thead>
          <tr>
            <th>Id</th>
            <th>Strategy</th>
            <th>Symbol</th>
            <th>Return</th>
            <th>Win</th>
            <th>Sharpe</th>
            <th>DD</th>
            <th>Trades</th>
          </tr>
        </thead>
        <tbody>
          {items.map((b) => (
            <tr key={b.id}>
              <td>
                <Link href={`/backtests/${b.id}`}>{b.id}</Link>
              </td>
              <td>{b.strategyId}</td>
              <td>{b.symbol}</td>
              <td>{((b.total_return || 0) * 100).toFixed(2)}%</td>
              <td>{((b.win_rate || 0) * 100).toFixed(0)}%</td>
              <td>{(b.sharpe || 0).toFixed(2)}</td>
              <td>{((b.max_drawdown || 0) * 100).toFixed(1)}%</td>
              <td>{b.number_of_trades}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
