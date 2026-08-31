"use client";

import Link from "next/link";
import { fmtDurationSec, fmtLeverage, fmtMoney, fmtNum, fmtPrice, fmtR, fmtScore, signedClass } from "@/lib/format";
import { formatDateTime } from "@/lib/time";

export type TradeView = {
  id?: string;
  symbol?: string;
  direction?: string;
  entryPrice?: number;
  exitPrice?: number;
  netPnl?: number;
  realizedR?: number;
  plannedRr?: number;
  maxFavorableR?: number;
  maxAdverseR?: number;
  leverage?: number;
  durationSec?: number;
  tradeQualityScore?: number;
  win?: boolean;
  strategy?: string;
  exitReason?: string;
  entryTime?: number | null;
  exitTime?: number | null;
};

export function TradeDetail({ trade, onClose }: { trade: TradeView; onClose: () => void }) {
  const result = trade.win === true ? "WIN" : trade.win === false ? "LOSS" : "FLAT";
  return (
    <aside className="trade-detail" aria-label="Trade detail">
      <div className="page-head">
        <h3 style={{ margin: 0, fontSize: 14 }}>
          {trade.symbol} · {trade.direction} · <span className={`chip ${trade.win === true ? "up" : trade.win === false ? "down" : ""}`}>{result}</span>
        </h3>
        <button type="button" onClick={onClose}>
          Close
        </button>
      </div>
      <p className={`kpi-primary ${signedClass(trade.netPnl)}`} style={{ fontSize: 22, fontVariantNumeric: "tabular-nums", margin: "8px 0" }}>
        {fmtMoney(trade.netPnl)} {fmtR(trade.realizedR)}
      </p>
      <div className="qa">
        <div>
          <b>Entry / exit</b>
          <span>
            {fmtPrice(trade.entryPrice)} → {fmtPrice(trade.exitPrice)}
          </span>
        </div>
        <div>
          <b>Planned R:R</b>
          <span>{fmtNum(trade.plannedRr)}</span>
        </div>
        <div>
          <b>Leverage</b>
          <span>{fmtLeverage(trade.leverage)}</span>
        </div>
        <div>
          <b>Duration</b>
          <span>{fmtDurationSec(trade.durationSec)}</span>
        </div>
        <div>
          <b>MFE / MAE</b>
          <span>
            {fmtR(trade.maxFavorableR)} / {fmtR(trade.maxAdverseR)}
          </span>
        </div>
        <div>
          <b>Quality</b>
          <span>{fmtScore(trade.tradeQualityScore)}</span>
        </div>
        <div>
          <b>Strategy</b>
          <span>{trade.strategy || "—"}</span>
        </div>
        <div>
          <b>Opened</b>
          <span>{formatDateTime(trade.entryTime)}</span>
        </div>
        <div>
          <b>Closed</b>
          <span>{formatDateTime(trade.exitTime)}</span>
        </div>
        <div>
          <b>Exit</b>
          <span>{trade.exitReason || "—"}</span>
        </div>
      </div>
      {trade.symbol ? (
        <p className="page-kicker" style={{ marginTop: 10 }}>
          <Link href={`/chart?symbol=${trade.symbol}`}>Open chart →</Link>
        </p>
      ) : null}
    </aside>
  );
}
