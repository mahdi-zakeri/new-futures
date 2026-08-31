"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { TZ_LABEL } from "@/lib/time";
import { ReplayWorkspace } from "@/lib/ReplayWorkspace";

function ReplayInner() {
  const search = useSearchParams();
  const symbol = (search.get("symbol") || "BTC_USDT").toUpperCase();
  return (
    <main>
      <h2>Historical replay</h2>
      <p style={{ color: "var(--muted)" }}>
        Walk a past chart candle by candle and watch the existing strategies decide with only the data that had closed
        at that moment. Same feature, strategy, validation, lifecycle and paper-fill code as live signals. Clocks are{" "}
        {TZ_LABEL}.
      </p>
      <ReplayWorkspace key={symbol} symbol={symbol} />
    </main>
  );
}

export default function ReplayPage() {
  return (
    <Suspense fallback={<p>Loading replay…</p>}>
      <ReplayInner />
    </Suspense>
  );
}
