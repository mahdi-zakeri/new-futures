"use client";

import { useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

const TFS = ["5m", "15m", "1h", "4h"];

type Stage = {
  stage: number;
  name: string;
  inputCount: number;
  outputCount: number;
  survivors: unknown[];
  eliminatedSample: unknown[];
  eliminatedTotal: number;
  truncatedPairs?: number;
};

type FunnelResponse = {
  generatedAt: number;
  config: Record<string, unknown>;
  stages: Stage[];
  timingsMs: Record<string, number>;
};

function fmt(v: unknown): string {
  if (v == null) return "—";
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : v.toFixed(3);
  if (Array.isArray(v)) return v.join(", ");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

/** Generic key/value table for whatever shape a stage's rows happen to have — stages carry
 * different fields (symbols, symbol+strategy pairs, near-miss detail), so this stays schema-free
 * rather than hand-listing columns per stage. */
function RowsTable({ rows, limit = 200 }: { rows: unknown[]; limit?: number }) {
  if (rows.length === 0) return <p style={{ color: "var(--muted)" }}>None.</p>;
  if (typeof rows[0] !== "object" || rows[0] === null) {
    // Stage 1's survivors are plain symbol strings, not row objects.
    return (
      <ul style={{ columns: 4, listStyle: "none", padding: 0, margin: 0 }}>
        {rows.slice(0, limit).map((r, i) => (
          <li key={i}>{fmt(r)}</li>
        ))}
      </ul>
    );
  }
  const objRows = rows as Record<string, unknown>[];
  const cols = Array.from(new Set(objRows.flatMap((r) => Object.keys(r))));
  return (
    <div style={{ overflowX: "auto" }}>
      <table>
        <thead>
          <tr>
            {cols.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {objRows.slice(0, limit).map((r, i) => (
            <tr key={i}>
              {cols.map((c) => {
                const v = r[c];
                const cls = c === "pass" ? (v ? "up" : "down") : undefined;
                return (
                  <td key={c} className={cls}>
                    {fmt(v)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function FunnelPage() {
  const [timeframe, setTimeframe] = useState("15m");
  const [topK, setTopK] = useState("50");
  const [minActivityScore, setMinActivityScore] = useState("");
  const [minWeight, setMinWeight] = useState("");
  const [result, setResult] = useState<FunnelResponse | null>(null);
  const [selected, setSelected] = useState(1);
  const [showEliminated, setShowEliminated] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function run() {
    setBusy(true);
    setErr("");
    try {
      const params = new URLSearchParams({ timeframe, top_k: topK || "50" });
      if (minActivityScore) params.set("min_activity_score", minActivityScore);
      if (minWeight) params.set("min_weight", minWeight);
      const r = await api<FunnelResponse>(`/api/v1/trading/funnel?${params}`);
      setResult(r);
      setSelected(1);
      setShowEliminated(false);
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  }

  const stage = result?.stages.find((s) => s.stage === selected) || null;

  return (
    <main>
      <h2>Symbol drill-down funnel</h2>
      <p style={{ color: "var(--muted)" }}>
        Eligibility → activity screening → cross-timeframe coherence → strategy routing → live gate evaluation. On-demand only — not scheduled, not
        precomputed.
      </p>
      <div className="toolbar">
        {TFS.map((tf) => (
          <button key={tf} className={tf === timeframe ? "primary" : ""} type="button" onClick={() => setTimeframe(tf)}>
            {tf}
          </button>
        ))}
        <input placeholder="top K" value={topK} onChange={(e) => setTopK(e.target.value)} style={{ width: 80 }} />
        <input placeholder="min activity score" value={minActivityScore} onChange={(e) => setMinActivityScore(e.target.value)} style={{ width: 140 }} />
        <input placeholder="min weight" value={minWeight} onChange={(e) => setMinWeight(e.target.value)} style={{ width: 100 }} />
        <button className="primary" type="button" onClick={run} disabled={busy}>
          {busy ? "Running…" : "Run funnel"}
        </button>
      </div>
      {err ? <p className="err">{err}</p> : null}

      {result ? (
        <>
          <section className="card" style={{ marginTop: "var(--space-16)", overflowX: "auto" }}>
            <div style={{ display: "flex", gap: "var(--space-6)", flexWrap: "wrap" }}>
              {result.stages.map((s, i) => (
                <div key={s.stage} style={{ display: "flex", alignItems: "center", gap: "var(--space-6)" }}>
                  <button
                    type="button"
                    className={s.stage === selected ? "primary" : ""}
                    onClick={() => setSelected(s.stage)}
                    style={{ textAlign: "left", minWidth: 150 }}
                  >
                    <div style={{ fontSize: 11 }}>
                      {s.stage}. {s.name}
                    </div>
                    <div style={{ fontSize: 18, fontWeight: 700 }}>
                      {s.inputCount} → {s.outputCount}
                    </div>
                  </button>
                  {i < result.stages.length - 1 ? <span style={{ color: "var(--muted)" }}>→</span> : null}
                </div>
              ))}
            </div>
            <p style={{ color: "var(--muted)", fontSize: 12, marginTop: "var(--space-6)" }}>
              generated {new Date(result.generatedAt).toISOString()} · timings (ms): {JSON.stringify(result.timingsMs)}
            </p>
          </section>

          {stage ? (
            <section className="card" style={{ marginTop: "var(--space-16)" }}>
              <div className="toolbar" style={{ justifyContent: "space-between" }}>
                <h3 style={{ margin: 0 }}>
                  Stage {stage.stage} — {stage.name}
                </h3>
                <label style={{ display: "flex", alignItems: "center", gap: "var(--space-5)" }}>
                  <input type="checkbox" checked={showEliminated} onChange={(e) => setShowEliminated(e.target.checked)} />
                  Show eliminated ({stage.eliminatedTotal})
                </label>
              </div>
              {!showEliminated ? (
                <RowsTable rows={stage.survivors} />
              ) : (
                <RowsTable rows={stage.eliminatedSample} />
              )}
              {stage.truncatedPairs ? (
                <p style={{ color: "var(--muted)", fontSize: 12 }}>{stage.truncatedPairs} additional (symbol, strategy) pairs truncated by max_stage5_pairs.</p>
              ) : null}
            </section>
          ) : null}
        </>
      ) : (
        <p style={{ color: "var(--muted)" }}>Click &quot;Run funnel&quot; to compute the cascade against the current universe.</p>
      )}
      <p style={{ marginTop: "var(--space-16)" }}>
        <Link href="/activity">← Activity</Link>
      </p>
    </main>
  );
}
