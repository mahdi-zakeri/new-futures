"use client";

import { FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function SettingsPage() {
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [msg, setMsg] = useState("");
  useEffect(() => {
    api<{ weights: Record<string, number> }>("/api/v1/settings/scoring").then((r) => setWeights(r.weights));
  }, []);
  async function save(e: FormEvent) {
    e.preventDefault();
    await fetch("/api/v1/settings/scoring", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ weights }),
    });
    setMsg("Saved in process memory. Persist to Postgres in a later migration if needed.");
  }
  return (
    <main className="card">
      <h2>Scoring weights</h2>
      <p style={{ color: "var(--muted)" }}>Must sum conceptually to 1. Engine renormalizes.</p>
      <form onSubmit={save} className="qa">
        {Object.entries(weights).map(([k, v]) => (
          <div key={k}>
            <b>{k}</b>
            <input
              type="number"
              step="0.01"
              value={v}
              onChange={(e) => setWeights({ ...weights, [k]: Number(e.target.value) })}
            />
          </div>
        ))}
        <button className="primary">Save</button>
      </form>
      {msg ? <p>{msg}</p> : null}
    </main>
  );
}
