"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

export default function ResearchPage() {
  const [symbol, setSymbol] = useState("BTC_USDT");
  const [field, setField] = useState("relative_volume");
  const [op, setOp] = useState(">=");
  const [value, setValue] = useState("2");
  const [out, setOut] = useState<unknown>(null);
  const [err, setErr] = useState("");
  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    try {
      const r = await api("/api/v1/trading/research/query", {
        method: "POST",
        body: JSON.stringify({
          symbol,
          timeframe: "15m",
          conditions: [{ field, op, value: Number(value) }],
        }),
      });
      setOut(r);
      setErr("");
    } catch (e2) {
      setErr((e2 as Error).message);
    }
  }
  return (
    <main>
      <h2>Research workbench</h2>
      <p style={{ color: "var(--muted)" }}>
        Historical outcomes after a rule. Not a forecast model. Presets: <Link href="/research/events">events</Link> ·{" "}
        <Link href="/research/analogues">analogues</Link>
      </p>
      <form className="toolbar" onSubmit={onSubmit}>
        <input value={symbol} onChange={(e) => setSymbol(e.target.value)} />
        <select value={field} onChange={(e) => setField(e.target.value)}>
          <option>relative_volume</option>
          <option>volatility_percentile</option>
          <option>RSI</option>
          <option>breakout_up</option>
        </select>
        <select value={op} onChange={(e) => setOp(e.target.value)}>
          <option>{">="}</option>
          <option>{">"}</option>
          <option>{"<="}</option>
        </select>
        <input value={value} onChange={(e) => setValue(e.target.value)} />
        <button className="primary" type="submit">
          Run
        </button>
      </form>
      {err ? <p className="err">{err}</p> : null}
      <pre style={{ fontSize: 12 }}>{out ? JSON.stringify(out, null, 2) : "Need klines on the symbol (top-N enrich)."}</pre>
    </main>
  );
}
