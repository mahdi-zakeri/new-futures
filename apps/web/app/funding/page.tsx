"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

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
    <main className="card">
      <h2>Funding</h2>
      <input value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} />
      {err ? <p className="err">{err}</p> : <pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(data, null, 2)}</pre>}
    </main>
  );
}
