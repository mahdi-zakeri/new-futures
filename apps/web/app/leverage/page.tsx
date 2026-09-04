"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/lib/ui/States";

type Row = { symbol: string; leverageTier: string };

type Catalog = {
  items: Row[];
  tiers?: Record<string, number>;
  tierOrder?: string[];
  universe?: number;
  note?: string;
};

const FALLBACK_TIERS = ["CORE", "MAJOR", "STANDARD", "HIGH_RISK", "SPECULATIVE", "UNKNOWN"];

export default function LeveragePage() {
  const [data, setData] = useState<Catalog | null>(null);
  const [err, setErr] = useState("");
  const [tier, setTier] = useState("ALL");
  const [q, setQ] = useState("");

  useEffect(() => {
    api<Catalog>("/api/v1/trading/leverage")
      .then(setData)
      .catch((e) => setErr(e.message));
  }, []);

  const order = data?.tierOrder?.length ? data.tierOrder : FALLBACK_TIERS;
  const counts = data?.tiers || {};
  const rows = useMemo(() => {
    const needle = q.trim().toUpperCase();
    return (data?.items || []).filter((r) => {
      if (tier !== "ALL" && r.leverageTier !== tier) return false;
      if (needle && !r.symbol.includes(needle)) return false;
      return true;
    });
  }, [data, tier, q]);

  return (
    <main>
      <h2>Leverage</h2>
      <p className="page-kicker">
        Max-leverage category from Ourbit contract metadata. Analysis only — not a trade signal.
      </p>

      {err ? <ErrorState>Unable to load leverage catalog. {err}</ErrorState> : null}
      {!err && !data ? <LoadingSkeleton rows={6} /> : null}

      {data ? (
        <>
          <div className="toolbar" style={{ marginTop: "var(--space-12)", marginBottom: "var(--space-12)", flexWrap: "wrap" }}>
            <button type="button" className={tier === "ALL" ? "primary" : ""} aria-pressed={tier === "ALL"} onClick={() => setTier("ALL")}>
              All {data.universe ?? data.items.length}
            </button>
            {order.map((id) => (
              <button
                key={id}
                type="button"
                className={tier === id ? "primary" : ""}
                aria-pressed={tier === id}
                onClick={() => setTier(id)}
              >
                {id.replaceAll("_", " ")} {counts[id] ?? 0}
              </button>
            ))}
            <input
              value={q}
              onChange={(e) => setQ(e.target.value.toUpperCase())}
              placeholder="Filter symbol"
              aria-label="Filter symbol"
              style={{ minHeight: 44 }}
            />
          </div>

          <section className="card" style={{ overflowX: "auto" }}>
            {rows.length === 0 ? (
              <EmptyState>
                {data.items.length === 0
                  ? "No contract leverage yet. The worker refreshes maxLeverage about every 12 hours."
                  : "No symbols match this filter."}
              </EmptyState>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th>Category</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.symbol}>
                      <td>
                        <Link className="sym" href={`/symbol/${r.symbol}?tab=vol-expansion`}>
                          {r.symbol}
                        </Link>
                      </td>
                      <td>
                        <span className="chip">{r.leverageTier.replaceAll("_", " ")}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      ) : null}
    </main>
  );
}
