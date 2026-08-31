"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, ourbitExchangeUrl } from "@/lib/api";
import { SignalPriceChart } from "@/lib/SignalPriceChart";
import { AiPanel, type AiContext } from "@/lib/AiPanel";
import { formatDateTime } from "@/lib/time";

type Ev = {
  eventId?: string;
  type?: string;
  ts?: number;
  fromState?: string;
  toState?: string;
  reason?: string;
  price?: number;
};

export default function SignalDetailPage() {
  const params = useParams<{ id: string }>();
  const [row, setRow] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const load = () => {
      api<Record<string, unknown>>(`/api/v1/trading/signals/${params.id}`)
        .then(setRow)
        .catch((e) => setErr(e.message));
    };
    load();
    const id = setInterval(load, 4000);
    return () => clearInterval(id);
  }, [params.id]);
  if (err) return <p className="err">{err}</p>;
  if (!row) return <p>Loading…</p>;
  const reasons = (row.reasons || { passed: [], failed: [], warnings: [] }) as {
    passed: string[];
    failed: string[];
    warnings: string[];
  };
  const monitor = (row.monitor || {}) as Record<string, unknown>;
  const events = (row.events || []) as Ev[];
  const outcome = (row.outcome || {}) as Record<string, unknown>;
  const groupScores = (row.groupScores || {}) as Record<string, number>;
  const conditions = (row.conditions || {}) as Record<string, string>;
  return (
    <main>
      <SignalPriceChart
        symbol={String(row.symbol)}
        timeframe={String(row.timeframe || "15m")}
        overlay={{
          id: String(row.id || params.id),
          direction: String(row.direction || ""),
          status: String(row.status || ""),
          label: row.strategy ? String(row.strategy) : undefined,
          setup: row.setup ? String(row.setup) : undefined,
          createdAt: Number(row.createdAt || 0),
          triggerTime: row.triggerTime != null ? Number(row.triggerTime) : undefined,
          entry: Number(row.entry || 0),
          stopLoss: Number(row.stopLoss || 0),
          takeProfit: row.takeProfit != null ? Number(row.takeProfit) : undefined,
          takeProfit1: row.takeProfit1 != null ? Number(row.takeProfit1) : undefined,
          takeProfit2: row.takeProfit2 != null ? Number(row.takeProfit2) : undefined,
          takeProfitFinal: row.takeProfitFinal != null ? Number(row.takeProfitFinal) : undefined,
          description: (row.description as { summary?: string; generatedAtIso?: string; closedAtIso?: string; whyGenerated?: string[]; whyClosed?: string[]; warnings?: string[]; timeframe?: string; session?: string; regime?: string; quality?: string }) || undefined,
        }}
        aiContext={(row.aiContext as AiContext) || null}
      />
      <div className="grid2" style={{ marginTop: "var(--space-16)" }}>
      <section className="card">
        <h2>
          {String(row.symbol)} {String(row.direction)} · {String(row.status)}
        </h2>
        <p>
          RULE_CONFIDENCE_SCORE <b>{String(row.confidenceScore)}</b>/100 — satisfied rule strength, not P(profit).
        </p>
        <p>
          RULE_VALIDATION_SCORE <b>{String(row.currentRuleScore ?? monitor.ruleScore ?? "")}</b>
          {row.initialRuleScore != null ? ` (initial ${String(row.initialRuleScore)})` : ""} — not a probability.
        </p>
        <p>
          <a className="primary" href={ourbitExchangeUrl(String(row.symbol))} target="_blank" rel="noopener noreferrer">
            Open on Ourbit
          </a>{" "}
          <Link href={`/symbol/${String(row.symbol)}`}>Symbol chart</Link>{" "}
          <Link href="/signals">All signals</Link>
        </p>
        <div className="qa">
          {[
            "strategy",
            "timeframe",
            "entry",
            "stopLoss",
            "takeProfit1",
            "takeProfit2",
            "takeProfitFinal",
            "riskReward",
            "session",
            "marketRegime",
            "strategyVersion",
            "featureVersion",
            "lifecycleVersion",
            "triggerPrice",
            "entrySlippagePct",
            "poorEntry",
          ].map((k) => (
            <div key={k}>
              <b>{k}</b>
              <span>{String(row[k] ?? "")}</span>
            </div>
          ))}
        </div>
        <h2>Live monitor</h2>
        <div className="qa">
          {["state", "last", "distanceToEntryPct", "distanceToSlPct", "distanceToTpPct", "ruleScore", "signalAgeS", "timeToExpirationS", "dataStale"].map(
            (k) => (
              <div key={k}>
                <b>{k}</b>
                <span>{String(monitor[k] ?? "")}</span>
              </div>
            )
          )}
        </div>
        {(monitor.warnings as string[] | undefined)?.length ? (
          <p className="err">Warnings: {(monitor.warnings as string[]).join(", ")}</p>
        ) : null}
        {row.setup || Object.keys(groupScores).length ? (
          <>
            <h2>Setup</h2>
            <p>
              {String(row.setup ?? "—")} · grade <b>{String(row.quality ?? "—")}</b> · {String(row.signalTier ?? "")} ·
              RULE_SCORE <b>{String(row.ruleScore ?? "")}</b>/100 (satisfied rule strength, not a probability)
            </p>
            <div className="qa">
              {Object.entries(groupScores).map(([k, v]) => (
                <div key={k}>
                  <b>{k}</b>
                  <span>{v}</span>
                </div>
              ))}
            </div>
            <h2>Layer conditions</h2>
            <div className="qa">
              {Object.entries(conditions).map(([k, v]) => (
                <div key={k}>
                  <b>{k}</b>
                  <span className={v === "FAIL" ? "down" : v === "PASS" ? "up" : ""}>{v}</span>
                </div>
              ))}
            </div>
          </>
        ) : null}
      </section>
      <section className="card">
        <h2>Lifecycle</h2>
        <ol className="life">
          {events.map((e) => (
            <li key={e.eventId || `${e.type}-${e.ts}`}>
              <b>{e.type}</b> {e.fromState} → {e.toState}
              <span>
                {e.reason} @ {e.price} · {e.ts ? formatDateTime(e.ts) : ""}
              </span>
            </li>
          ))}
        </ol>
        <h2>Outcome</h2>
        <pre style={{ fontSize: 11 }}>{JSON.stringify(outcome, null, 2)}</pre>
        <h2>Passed</h2>
        <ul>
          {(reasons.passed || []).map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
        <h2>Warnings</h2>
        <ul>
          {(reasons.warnings || []).map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
        <h2>Failed</h2>
        <ul>
          {(reasons.failed || []).map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
        <h2>Features at signal</h2>
        <pre style={{ fontSize: 11 }}>{JSON.stringify(row.featuresAtSignal, null, 2)}</pre>
      </section>
      </div>
    </main>
  );
}
