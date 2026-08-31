"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Feature = {
  id: string;
  name?: string;
  featureEnabled?: boolean;
  onlineAllowed?: boolean;
  onlineRequired?: boolean;
  sources?: string[];
  dataTypes?: string[];
  refresh?: string;
  note?: string;
};

type AdmissionRow = { symbol: string; tier?: number; reason?: string };

type SymbolAdmission = {
  enabled?: boolean;
  entryUsd?: number;
  exitUsd?: number;
  dwellSeconds?: number;
  tier1Count?: number;
  symbols?: AdmissionRow[];
};

type Snap = {
  enabled?: boolean;
  mode?: string;
  symbolMode?: string;
  symbols?: string[];
  currentlyConsuming?: string[];
  allowedCalls?: number;
  budget?: { hour?: { requests?: number; bytes?: number }; day?: { requests?: number; bytes?: number } };
  features?: Feature[];
  recentDenied?: { code?: string; feature?: string; message?: string }[];
  symbolAdmission?: SymbolAdmission;
  note?: string;
};

export default function OnlineDataPage() {
  const [snap, setSnap] = useState<Snap | null>(null);
  const [err, setErr] = useState("");
  const [mode, setMode] = useState("full");

  function load() {
    api<Snap>("/api/v1/online-data")
      .then((r) => {
        setSnap(r);
        setMode(r.mode || "full");
        setErr("");
      })
      .catch((e) => setErr(e.message));
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <main>
      <h2>Online data policy</h2>
      <p style={{ color: "var(--muted)" }}>
        Feature enabled is not permission to download. Master switch, mode, per-feature online, source, type, symbol,
        timeframe, and budget all gate live fetches. Denied requests use cache.
      </p>
      {err ? <p className="err">{err}</p> : null}
      {snap ? (
        <>
          <div className="toolbar">
            <span>
              Master: <b>{snap.enabled ? "ON" : "OFF"}</b> · mode <b>{snap.mode}</b> · calls {snap.allowedCalls ?? 0}
            </span>
            {(["offline", "cached", "selective", "full"] as const).map((m) => (
              <button
                key={m}
                className={m === mode ? "primary" : ""}
                type="button"
                onClick={() => {
                  api("/api/v1/online-data", { method: "PATCH", body: JSON.stringify({ mode: m, enabled: m !== "offline" }) })
                    .then(() => load())
                    .catch((e) => setErr(e.message));
                }}
              >
                {m}
              </button>
            ))}
          </div>
          <p style={{ color: "var(--muted)" }}>{snap.note}</p>
          <section className="card">
            <h3>Symbol Admission Gate</h3>
            <p style={{ color: "var(--muted)" }}>
              Tier 1 (kline + depth) admission: rank, unusualVol, restricted_universe, and volume threshold
              (entry ${(snap.symbolAdmission?.entryUsd ?? 0).toLocaleString()} / exit $
              {(snap.symbolAdmission?.exitUsd ?? 0).toLocaleString()}, {snap.symbolAdmission?.dwellSeconds ?? 0}s dwell).
            </p>
            <p>
              Gate: <b>{snap.symbolAdmission?.enabled ? "ON" : "OFF"}</b> · Tier 1 symbols:{" "}
              <b>{snap.symbolAdmission?.tier1Count ?? 0}</b>
            </p>
            {snap.symbolAdmission?.symbols?.length ? (
              <table>
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th>Tier</th>
                    <th>Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {snap.symbolAdmission.symbols
                    .filter((r) => r.tier === 1)
                    .map((r) => (
                      <tr key={r.symbol}>
                        <td>{r.symbol}</td>
                        <td>{r.tier}</td>
                        <td>{r.reason}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            ) : (
              <p style={{ color: "var(--muted)" }}>No admission state yet — enable the gate and wait one ingest cycle.</p>
            )}
          </section>
          <section className="card">
            <h3>Currently allowed to consume online data</h3>
            <p>{(snap.currentlyConsuming || []).join(", ") || "none"}</p>
            <p>
              Hour {snap.budget?.hour?.requests ?? 0} req / {snap.budget?.hour?.bytes ?? 0} B · Day{" "}
              {snap.budget?.day?.requests ?? 0} req
            </p>
          </section>
          <section className="card">
            <table>
              <thead>
                <tr>
                  <th>Feature</th>
                  <th>Visible</th>
                  <th>Online</th>
                  <th>Required</th>
                  <th>Types</th>
                  <th>Refresh</th>
                </tr>
              </thead>
              <tbody>
                {(snap.features || []).map((f) => (
                  <tr key={f.id}>
                    <td>
                      {f.name}
                      <div style={{ color: "var(--muted)", fontSize: 12 }}>{f.id}</div>
                    </td>
                    <td>{f.featureEnabled ? "yes" : "no"}</td>
                    <td>{f.onlineAllowed ? "yes" : "no"}</td>
                    <td>{f.onlineRequired ? "yes" : "no"}</td>
                    <td>{(f.dataTypes || []).join(", ")}</td>
                    <td>{f.refresh}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="card">
            <h3>Recent denials</h3>
            <ul>
              {(snap.recentDenied || []).slice(0, 12).map((d, i) => (
                <li key={i}>
                  {d.code} · {d.feature} · {d.message}
                </li>
              ))}
            </ul>
          </section>
        </>
      ) : null}
    </main>
  );
}
