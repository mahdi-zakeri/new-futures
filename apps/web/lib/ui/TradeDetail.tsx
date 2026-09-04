"use client";

import Link from "next/link";
import { fmtDurationSec, fmtLeverage, fmtMoney, fmtNum, fmtPrice, fmtR, fmtScore, signedClass } from "@/lib/format";
import { formatDateTime } from "@/lib/time";

export type Lesson = {
  tag: string;
  sentence: string;
  values: Record<string, unknown>;
};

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
  stopLoss?: number | null;
  lessons?: Lesson[];
};

const LESSON_TONE: Record<string, string> = {
  CUT_WINNER_EARLY: "warn",
  HELD_LOSER: "down",
  REVENGE_SIZE: "down",
  POOR_PLANNED_RR: "warn",
  CLEAN: "",
};

export function LessonChip({ tag }: { tag: string }) {
  return <span className={`chip ${LESSON_TONE[tag] ?? ""}`}>{tag.replaceAll("_", " ")}</span>;
}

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

      {trade.lessons && trade.lessons.length ? (
        <div style={{ marginTop: 12 }}>
          <b style={{ fontSize: 12, color: "var(--muted)" }}>Lessons</b>
          {trade.lessons.map((l, i) => (
            <div key={`${l.tag}_${i}`} style={{ marginTop: 6 }}>
              <LessonChip tag={l.tag} />
              <p className="page-kicker" style={{ margin: "4px 0 0" }}>
                {l.sentence}
              </p>
              {Object.keys(l.values).length ? (
                <p className="page-kicker" style={{ margin: "2px 0 0" }}>
                  {Object.entries(l.values)
                    .map(([k, v]) => `${k}=${typeof v === "number" ? v.toFixed(2) : JSON.stringify(v)}`)
                    .join(" · ")}
                </p>
              ) : null}
            </div>
          ))}
        </div>
      ) : null}

      {trade.symbol ? (
        <p className="page-kicker" style={{ marginTop: 10 }}>
          <Link href={`/symbol/${trade.symbol}?tab=overview${trade.id ? `&tradeId=${trade.id}` : ""}`}>View on chart →</Link>
        </p>
      ) : null}
    </aside>
  );
}
