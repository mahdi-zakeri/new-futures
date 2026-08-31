"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

type Strat = { id: string; name: string; version: string; kind: string; direction: string; config: Record<string, unknown> };

export default function StrategiesPage() {
  const [items, setItems] = useState<Strat[]>([]);
  const [field, setField] = useState("RSI");
  const [op, setOp] = useState(">");
  const [value, setValue] = useState("55");
  const [conds, setConds] = useState<{ field: string; op: string; value: string }[]>([]);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    api<{ items: Strat[] }>("/api/v1/trading/strategies").then((r) => setItems(r.items));
  }, [msg]);
  return (
    <main className="grid2">
      <section className="card">
        <h2>Catalog</h2>
        <p style={{ color: "var(--muted)" }}>Versioned rule strategies. Parameters are JSON, not hidden model weights.</p>
        <ul>
          {items.map((s) => (
            <li key={s.id}>
              <Link href={`/strategies/${s.id}`}>
                {s.name} {s.version}
              </Link>{" "}
              · {s.kind} · {s.direction}
            </li>
          ))}
        </ul>
      </section>
      <section className="card">
        <h2>Rule builder</h2>
        <div className="toolbar">
          <select value={field} onChange={(e) => setField(e.target.value)}>
            {["RSI", "relative_volume", "ATR_percentage", "trend", "volume_class", "volatility_class", "news_impact", "news_confidence", "news_direction", "news_event", "HIGH_IMPACT_BEARISH_NEWS", "capital_flow_score", "flow_confidence", "capital_flow_state", "flow_bias", "oi_change", "volume_ratio", "leverage_pressure", "cvd_direction", "HIGH_CHASE_RISK"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <select value={op} onChange={(e) => setOp(e.target.value)}>
            {["+", ">", ">=", "<", "<=", "="].filter((x) => x !== "+").map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <input value={value} onChange={(e) => setValue(e.target.value)} />
          <button onClick={() => setConds([...conds, { field, op, value }])}>Add</button>
        </div>
        <ul>
          {conds.map((c, i) => (
            <li key={i}>
              {c.field} {c.op} {c.value}
            </li>
          ))}
        </ul>
        <button
          className="primary"
          onClick={() => {
            api("/api/v1/trading/strategies", {
              method: "POST",
              body: JSON.stringify({
                id: `custom_${Date.now()}`,
                name: "CustomRule",
                direction: "LONG",
                conditions: conds.map((c) => ({ ...c, value: Number.isNaN(Number(c.value)) ? c.value : Number(c.value) })),
              }),
            })
              .then(() => setMsg("saved"))
              .catch((e) => setMsg(e.message));
          }}
        >
          Save version
        </button>
        {msg ? <p>{msg}</p> : null}
      </section>
    </main>
  );
}
