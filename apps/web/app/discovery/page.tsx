"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { fmtPct } from "@/lib/format";

const TIMEFRAMES = ["1m", "5m", "15m", "30m", "1h", "4h", "8h", "1d"] as const;
const POLL_MS = 4000;

type JobSummary = {
  jobId: string;
  status: string;
  startedAt: number;
  finishedAt?: number | null;
  survivorCount?: number | null;
  error?: string | null;
  config?: { symbols?: string; timeframe?: string; lookbackDays?: number };
};

type Condition = { field: string; op: string; value: string | number };
type Payload = {
  id: string;
  name: string;
  direction: string;
  timeframe: string;
  conditions: Condition[];
  config?: Record<string, unknown>;
};
type Survivor = {
  conditions: Condition[];
  direction: string;
  n: number;
  symbols: string[];
  winRate: number;
  expectancy: number;
  baselineRate: number;
  walkForward?: { isMean?: number | null; oosMean?: number | null; robustness?: string };
  flags?: string[];
  strategyPayload: Payload;
};
type Report = {
  kind?: string;
  params?: { forward_bars?: number };
  survivors?: Survivor[];
};
type JobDetail = JobSummary & {
  elapsedS?: number;
  report?: Report | null;
};

const DEFAULTS = {
  symbols: "BTC_USDT,ETH_USDT,SOL_USDT,DOGE_USDT",
  timeframe: "4h",
  lookbackDays: 365,
  forwardBars: 6,
  favorableReturn: 0.03,
  warmup: 60,
  maxConditions: 3,
  minSampleSize: 30,
  minSymbols: 3,
  baselineMultiple: 1.5,
  isBars: 180,
  oosBars: 60,
};

function condLabel(c: Condition) {
  return `${c.field} ${c.op} ${c.value}`;
}

function checklist(s: Survivor, forwardBars: number) {
  const conds = s.conditions.map(condLabel).join(" AND ");
  return `IF ${conds} THEN historically P(favorable ${forwardBars}-bar move) = ${Math.round(s.winRate * 100)}%, based on ${s.n} instances across ${s.symbols.length} symbols.`;
}

