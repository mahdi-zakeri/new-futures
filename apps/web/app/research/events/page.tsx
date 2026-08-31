"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function ResearchEventsPage() {
  const [event, setEvent] = useState("volume_spike");
  const [symbol, setSymbol] = useState("BTC_USDT");
  const [out, setOut] = useState<unknown>(null);
  useEffect(() => {
    api(`/api/v1/trading/research/events?symbol=${symbol}&event=${event}&timeframe=15m`)
      .then(setOut)
      .catch((e) => setOut({ error: e.message }));
  }, [event, symbol]);
  return (
    <main>
      <h2>Event studies</h2>
      <div className="toolbar">
        <input value={symbol} onChange={(e) => setSymbol(e.target.value)} />
        <select value={event} onChange={(e) => setEvent(e.target.value)}>
          {["volume_spike", "volatility_spike", "breakout", "breakdown", "funding_extreme", "trend_up"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </div>
      <pre style={{ fontSize: 12 }}>{JSON.stringify(out, null, 2)}</pre>
    </main>
  );
}
