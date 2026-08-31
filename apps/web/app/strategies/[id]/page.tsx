"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";

export default function StrategyDetailPage() {
  const params = useParams<{ id: string }>();
  const [row, setRow] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api<Record<string, unknown>>(`/api/v1/trading/strategies/${params.id}`)
      .then(setRow)
      .catch((e) => setErr(e.message));
  }, [params.id]);
  if (err) return <p className="err">{err}</p>;
  if (!row) return <p>Loading…</p>;
  const health = (row.health || {}) as Record<string, unknown>;
  const layers = (row.layers || []) as string[];
  return (
    <main className="grid2">
      <section className="card">
        <h2>
          {String(row.name)} {String(row.version)}
        </h2>
        <p>
          Health <b>{String(health.status)}</b> · {String(row.kind)} · {String(row.direction)}
          {row.scoreKind ? ` · ${String(row.scoreKind)} (satisfied rule strength, not P(profit))` : ""}
        </p>
        {layers.length ? (
          <>
            <h2>Decision layers</h2>
            <ol className="life">
              {layers.map((l, i) => (
                <li key={l}>
                  <b>
                    {i + 1}. {l}
                  </b>
                </li>
              ))}
            </ol>
          </>
        ) : null}
        <pre style={{ fontSize: 12 }}>{JSON.stringify(row.config, null, 2)}</pre>
      </section>
      <section className="card">
        <h2>Health reasons</h2>
        <ul>
          {((health.reasons as string[]) || []).map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
        <h2>Recent signals</h2>
        <pre style={{ fontSize: 11, maxHeight: 280, overflow: "auto" }}>{JSON.stringify(row.signals, null, 2)}</pre>
      </section>
    </main>
  );
}
