"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AiPanel } from "@/lib/AiPanel";
import { OverviewTab } from "@/lib/symbolHub/OverviewTab";
import { VolExpansionTab } from "@/lib/symbolHub/VolExpansionTab";
import { ActivityTab } from "@/lib/symbolHub/ActivityTab";
import { FlowTab } from "@/lib/symbolHub/FlowTab";
import { SignalsTab } from "@/lib/symbolHub/SignalsTab";
import { PositionsTab } from "@/lib/symbolHub/PositionsTab";

const TABS: [string, string][] = [
  ["overview", "Overview"],
  ["vol-expansion", "Vol-Expansion"],
  ["activity", "Activity"],
  ["flow", "Flow"],
  ["signals", "Signals"],
  ["positions", "Positions"],
  ["ai", "AI"],
];

function SymbolHubInner({ symbol }: { symbol: string }) {
  const router = useRouter();
  const search = useSearchParams();
  const tab = search.get("tab") || "overview";
  const tradeId = search.get("tradeId") || undefined;

  function selectTab(id: string) {
    router.replace(`/symbol/${symbol}?tab=${id}`, { scroll: false });
  }

  return (
    <main>
      <div className="page-head">
        <h1>{symbol}</h1>
      </div>
      <div className="toolbar" role="tablist" aria-label="Coin hub sections">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={tab === id ? "primary" : ""}
            onClick={() => selectTab(id)}
          >
            {label}
          </button>
        ))}
      </div>
      <div style={{ marginTop: "var(--space-16)" }}>
        {tab === "overview" ? <OverviewTab symbol={symbol} tradeId={tradeId} /> : null}
        {tab === "vol-expansion" ? <VolExpansionTab symbol={symbol} /> : null}
        {tab === "activity" ? <ActivityTab symbol={symbol} /> : null}
        {tab === "flow" ? <FlowTab symbol={symbol} /> : null}
        {tab === "signals" ? <SignalsTab symbol={symbol} /> : null}
        {tab === "positions" ? <PositionsTab symbol={symbol} /> : null}
        {tab === "ai" ? <AiPanel symbol={symbol} /> : null}
      </div>
    </main>
  );
}

export default function SymbolPage({ params }: { params: { symbol: string } }) {
  const symbol = params.symbol.toUpperCase();
  return (
    <Suspense fallback={<p>Loading {symbol}…</p>}>
      <SymbolHubInner symbol={symbol} />
    </Suspense>
  );
}
