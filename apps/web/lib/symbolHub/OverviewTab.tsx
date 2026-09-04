"use client";

import { useEffect, useState } from "react";
import { api, IntelRow, ourbitExchangeUrl } from "@/lib/api";
import { chartTheme } from "@/lib/chartTheme";
import { SignalPriceChart } from "@/lib/SignalPriceChart";
import type { ChartMarker, InitialRange, SignalOverlay, TradeSpan } from "@/lib/PriceChart";
import { ErrorState, LoadingSkeleton } from "@/lib/ui/States";

type TradeRow = {
  id?: string;
  symbol?: string;
  direction?: string;
  entryPrice?: number;
  exitPrice?: number;
  entryTime?: number | null;
  exitTime?: number | null;
  stopLoss?: number | null;
  win?: boolean | null;
};

/** duration in seconds -> candle interval, coarser for longer-held trades so the fetched
 * window isn't an unreasonable number of 1m bars. */
function timeframeForDuration(durationSec: number | null): string {
  if (durationSec == null) return "15m";
  if (durationSec <= 5 * 60) return "1m";
  if (durationSec <= 2 * 3600) return "5m";
  if (durationSec <= 12 * 3600) return "15m";
  if (durationSec <= 3 * 24 * 3600) return "1h";
  return "4h";
}

function useTradeOverlay(symbol: string, tradeId: string | undefined) {
  const [trade, setTrade] = useState<TradeRow | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!tradeId) {
      setTrade(null);
      setLoading(false);
      return;
    }
    setErr("");
    setLoading(true);
    const source = tradeId.startsWith("ourbit_") ? "live" : "paper";
    api<{ items: TradeRow[] }>(`/api/v1/trading/performance/trades?source=${source}&symbol=${symbol}&limit=500`)
      .then((r) => {
        const found = (r.items || []).find((t) => t.id === tradeId);
        if (found) setTrade(found);
        else setErr(`Trade ${tradeId} not found for ${symbol} (${source}).`);
      })
      .catch((e) => setErr(e.message))
      .finally(() => setLoading(false));
  }, [symbol, tradeId]);

  if (!trade || trade.entryTime == null || trade.exitTime == null) {
    return { overlay: undefined, closeMarker: undefined, tradeSpan: undefined, initialRange: undefined, timeframe: undefined, loading, err };
  }

  const t = chartTheme();
  const win = trade.win ?? null;
  const overlay: SignalOverlay = {
    id: trade.id,
    direction: trade.direction,
    status: win === true ? "WIN" : win === false ? "LOSS" : undefined,
    label: "Trade",
    entry: trade.entryPrice,
    stopLoss: trade.stopLoss ?? undefined,
    createdAt: trade.entryTime,
    triggerTime: trade.entryTime,
  };
  const closeMarker: ChartMarker = {
    ts: trade.exitTime,
    price: trade.exitPrice,
    label: "CLOSE",
    color: win === true ? t.up : win === false ? t.down : t.text,
    shape: trade.direction === "LONG" ? "down" : "up",
  };
  const tradeSpan: TradeSpan = { startTs: trade.entryTime, endTs: trade.exitTime, win };
  const initialRange: InitialRange = { startTs: trade.entryTime, endTs: trade.exitTime };
  const durationSec = trade.exitTime - trade.entryTime;
  return { overlay, closeMarker, tradeSpan, initialRange, timeframe: timeframeForDuration(durationSec), loading, err };
}

