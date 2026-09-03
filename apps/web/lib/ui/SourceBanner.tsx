"use client";

import type { ReactNode } from "react";

export type DataSource = "live" | "paper" | "backtest" | "market";

const TITLE: Record<DataSource, string> = {
  live: "LIVE ACCOUNT",
  paper: "PAPER SIMULATION",
  backtest: "BACKTEST",
  market: "MARKET DATA",
};

const NOTE: Record<DataSource, string> = {
  live: "Real Ourbit account history. Simulated paper fills are not included.",
  paper: "Simulated fills on the standing paper book. Not real Ourbit PnL, fees, or execution.",
  backtest: "Historical backtest runs. Not the standing paper book and not the live account.",
  market: "Public market data. Not account positions or PnL.",
};

export function sourceLabel(source: DataSource): string {
  return TITLE[source];
}

export function SourceBanner({ source, children }: { source: DataSource; children?: ReactNode }) {
  return (
    <aside className="banner" aria-label={`Data source: ${TITLE[source]}`}>
      <p>
        <span className="chip">{TITLE[source]}</span> {children || NOTE[source]}
      </p>
    </aside>
  );
}
