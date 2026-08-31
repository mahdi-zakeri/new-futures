"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, IntelRow } from "@/lib/api";
import { RankTable } from "@/lib/table";

export default function ScannerPage() {
  const [by, setBy] = useState("overall");
  const [rows, setRows] = useState<IntelRow[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    api<{ items: IntelRow[] }>(`/api/v1/trading/scanner?by=${by}&limit=80`)
      .then((r) => {
        setRows(r.items ?? []);
        setErr("");
      })
      .catch((e) => setErr(e.message));
  }, [by]);
  return (
    <main>
      <h2>Scanner</h2>
      <p style={{ color: "var(--muted)" }}>Rankings from the existing feature/score engine plus rule-signal strength.</p>
      <div className="toolbar">
        {["overall", "volatility", "momentum", "volume", "trend", "liquidity", "funding", "anomaly", "breakouts", "signal"].map((x) => (
          <button key={x} className={x === by ? "primary" : ""} onClick={() => setBy(x)}>
            {x}
          </button>
        ))}
      </div>
      {err ? <p className="err">{err}</p> : null}
      <RankTable rows={rows} />
      <p style={{ fontSize: 12, color: "var(--muted)" }}>
        Signal column uses RULE_CONFIDENCE_SCORE when an ACTIVE/CANDIDATE signal exists. See <Link href="/signals">Signals</Link>.
      </p>
    </main>
  );
}
