"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { SourceBanner } from "@/lib/ui/SourceBanner";

export default function FundingPage() {
  const [symbol, setSymbol] = useState("BTW_USDT");
  const [data, setData] = useState<unknown>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api(`/api/v1/markets/${symbol}/funding`)
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [symbol]);
  return (
    <main>
      <div className="page-head">
        <h1>Market funding</h1>
        <p className="page-kicker">Public funding rate. Not account PnL and not paper simulation.</p>
      </div>
      <SourceBanner source="market" />
      <section className="card">
        <label>
          <span className="sr-only">Symbol</span>
          <input value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} aria-label="Symbol" />
        </label>
        {err ? <p className="err">{err}</p> : <pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(data, null, 2)}</pre>}
      </section>
    </main>
  );
}
