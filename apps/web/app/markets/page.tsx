"use client";

import { useEffect, useState } from "react";
import { api, IntelRow } from "@/lib/api";
import { RankTable } from "@/lib/table";
import { EmptyState, ErrorState } from "@/lib/ui/States";
import { MarketTreemap } from "@/lib/ui/MarketTreemap";

export default function MarketsPage() {
  const [by, setBy] = useState("overall");
  const [q, setQ] = useState("");
  const [minScore, setMinScore] = useState("");
  const [rows, setRows] = useState<IntelRow[]>([]);
  const [err, setErr] = useState("");
  const [ready, setReady] = useState(false);
  // MarketTreemap fetches its own (full-universe) data independently of this page's
  // /markets/rankings call — kept always-mounted (hidden via CSS, not unmounted) so
  // toggling List/Map never re-fetches; see report for why /markets/rankings (a scored,
  // limit-150 subset) isn't the right source for a whole-market box-size-by-volume view.
  const [view, setView] = useState<"list" | "map">("list");

  useEffect(() => {
    setReady(false);
    const params = new URLSearchParams({ by, limit: "150" });
    if (q) params.set("q", q);
    if (minScore) params.set("min_score", minScore);
    api<{ items: IntelRow[] }>(`/api/v1/markets/rankings?${params}`)
      .then((r) => {
        setRows(r.items);
        setErr("");
      })
      .catch((e) => setErr(e.message))
      .finally(() => setReady(true));
  }, [by, q, minScore]);

  return (
    <main>
      <div className="page-head">
        <h1>Markets</h1>
        <p className="page-kicker">Universe ranking. Scores are rule overlays, not trade signals.</p>
      </div>
      <div className="toolbar">
        <button type="button" className={view === "list" ? "primary" : ""} onClick={() => setView("list")}>
          List
        </button>
        <button type="button" className={view === "map" ? "primary" : ""} onClick={() => setView("map")}>
          Map
        </button>
      </div>
      <div style={{ display: view === "list" ? "block" : "none" }}>
        <div className="toolbar">
          <input placeholder="Symbol" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter symbol" />
          <select value={by} onChange={(e) => setBy(e.target.value)} aria-label="Rank by">
            {["overall", "volatility", "momentum", "volume", "trend", "orderFlow", "funding", "liquidity", "anomaly", "breakouts", "breakdowns"].map((x) => (
              <option key={x} value={x}>
                {x}
              </option>
            ))}
          </select>
          <input placeholder="Min score" value={minScore} onChange={(e) => setMinScore(e.target.value)} aria-label="Minimum score" />
        </div>
        {err ? <ErrorState>{err}</ErrorState> : null}
        {ready && !err && rows.length === 0 ? <EmptyState>No symbols match this filter.</EmptyState> : null}
        {rows.length ? <RankTable rows={rows} /> : null}
      </div>
      {/* Always mounted (just hidden) so switching back to Map never re-fetches — see the
          `view` state comment above. */}
      <div style={{ display: view === "map" ? "block" : "none" }}>
        <MarketTreemap />
      </div>
    </main>
  );
}