export function OverviewTab({ symbol, tradeId }: { symbol: string; tradeId?: string }) {
  const [row, setRow] = useState<IntelRow | null>(null);
  const [book, setBook] = useState<unknown>(null);
  const [err, setErr] = useState("");
  const tradeOverlay = useTradeOverlay(symbol, tradeId);

  useEffect(() => {
    const load = () => {
      api<IntelRow>(`/api/v1/markets/${symbol}`)
        .then(setRow)
        .catch((e) => setErr(e.message));
      api(`/api/v1/markets/${symbol}/orderbook`).then(setBook).catch(() => undefined);
    };
    load();
    const id = window.setInterval(load, 3000);
    return () => window.clearInterval(id);
  }, [symbol]);

  if (err) return <ErrorState>{err}</ErrorState>;
  if (!row) return <LoadingSkeleton />;
  const s = row.scores || {};
  const pos = row.reasons?.positive || [];
  const neg = row.reasons?.negative || [];
  const features = row.features || {};

  const tradeChartReady = !tradeId || (!tradeOverlay.loading && (tradeOverlay.overlay || tradeOverlay.err));

  return (
    <>
      {tradeId && tradeOverlay.err ? <p className="err">{tradeOverlay.err}</p> : null}
      {tradeChartReady ? (
        // key forces a remount per trade so SignalPriceChart's one-time-initial timeframe/iv
        // state (and PriceChart's first-load initialRange viewport) pick up this trade's values
        // rather than whatever an earlier trade or the no-overlay default left behind.
        <SignalPriceChart
          key={tradeId || "default"}
          symbol={symbol}
          timeframe={tradeOverlay.timeframe || "15m"}
          loadSymbolSignals={!tradeId}
          overlay={tradeOverlay.overlay}
          closeMarker={tradeOverlay.closeMarker}
          tradeSpan={tradeOverlay.tradeSpan}
          initialRange={tradeOverlay.initialRange}
        />
      ) : (
        <LoadingSkeleton />
      )}
      <div className="grid2" style={{ marginTop: "var(--space-16)" }}>
        <section className="card">
          <h2>
            {symbol} · overall {(s.overall ?? s.opportunity)?.toFixed?.(1)}
          </h2>
          <p>
            Last {row.last} · 24h{" "}
            <span className={row.change24h >= 0 ? "up" : "down"}>{(row.change24h * 100).toFixed(2)}%</span> · funding{" "}
            {row.fundingRate} · OI {row.openInterest}
          </p>
          <p>
            <a className="primary" href={ourbitExchangeUrl(symbol)} target="_blank" rel="noopener noreferrer">
              Open on Ourbit
            </a>
          </p>
          <p>
            {(row.tags || []).map((t) => (
              <span key={t} className="chip">
                {t}
              </span>
            ))}
          </p>
          <h2>Scores</h2>
          <div className="qa">
            {Object.entries(s).map(([k, v]) => (
              <div key={k}>
                <b>{k}</b>
                <span>{typeof v === "number" ? v.toFixed(1) : String(v)}</span>
              </div>
            ))}
          </div>
          <h2>Key features</h2>
          <div className="qa">
            {Object.entries(features).map(([k, v]) => (
              <div key={k}>
                <b>{k}</b>
                <span>{typeof v === "number" ? v.toFixed(4) : String(v)}</span>
              </div>
            ))}
          </div>
          <details style={{ marginTop: "var(--space-8)" }}>
            <summary style={{ cursor: "pointer", color: "var(--muted)" }}>Raw features (debug)</summary>
            <pre style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>{JSON.stringify(row.features, null, 2)}</pre>
          </details>
        </section>
        <section className="card">
          <h2>Why this score</h2>
          <p style={{ color: "var(--muted)" }}>Positive</p>
          <ul>
            {pos.map((x) => (
              <li key={x}>+ {x}</li>
            ))}
          </ul>
          <p style={{ color: "var(--muted)" }}>Negative</p>
          <ul>
            {neg.map((x) => (
              <li key={x}>- {x}</li>
            ))}
          </ul>
          <h2>Automatic answers</h2>
          <div className="qa">
            {Object.entries(row.answers || {}).map(([k, v]) => (
              <div key={k}>
                <b>{k.replaceAll("_", " ")}</b>
                <span>{v}</span>
              </div>
            ))}
          </div>
          <h2>Order book</h2>
          <pre style={{ maxHeight: 240, overflow: "auto", fontSize: 11 }}>{JSON.stringify(book, null, 2)}</pre>
        </section>
      </div>
    </>
  );
}