function elapsedLabel(startedAt: number, elapsedS?: number) {
  const sec = elapsedS != null ? elapsedS : Date.now() / 1000 - startedAt;
  const m = Math.floor(Math.max(0, sec) / 60);
  const s = Math.floor(Math.max(0, sec) % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

export default function DiscoveryPage() {
  const [form, setForm] = useState(DEFAULTS);
  const [job, setJob] = useState<JobDetail | null>(null);
  const [past, setPast] = useState<JobSummary[]>([]);
  const [err, setErr] = useState("");
  const [promoted, setPromoted] = useState<Record<string, string>>({});
  const [promoting, setPromoting] = useState<string | null>(null);
  const running = job?.status === "RUNNING";

  function loadList() {
    api<{ items: JobSummary[] }>("/api/v1/trading/pattern-discovery")
      .then((r) => setPast(r.items || []))
      .catch((e) => setErr((e as Error).message));
  }

  useEffect(() => {
    loadList();
  }, []);

  useEffect(() => {
    if (!job?.jobId || job.status !== "RUNNING") return;
    const tick = () => {
      api<JobDetail>(`/api/v1/trading/pattern-discovery/${job.jobId}`)
        .then((next) => {
          setJob(next);
          if (next.status !== "RUNNING") loadList();
        })
        .catch((e) => setErr((e as Error).message));
    };
    const id = setInterval(tick, POLL_MS);
    tick();
    return () => clearInterval(id);
  }, [job?.jobId, job?.status]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setErr("");
    setPromoted({});
    try {
      const rec = await api<JobDetail>("/api/v1/trading/pattern-discovery", {
        method: "POST",
        body: JSON.stringify(form),
      });
      setJob({ ...rec, status: rec.status || "RUNNING" });
    } catch (e2) {
      setErr((e2 as Error).message);
    }
  }

  async function promote(s: Survivor) {
    const payload = s.strategyPayload;
    setPromoting(payload.id);
    setErr("");
    try {
      await api("/api/v1/trading/strategies", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setPromoted((p) => ({ ...p, [payload.id]: "saved" }));
    } catch (e2) {
      setErr((e2 as Error).message);
    } finally {
      setPromoting(null);
    }
  }

  const survivors = job?.report?.survivors || [];
  const forwardBars = Number(job?.report?.params?.forward_bars || form.forwardBars);

  return (
    <main>
      <h2>Pattern discovery</h2>
      <p style={{ color: "var(--muted)" }}>
        Mines historical Ourbit klines for condition→outcome patterns. This is a long run (minutes): it fetches remote
        history and searches hundreds of combinations. It is not a forecast and does not auto-save strategies.
      </p>
      <div className="banner">
        <p>
          <span className="chip warn">SIMULATED_HISTORICAL_OUTCOME</span> Historical numbers describe these bars only —
          not a forecast. DISCOVER+VALIDATE only; nothing is auto-promoted into strategies.
        </p>
        <p style={{ color: "var(--muted)", marginTop: "var(--space-5)" }}>
          <strong>Survivorship bias:</strong> only currently-listed symbols are scanned — delisted contracts are excluded,
          which structurally biases every result toward symbols that survived.{" "}
          <strong>Not a guarantee of future performance.</strong>
        </p>
      </div>

      <form className="card" onSubmit={onSubmit} style={{ marginBottom: "var(--space-8)" }}>
        <h2>Run parameters</h2>
        <div className="toolbar">
          <input
            aria-label="Symbols"
            value={form.symbols}
            onChange={(e) => setForm({ ...form, symbols: e.target.value })}
            disabled={running}
          />
          <select
            aria-label="Timeframe"
            value={form.timeframe}
            onChange={(e) => setForm({ ...form, timeframe: e.target.value })}
            disabled={running}
          >
            {TIMEFRAMES.map((tf) => (
              <option key={tf}>{tf}</option>
            ))}
          </select>
          <button className="primary" type="submit" disabled={running}>
            {running ? "Running…" : "Run"}
          </button>
        </div>
        <div className="qa">
          {(
            [
              ["lookbackDays", "Lookback days"],
              ["forwardBars", "Forward bars"],
              ["favorableReturn", "Favorable return"],
              ["warmup", "Warmup bars"],
              ["maxConditions", "Max conditions"],
              ["minSampleSize", "Min sample size"],
              ["minSymbols", "Min symbols"],
              ["baselineMultiple", "Baseline multiple"],
              ["isBars", "IS bars"],
              ["oosBars", "OOS bars"],
            ] as const
          ).map(([key, label]) => (
            <div key={key}>
              <b>{label}</b>
              <input
                type="number"
                step={key === "favorableReturn" || key === "baselineMultiple" ? "0.01" : "1"}
                value={form[key]}
                disabled={running}
                onChange={(e) => setForm({ ...form, [key]: Number(e.target.value) })}
              />
            </div>
          ))}
        </div>
      </form>

      {err ? <p className="err">{err}</p> : null}

      {running && job ? (
        <p>
          Running {job.jobId} · elapsed {elapsedLabel(job.startedAt, job.elapsedS)}. Expect minutes — the page is polling,
          not stuck.
        </p>
      ) : null}
      {job?.status === "FAILED" ? <p className="err">{job.error || "Discovery failed."}</p> : null}

      {job?.status === "DONE" ? (
        <section className="card" style={{ marginBottom: "var(--space-8)" }}>
          <h2>Survivors</h2>
          {survivors.length === 0 ? (
            <p style={{ color: "var(--muted)" }}>None cleared every guard in this run.</p>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Conditions</th>
                    <th>Dir</th>
                    <th className="num">Win vs baseline</th>
                    <th className="num">N</th>
                    <th>Symbols</th>
                    <th>OOS</th>
                    <th>Complexity</th>
                    <th>Checklist</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {survivors.map((s) => {
                    const id = s.strategyPayload.id;
                    const complex = (s.flags || []).includes("LOW_EVIDENCE_FOR_COMPLEXITY");
                    const multiple = s.baselineRate > 0 ? s.winRate / s.baselineRate : 0;
                    return (
                      <tr key={id}>
                        <td>{s.conditions.map(condLabel).join(" AND ")}</td>
                        <td>
                          <span className={s.direction === "LONG" ? "chip up" : "chip down"}>{s.direction}</span>
                        </td>
                        <td className="num">
                          {fmtPct(s.winRate)} vs {fmtPct(s.baselineRate)} ({multiple.toFixed(2)}x)
                        </td>
                        <td className="num">{s.n}</td>
                        <td>{s.symbols.join(", ")}</td>
                        <td>
                          {s.walkForward?.robustness || "—"}
                          {s.walkForward?.oosMean != null ? ` · ${fmtPct(s.walkForward.oosMean)}` : ""}
                        </td>
                        <td>
                          {s.conditions.length}
                          {complex ? <span className="chip warn">LOW_EVIDENCE</span> : null}
                        </td>
                        <td>{checklist(s, forwardBars)}</td>
                        <td>
                          <button
                            type="button"
                            className="primary"
                            disabled={promoting === id}
                            onClick={() => promote(s)}
                          >
                            Promote
                          </button>
                          {promoted[id] ? (
                            <p>
                              saved{" "}
                              <Link href={`/strategies/${id}`}>{id}</Link>
                            </p>
                          ) : null}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      <section className="card">
        <h2>Recent runs</h2>
        {past.length === 0 ? (
          <p style={{ color: "var(--muted)" }}>No discovery jobs on this API yet.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Id</th>
                <th>Status</th>
                <th>Universe</th>
                <th className="num">Survivors</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {past.map((p) => (
                <tr key={p.jobId}>
                  <td>{p.jobId}</td>
                  <td>{p.status}</td>
                  <td>
                    {p.config?.symbols} · {p.config?.timeframe} · {p.config?.lookbackDays}d
                  </td>
                  <td className="num">{p.survivorCount ?? "—"}</td>
                  <td>
                    <button
                      type="button"
                      onClick={() => {
                        api<JobDetail>(`/api/v1/trading/pattern-discovery/${p.jobId}`)
                          .then(setJob)
                          .catch((e) => setErr((e as Error).message));
                      }}
                    >
                      Open
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </main>
  );
}
