"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function AnaloguesPage() {
  const [symbol, setSymbol] = useState("BTC_USDT");
  const [out, setOut] = useState<unknown>(null);
  useEffect(() => {
    api(`/api/v1/trading/research/analogues/${symbol}?timeframe=15m`)
      .then(setOut)
      .catch((e) => setOut({ error: e.message }));
  }, [symbol]);
  return (
    <main>
      <h2>Historical analogues</h2>
      <p style={{ color: "var(--muted)" }}>Weighted Euclidean distance on normalized features. Not embeddings, not ML.</p>
      <input value={symbol} onChange={(e) => setSymbol(e.target.value)} />
      <pre style={{ fontSize: 12 }}>{JSON.stringify(out, null, 2)}</pre>
    </main>
  );
}
