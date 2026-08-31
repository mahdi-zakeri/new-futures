"use client";

import { useEffect, useState } from "react";
import { api, IntelRow } from "@/lib/api";
import { RankTable } from "@/lib/table";

export default function AnalyticsPage() {
  const [rows, setRows] = useState<IntelRow[]>([]);
  useEffect(() => {
    api<{ items: IntelRow[] }>("/api/v1/markets/rankings?by=anomaly&limit=50").then((r) => setRows(r.items));
  }, []);
  return (
    <main>
      <h2>Anomaly scanner</h2>
      <p style={{ color: "var(--muted)" }}>Sorted by anomaly score. Use Markets for saved-style filters (min score + tag).</p>
      <RankTable rows={rows} />
    </main>
  );
}
