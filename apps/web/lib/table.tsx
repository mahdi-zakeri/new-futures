"use client";

import Link from "next/link";
import { IntelRow } from "@/lib/api";
import { fmtPctMarket, fmtScore } from "@/lib/format";

export function fmtPct(x: number) {
  return fmtPctMarket(x);
}

export function Bar({ v, hot }: { v: number; hot?: boolean }) {
  return (
    <span className={hot ? "bar hot" : "bar"}>
      <i style={{ width: `${Math.max(2, Math.min(100, v))}%` }} />
    </span>
  );
}

export function RankTable({ rows }: { rows: IntelRow[] }) {
  return (
    <div className="table-scroll">
    <table>
      <thead>
        <tr>
          <th>#</th>
          <th>Symbol</th>
          <th className="num">Last</th>
          <th className="num">24h</th>
          <th className="num">Vol</th>
          <th className="num">Mom</th>
          <th>Trend</th>
          <th className="num">Fund</th>
          <th className="num">Liq</th>
          <th className="num">Overall</th>
          <th className="num">Signal</th>
          <th>Tags</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.symbol}>
            <td>{r.rank}</td>
            <td className="sym">
              <Link href={`/symbol/${r.symbol}`}>{r.symbol}</Link>{" "}
              <Link href={`/chart?symbol=${r.symbol}`} style={{ color: "var(--muted)", fontSize: 11 }}>
                chart
              </Link>
            </td>
            <td className="num">{r.last}</td>
            <td className={`${r.change24h >= 0 ? "up" : "down"} num`}>{fmtPctMarket(r.change24h)}</td>
            <td className="num">
              <Bar v={r.scores.volatility} hot={r.scores.volatility >= 80} />
              {fmtScore(r.scores.volatility)}
            </td>
            <td className="num">{fmtScore(r.scores.momentum)}</td>
            <td>
              {r.trendDirection} {fmtScore(r.scores.trend)}
            </td>
            <td className="num">{r.fundingRate}</td>
            <td className="num">{fmtScore(r.scores.liquidity)}</td>
            <td className="num">
              <Bar v={r.scores.overall ?? r.scores.opportunity} hot={(r.scores.overall ?? r.scores.opportunity) >= 75} />
              {fmtScore(r.scores.overall ?? r.scores.opportunity)}
            </td>
            <td className="num">{r.signalStrength != null ? `${fmtScore(r.signalStrength)}/100` : "—"}</td>
            <td>
              {(r.tags || []).slice(0, 3).map((t) => (
                <span key={t} className="chip">
                  {t}
                </span>
              ))}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
    </div>
  );
}
