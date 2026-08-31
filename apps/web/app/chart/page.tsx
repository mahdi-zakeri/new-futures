"use client";

import { FormEvent, Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { SignalPriceChart } from "@/lib/SignalPriceChart";
import { TZ_LABEL } from "@/lib/time";

function ChartInner() {
  const search = useSearchParams();
  const router = useRouter();
  const symbol = (search.get("symbol") || "BTC_USDT").toUpperCase();
  const [typed, setTyped] = useState(symbol);

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    const next = typed.trim().toUpperCase().replace(/-/g, "_");
    if (!next) return;
    router.push(`/chart?symbol=${encodeURIComponent(next)}`);
  }

  return (
    <main>
      <h2>Price chart</h2>
      <p style={{ color: "var(--muted)" }}>
        Ourbit last-price candles with signals, vol-expansion watches, and Range-drag analytics. Quiet stretch (avg |Δ|
        &lt; 0.2%) then a jump candle → predictive WATCH (not a trade). Times are {TZ_LABEL}.
      </p>
      <form className="toolbar" onSubmit={onSubmit}>
        <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="BTC_USDT" />
        <button className="primary" type="submit">
          Load
        </button>
        <Link className="chip" href={`/replay?symbol=${encodeURIComponent(symbol)}`}>
          Replay this symbol from a past date
        </Link>
      </form>
      <SignalPriceChart key={symbol} symbol={symbol} timeframe="15m" loadSymbolSignals />
    </main>
  );
}

export default function ChartPage() {
  return (
    <Suspense fallback={<p>Loading chart…</p>}>
      <ChartInner />
    </Suspense>
  );
}
