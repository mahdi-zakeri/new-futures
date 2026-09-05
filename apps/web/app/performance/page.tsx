"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { AnalyticBars } from "@/lib/AnalyticBars";
import { DisciplineTab } from "@/lib/DisciplineTab";
import { fmtDurationSec, fmtLeverage, fmtMoney, fmtNum, fmtPct, fmtPctSigned, fmtPrice, fmtR, fmtScore, fmtUsd, signedClass } from "@/lib/format";
import { formatDateTime } from "@/lib/time";
import { AlertRow } from "@/lib/ui/AlertRow";
import { DrawdownCurve } from "@/lib/ui/DrawdownCurve";
import { EquityCurve, type EquityPoint } from "@/lib/ui/EquityCurve";
import { InsightCard } from "@/lib/ui/InsightCard";
import { MetricCard } from "@/lib/ui/MetricCard";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/lib/ui/States";
import { SourceBanner, sourceLabel } from "@/lib/ui/SourceBanner";
import { LessonChip, TradeDetail, type TradeView } from "@/lib/ui/TradeDetail";

type Overview = {
  sampleSize?: number;
  netPnl?: number;
  grossPnl?: number;
  fees?: number;
  roi?: number | null;
  winRate?: number | null;
  profitFactor?: number | null;
  expectancy?: number | null;
  expectancyR?: number | null;
  averageWin?: number | null;
  averageLoss?: number | null;
  averageR?: number | null;
  largestWin?: number | null;
  largestLoss?: number | null;
  sharpe?: number | null;
  sortino?: number | null;
  calmar?: number | null;
  averageDurationSec?: number | null;
  streaks?: { currentStreak?: number; maxLosingStreak?: number; maxWinningStreak?: number };
  drawdown?: { currentDrawdown?: number | null; maxDrawdown?: number | null; recoveryFactor?: number | null };
  formulas?: Record<string, string>;
  initialCapital?: number | null;
  finalEquity?: number | null;
  capitalBasis?: string | null;
};

/** Which of the 4-tier live capital-basis chain (engine.py) produced initialCapital/roi/drawdown
 * — or "paper_default" for the paper source. Always shown, never left ambiguous. */
const CAPITAL_BASIS_LABEL: Record<string, string> = {
  backsolved_equity: "Based on real account equity (current balance minus closed-trade PnL).",
  deposit_total: "Based on real transfer records into your futures wallet.",
  user_provided: "Based on your manually entered starting capital — not exchange-verified.",
  unavailable: "Unavailable — no real capital basis for this account yet.",
  paper_default: "Paper simulation's configured starting capital.",
};

function capitalBasisLabel(basis?: string | null): string {
  return (basis && CAPITAL_BASIS_LABEL[basis]) || "Capital basis unknown.";
}

type Alert = {
  kind?: string;
  severity?: string;
  title?: string;
  explanation?: string;
  value?: unknown;
  threshold?: unknown;
  sampleSize?: number;
  recommendedAction?: string;
};

type Insight = {
  title?: string;
  evidence?: string;
  suggestedAction?: string;
  strength?: string;
  sampleSize?: number;
};

type GroupRow = {
  key: string;
  sampleSize: number;
  netPnl: number;
  winRate: number | null;
  expectancy: number | null;
  insufficientSample?: boolean;
  profitFactor?: number;
  averageR?: number;
};

export default function PerformancePage() {
  const [snap, setSnap] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState("");
  const [tab, setTab] = useState("overview");
  const [source, setSource] = useState<"live" | "paper">("live");
  const [loading, setLoading] = useState(false);
  const [symbolFilter, setSymbolFilter] = useState<string | null>(null);
  const [sideFilter, setSideFilter] = useState<string | null>(null);
  const [resultFilter, setResultFilter] = useState<"win" | "loss" | null>(null);
  const [selected, setSelected] = useState<TradeView | null>(null);
  const [capitalOverride, setCapitalOverride] = useState<number | null>(null);
  const [capitalOverrideInput, setCapitalOverrideInput] = useState("");
  const [capitalOverrideMsg, setCapitalOverrideMsg] = useState("");
  const [capitalOverrideErr, setCapitalOverrideErr] = useState("");

  useEffect(() => {
    api<{ value: number | null }>("/api/v1/settings/live-capital-override")
      .then((r) => {
        setCapitalOverride(r.value ?? null);
        setCapitalOverrideInput(r.value != null ? String(r.value) : "");
      })
      .catch(() => undefined);
  }, []);

  async function submitCapitalOverride(rawInput: string) {
    setCapitalOverrideMsg("");
    setCapitalOverrideErr("");
    const trimmed = rawInput.trim();
    const value = trimmed === "" ? null : Number(trimmed);
    if (value != null && (!Number.isFinite(value) || value <= 0)) {
      setCapitalOverrideErr("Enter a positive number, or clear the field to remove the override.");
      return;
    }
    try {
      const r = await api<{ value: number | null }>("/api/v1/settings/live-capital-override", {
        method: "POST",
        body: JSON.stringify({ value }),
      });
      setCapitalOverride(r.value ?? null);
      setCapitalOverrideMsg(r.value != null ? `Saved — $${r.value.toLocaleString()} (not exchange-verified).` : "Cleared.");
    } catch (e2) {
      setCapitalOverrideErr((e2 as Error).message);
    }
  }

  function saveCapitalOverride(e: FormEvent) {
    e.preventDefault();
    submitCapitalOverride(capitalOverrideInput);
  }

  useEffect(() => {
    let cancelled = false;
    const load = (refresh = false) => {
      setLoading(true);
      const q = new URLSearchParams(refresh ? { refresh: "true" } : {});
      const qs = q.toString();
      api<Record<string, unknown>>(`/api/v1/trading/performance/${source}${qs ? `?${qs}` : ""}`)
        .then((r) => {
          if (cancelled) return;
          setSnap(r);
          setErr("");
        })
        .catch((e) => {
          if (cancelled) return;
          setErr(e.message);
          setSnap(null);
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    };
    load(true);
    const id = setInterval(() => load(false), source === "live" ? 45000 : 8000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [source]);

  const ov = (snap?.overview || {}) as Overview;
  const openBook = (snap?.openBook || {}) as {
    equity?: number;
    drawdown?: number;
    openCount?: number;
    exposure?: number;
    fees?: number;
    funding?: number;
  };
  const alerts = (snap?.alerts || []) as Alert[];
  const insights = (snap?.insights || []) as Insight[];
  const trades = (snap?.trades || []) as TradeView[];
  const bySymbol = (snap?.bySymbol || []) as GroupRow[];
  const byDir = (snap?.byDirection || []) as GroupRow[];
  const byStrategy = (snap?.byStrategy || []) as GroupRow[];
  const scorecard = snap?.scorecard as {
    overall?: number;
    categories?: Record<string, { score: number; note: string }>;
    strongest?: string;
    weakest?: string;
  } | undefined;
  const dq = snap?.dataQuality as { confidence?: string; note?: string; closedCount?: number } | undefined;
  const rr = snap?.riskReward as Record<string, unknown> | undefined;
  const behavior = snap?.behavior as {
    patterns?: { title?: string; explanation?: string; severity?: string; count?: number; sampleSize?: number }[];
  } | undefined;
  const curve = ((ov as { equityCurve?: EquityPoint[] }).equityCurve || []) as EquityPoint[];
  const cfg = (snap?.config || {}) as {
    maxDrawdown?: number;
    maxDailyLoss?: number;
    maxRiskPerTrade?: number;
    initialCapital?: number | null;
    capitalBasis?: string | null;
    minRiskReward?: number;
  };

  const filteredTrades = useMemo(() => {
    return trades.filter((t) => {
      if (symbolFilter && t.symbol !== symbolFilter) return false;
      if (sideFilter && t.direction !== sideFilter) return false;
      if (resultFilter === "win" && t.win !== true) return false;
      if (resultFilter === "loss" && t.win !== false) return false;
      return true;
    });
  }, [trades, symbolFilter, sideFilter, resultFilter]);

  const lessonCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const t of filteredTrades) {
      for (const l of t.lessons || []) {
        counts[l.tag] = (counts[l.tag] || 0) + 1;
      }
    }
    return Object.entries(counts).sort((a, b) => b[1] - a[1]);
  }, [filteredTrades]);

  const tabs = [
    ["overview", "Overview"],
    ["alerts", "Alerts"],
    ["pnl", "PnL"],
    ["rr", "Risk/Reward"],
    ["behavior", "Behavior"],
    ["symbols", "Symbols"],
    ["scorecard", "Scorecard"],
    ["trades", "Trades"],
    ["improve", "Insights"],
    ["discipline", "Discipline"],
  ] as const;

  function goTrades(opts: { symbol?: string; side?: string; result?: "win" | "loss" }) {
    if (opts.symbol) setSymbolFilter(opts.symbol);
    if (opts.side) setSideFilter(opts.side);
    if (opts.result) setResultFilter(opts.result);
    setTab("trades");
  }

  const srcTitle = source === "live" ? "Live account performance" : "Paper performance";
  const srcChip = sourceLabel(source);

  return (
    <main>
      <div className="page-head">
        <h1>{srcTitle}</h1>
        <p className="page-kicker">
          {(snap?.label as string) || "Closed-trade analytics"} · confidence {dq?.confidence || "—"}
          {dq?.closedCount != null ? ` · ${dq.closedCount} closed` : ""}
        </p>
      </div>

      <div className="toolbar" role="tablist" aria-label="Data source">
        <button
          type="button"
          role="tab"
          aria-selected={source === "live"}
          aria-pressed={source === "live"}
          className={source === "live" ? "primary" : ""}
          onClick={() => setSource("live")}
        >
          LIVE ACCOUNT
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={source === "paper"}
          aria-pressed={source === "paper"}
          className={source === "paper" ? "primary" : ""}
          onClick={() => setSource("paper")}
        >
          PAPER SIMULATION
        </button>
        <button
          type="button"
          disabled={loading}
          onClick={() => {
            setLoading(true);
            api<Record<string, unknown>>(`/api/v1/trading/performance/${source}?refresh=true`)
              .then((r) => {
                setSnap(r);
                setErr("");
              })
              .catch((e) => setErr(e.message))
              .finally(() => setLoading(false));
          }}
        >
          {loading ? "Syncing…" : "Refresh"}
        </button>
      </div>

      <SourceBanner source={source} />

      {err ? (
        <ErrorState>
          {err}
          {source === "live" ? " — need API keys + online account allowed. Try Paper." : ""}
        </ErrorState>
      ) : null}
      {!snap && !err ? <LoadingSkeleton rows={4} /> : null}

      {snap ? (
        <>
          {dq?.note ? <p className="page-kicker">{dq.note}</p> : null}

          <div className="toolbar" role="tablist" aria-label="Performance sections">
            {tabs.map(([id, label]) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={tab === id}
                className={tab === id ? "primary" : ""}
                onClick={() => setTab(id)}
              >
                {label}
                {id === "alerts" && alerts.length ? ` (${alerts.length})` : ""}
              </button>
            ))}
          </div>

          {tab === "overview" ? (
            <>
              <div className="kpis kpis6">
                <MetricCard
                  primary
                  label={`${srcChip} · Net PnL`}
                  value={fmtMoney(ov.netPnl)}
                  tone={signedClass(ov.netPnl)}
                  context={`n=${ov.sampleSize ?? 0} closed`}
                  title={ov.formulas?.netPnl}
                />
                <MetricCard label={`${srcChip} · ROI`} value={fmtPctSigned(ov.roi)} tone={signedClass(ov.roi)} title={capitalBasisLabel(ov.capitalBasis)} />
                <MetricCard label={`${srcChip} · Win rate`} value={fmtPct(ov.winRate)} title={ov.formulas?.winRate} />
                <MetricCard label={`${srcChip} · Profit factor`} value={fmtNum(ov.profitFactor)} title={ov.formulas?.profitFactor} />
                <MetricCard label={`${srcChip} · Expectancy`} value={fmtMoney(ov.expectancy)} tone={signedClass(ov.expectancy)} title={ov.formulas?.expectancy} />
                <MetricCard
                  label={`${srcChip} · Max drawdown`}
                  value={fmtPct(ov.drawdown?.maxDrawdown)}
                  tone={(ov.drawdown?.maxDrawdown || 0) > 0.1 ? "down" : ""}
                  title={`${ov.formulas?.drawdown ? ov.formulas.drawdown + " — " : ""}${capitalBasisLabel(ov.capitalBasis)}`}
                />
              </div>

              <section className="card" style={{ marginBottom: 12 }}>
                <h2>{srcChip} · Risk now</h2>
                <div className="kpis kpis6" style={{ marginBottom: 0 }}>
                  <MetricCard
                    label={`${srcChip} · Current DD`}
                    value={fmtPct(ov.drawdown?.currentDrawdown ?? openBook.drawdown)}
                    tone={(ov.drawdown?.currentDrawdown || 0) > 0.05 ? "warn" : ""}
                    context={cfg.maxDrawdown != null ? `limit ${fmtPct(cfg.maxDrawdown)}` : undefined}
                  />
                  <MetricCard
                    label={`${srcChip} · Equity`}
                    value={fmtUsd(openBook.equity ?? ov.finalEquity)}
                    context={cfg.initialCapital != null ? `capital ${fmtUsd(cfg.initialCapital)}` : capitalBasisLabel(cfg.capitalBasis)}
                  />
                  <MetricCard label={`${srcChip} · Open positions`} value={openBook.openCount == null ? "—" : String(openBook.openCount)} />
                  <MetricCard label={`${srcChip} · Exposure`} value={openBook.exposure == null ? "—" : fmtPct(openBook.exposure)} context="of equity" />
                  <MetricCard label={`${srcChip} · Fees (closed)`} value={fmtMoney(ov.fees)} />
                  <MetricCard label={`${srcChip} · Lose streak`} value={String(ov.streaks?.maxLosingStreak ?? "—")} />
                </div>
              </section>

              {source === "live" ? (
                <section className="card" style={{ marginBottom: 12 }}>
                  <h2>Live starting-capital override</h2>
                  <p className="page-kicker">
                    Used only when this account has no real capital basis (backsolved equity or deposit total) — never
                    applied to paper. Manually entered, always labeled as not exchange-verified.
                    {capitalOverride != null ? ` Currently set to $${capitalOverride.toLocaleString()}.` : " Not set."}
                  </p>
                  <form className="toolbar" onSubmit={saveCapitalOverride}>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      placeholder="e.g. 5000"
                      value={capitalOverrideInput}
                      onChange={(e) => setCapitalOverrideInput(e.target.value)}
                    />
                    <button type="submit" className="primary">
                      Save
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setCapitalOverrideInput("");
                        submitCapitalOverride("");
                      }}
                    >
                      Clear
                    </button>
                  </form>
                  {capitalOverrideMsg ? <p className="page-kicker">{capitalOverrideMsg}</p> : null}
                  {capitalOverrideErr ? <ErrorState>{capitalOverrideErr}</ErrorState> : null}
                </section>
              ) : null}

              <div className="grid2" style={{ marginBottom: 12 }}>
                <section className="card">
                  <h2>{srcChip} · Equity curve</h2>
                  {ov.capitalBasis === "unavailable" ? (
                    <EmptyState>
                      {capitalBasisLabel(ov.capitalBasis)} Set a manual starting-capital override below, or resolve the
                      Ourbit API key's asset-read permission, to see an equity curve.
                    </EmptyState>
                  ) : (
                    <>
                      <EquityCurve
                        curve={
                          curve.length
                            ? curve
                            : [{ equity: ov.finalEquity ?? ov.initialCapital ?? 0, peak: ov.finalEquity ?? ov.initialCapital ?? 0, drawdown: 0 }]
                        }
                      />
                      <p className="page-kicker" style={{ marginTop: 8 }}>
                        Closed-trade mark {fmtUsd(ov.finalEquity)}. Peak is high-water from the existing series. Period
                        buttons filter points only — they do not recompute PnL. {capitalBasisLabel(ov.capitalBasis)}
                      </p>
                    </>
                  )}
                </section>
                <section className="card">
                  <h2>{srcChip} · Drawdown</h2>
                  {ov.capitalBasis === "unavailable" ? (
                    <EmptyState>{capitalBasisLabel(ov.capitalBasis)} Drawdown % requires a real capital basis.</EmptyState>
                  ) : (
                    <>
                      <DrawdownCurve curve={curve} />
                      <div className="qa" style={{ marginTop: 10 }}>
                        <div>
                          <b>Current</b>
                          <span>{fmtPct(ov.drawdown?.currentDrawdown ?? openBook.drawdown)}</span>
                        </div>
                        <div>
                          <b>Maximum</b>
                          <span>{fmtPct(ov.drawdown?.maxDrawdown)}</span>
                        </div>
                        <div>
                          <b>Recovery factor</b>
                          <span>{fmtNum(ov.drawdown?.recoveryFactor)}</span>
                        </div>
                      </div>
                      <p className="page-kicker" style={{ marginTop: 8 }}>
                        {capitalBasisLabel(ov.capitalBasis)}
                      </p>
                    </>
                  )}
                </section>
              </div>

              <div className="grid2">
                <section className="card">
                  <h2>{srcChip} · Alerts</h2>
                  {alerts.length === 0 ? <EmptyState>No active risk warnings.</EmptyState> : null}
                  {alerts.slice(0, 4).map((a) => (
                    <AlertRow
                      key={a.kind}
                      severity={a.severity}
                      title={a.title}
                      explanation={a.explanation}
                      value={a.value}
                      threshold={a.threshold}
                      sampleSize={a.sampleSize}
                      action={a.recommendedAction}
                    />
                  ))}
                </section>
                <section className="card">
                  <h2>{srcChip} · Insights</h2>
                  {insights.length === 0 ? <EmptyState>No insights yet.</EmptyState> : null}
                  {insights.slice(0, 4).map((ins, i) => (
                    <InsightCard
                      key={i}
                      title={ins.title}
                      evidence={ins.evidence}
                      action={ins.suggestedAction}
                      strength={ins.strength}
                      sampleSize={ins.sampleSize}
                    />
                  ))}
                </section>
              </div>
            </>
          ) : null}

          {tab === "alerts" ? (
            <section className="card">
              <h2>{srcChip} · Risk warnings</h2>
              {alerts.length === 0 ? <EmptyState>No active alerts.</EmptyState> : null}
              {alerts.map((a) => (
                <AlertRow
                  key={a.kind}
                  severity={a.severity}
                  title={a.title}
                  explanation={a.explanation}
                  value={a.value}
                  threshold={a.threshold}
                  sampleSize={a.sampleSize}
                  action={a.recommendedAction}
                />
              ))}
            </section>
          ) : null}

          {tab === "pnl" ? (
            <div className="grid2">
              <section className="card">
                <h2>{srcChip} · PnL summary</h2>
                <div className="qa">
                  <div>
                    <b>Gross</b>
                    <span className={signedClass(ov.grossPnl)}>{fmtMoney(ov.grossPnl)}</span>
                  </div>
                  <div>
                    <b>Fees</b>
                    <span>{fmtMoney(ov.fees)}</span>
                  </div>
                  <div>
                    <b>Net</b>
                    <span className={signedClass(ov.netPnl)}>{fmtMoney(ov.netPnl)}</span>
                  </div>
                  <div>
                    <b>Avg win / loss</b>
                    <span>
                      {fmtMoney(ov.averageWin)} / {fmtMoney(ov.averageLoss)}
                    </span>
                  </div>
                  <div>
                    <b>Largest W / L</b>
                    <span>
                      {fmtMoney(ov.largestWin)} / {fmtMoney(ov.largestLoss)}
                    </span>
                  </div>
                </div>
              </section>
              <section className="card">
                <h2>{srcChip} · Long vs short</h2>
                <table>
                  <thead>
                    <tr>
                      <th>Side</th>
                      <th className="num">n</th>
                      <th className="num">Net</th>
                      <th className="num">WR</th>
                      <th className="num">Exp</th>
                    </tr>
                  </thead>
                  <tbody>
                    {byDir.map((r) => (
                      <tr key={r.key} style={{ cursor: "pointer" }} onClick={() => goTrades({ side: r.key })}>
                        <td>{r.key}</td>
                        <td className="num">
                          {r.sampleSize}
                          {r.insufficientSample ? "*" : ""}
                        </td>
                        <td className={`num ${signedClass(r.netPnl)}`}>{fmtMoney(r.netPnl)}</td>
                        <td className="num">{fmtPct(r.winRate)}</td>
                        <td className="num">{fmtMoney(r.expectancy)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="page-kicker">Click a row to filter trades. * below min sample.</p>
              </section>
              <AnalyticBars
                title={`${srcChip} · PnL by symbol`}
                mode="signed"
                items={bySymbol.slice(0, 12).map((b) => ({
                  id: b.key,
                  label: `${b.key} (n=${b.sampleSize})`,
                  value: b.netPnl,
                }))}
                format={(v) => fmtMoney(v)}
                onSelect={(it) => it.id && goTrades({ symbol: it.id })}
              />
            </div>
          ) : null}

          {tab === "rr" ? (
            <>
              <div className="kpis kpis6">
                <MetricCard label={`${srcChip} · Avg planned R:R`} value={fmtNum(rr?.averagePlannedRr as number | null)} />
                <MetricCard label={`${srcChip} · Avg realized R`} value={fmtR(rr?.averageRealizedR as number | null)} />
                <MetricCard label={`${srcChip} · Expectancy R`} value={fmtNum(ov.expectancyR, 3)} />
                <MetricCard label={`${srcChip} · Win rate`} value={fmtPct(ov.winRate)} />
                <MetricCard label={`${srcChip} · Profit factor`} value={fmtNum(ov.profitFactor)} />
                <MetricCard label={`${srcChip} · Min R:R (config)`} value={fmtNum(cfg.minRiskReward)} />
              </div>
            <div className="grid2">
              <section className="card">
                <h2>{srcChip} · Risk / reward detail</h2>
                <div className="qa">
                  <div>
                    <b>Avg planned R:R</b>
                    <span>{fmtNum(rr?.averagePlannedRr as number | null)}</span>
                  </div>
                  <div>
                    <b>Avg realized R</b>
                    <span>{fmtR(rr?.averageRealizedR as number | null)}</span>
                  </div>
                  <div>
                    <b>Avg MFE R</b>
                    <span>{fmtR(rr?.averageMfeR as number | null)}</span>
                  </div>
                  <div>
                    <b>Avg MAE R</b>
                    <span>{fmtR(rr?.averageMaeR as number | null)}</span>
                  </div>
                  <div>
                    <b>Capture efficiency</b>
                    <span>{fmtPct(rr?.averageCaptureEfficiency as number | null)}</span>
                  </div>
                  <div>
                    <b>Cut winners early</b>
                    <span>{String(rr?.cutWinnersEarlyCount ?? "—")}</span>
                  </div>
                  <div>
                    <b>Hold losers (MAE≥1.2R)</b>
                    <span>{String(rr?.holdLosersBeyondRiskCount ?? "—")}</span>
                  </div>
                  <div>
                    <b>Expectancy R</b>
                    <span>{fmtNum(ov.expectancyR, 3)}</span>
                  </div>
                </div>
              </section>
              <AnalyticBars
                title={`${srcChip} · Expectancy by planned R:R bucket`}
                mode="signed"
                items={((rr?.byPlannedRrBucket as { bucket: string; expectancy: number | null; sampleSize: number }[]) || []).map(
                  (b) => ({
                    label: `${b.bucket} (n=${b.sampleSize})`,
                    value: b.expectancy,
                  })
                )}
              />
            </div>
            </>
          ) : null}

          {tab === "behavior" ? (
            <section className="card">
              <h2>{srcChip} · Behavioral analytics</h2>
              <p className="page-kicker">Neutral heuristics — not psychological diagnoses.</p>
              {(behavior?.patterns || []).length === 0 ? <EmptyState>No patterns flagged.</EmptyState> : null}
              {(behavior?.patterns || []).map((p, i) => (
                <AlertRow
                  key={i}
                  severity={p.severity}
                  title={p.title}
                  explanation={p.explanation}
                  sampleSize={p.sampleSize}
                  value={p.count != null ? `count ${p.count}` : undefined}
                />
              ))}
            </section>
          ) : null}

          {tab === "symbols" ? (
            <div className="grid2">
              <section className="card table-scroll">
                <h2>{srcChip} · By symbol</h2>
                <table>
                  <thead>
                    <tr>
                      <th>Symbol</th>
                      <th className="num">n</th>
                      <th className="num">Net</th>
                      <th className="num">WR</th>
                      <th className="num">Exp</th>
                      <th className="num">Avg R</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bySymbol.map((r) => (
                      <tr key={r.key} style={{ cursor: "pointer" }} onClick={() => goTrades({ symbol: r.key })}>
                        <td className="sym">
                          <Link href={`/chart?symbol=${r.key}`} onClick={(e) => e.stopPropagation()}>
                            {r.key}
                          </Link>
                        </td>
                        <td className="num">
                          {r.sampleSize}
                          {r.insufficientSample ? "*" : ""}
                        </td>
                        <td className={`num ${signedClass(r.netPnl)}`}>{fmtMoney(r.netPnl)}</td>
                        <td className="num">{fmtPct(r.winRate)}</td>
                        <td className="num">{fmtMoney(r.expectancy)}</td>
                        <td className="num">{fmtR(r.averageR)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="page-kicker">Click a symbol to filter the trade table.</p>
              </section>
              <section className="card">
                <h2>{srcChip} · By strategy</h2>
                {byStrategy.length === 0 ? <EmptyState>No strategy tags on closed trades.</EmptyState> : null}
                <AnalyticBars
                  mode="signed"
                  items={byStrategy.map((b) => ({ id: b.key, label: `${b.key} (n=${b.sampleSize})`, value: b.netPnl }))}
                  format={(v) => fmtMoney(v)}
                />
              </section>
            </div>
          ) : null}

          {tab === "scorecard" ? (
            <section className="card">
              <h2>
                {srcChip} · Scorecard · {fmtScore(scorecard?.overall)}/100
              </h2>
              <p className="page-kicker">
                Strongest: {scorecard?.strongest} · Weakest: {scorecard?.weakest}. Explainable categories — not an opaque AI score.
              </p>
              <AnalyticBars
                mode="magnitude"
                items={Object.entries(scorecard?.categories || {}).map(([k, v]) => ({
                  label: k,
                  value: v.score,
                  note: v.note,
                }))}
                format={(v) => v.toFixed(0)}
              />
            </section>
          ) : null}

          {tab === "trades" ? (
            <div className="grid2">
              <section className="card table-scroll" style={{ maxHeight: "70vh" }}>
                <h2>Trade explorer · {srcChip}</h2>
                <div className="toolbar">
                  {symbolFilter ? (
                    <button type="button" className="filter-chip-on" onClick={() => setSymbolFilter(null)}>
                      {symbolFilter} ×
                    </button>
                  ) : null}
                  {sideFilter ? (
                    <button type="button" className="filter-chip-on" onClick={() => setSideFilter(null)}>
                      {sideFilter} ×
                    </button>
                  ) : null}
                  {resultFilter ? (
                    <button type="button" className="filter-chip-on" onClick={() => setResultFilter(null)}>
                      {resultFilter} ×
                    </button>
                  ) : null}
                  <button type="button" onClick={() => goTrades({ result: "win" })}>
                    Wins
                  </button>
                  <button type="button" onClick={() => goTrades({ result: "loss" })}>
                    Losses
                  </button>
                  {(symbolFilter || sideFilter || resultFilter) ? (
                    <button
                      type="button"
                      onClick={() => {
                        setSymbolFilter(null);
                        setSideFilter(null);
                        setResultFilter(null);
                      }}
                    >
                      Clear filters
                    </button>
                  ) : null}
                </div>
                {lessonCounts.length ? (
                  <p className="page-kicker">
                    {lessonCounts.map(([tag, count]) => `${count} ${tag}`).join(" · ")}
                  </p>
                ) : null}
                {filteredTrades.length === 0 ? <EmptyState>No trades found for this filter.</EmptyState> : null}
                <table>
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>Symbol</th>
                      <th>Side</th>
                      <th>Result</th>
                      <th className="num">Entry</th>
                      <th className="num">Exit</th>
                      <th className="num">Lev</th>
                      <th className="num">R:R</th>
                      <th className="num">PnL</th>
                      <th className="num">R</th>
                      <th className="num">MFE</th>
                      <th className="num">MAE</th>
                      <th className="num">Dur</th>
                      <th className="num">Q</th>
                      <th>Lesson</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...filteredTrades].reverse().map((t) => (
                      <tr
                        key={t.id}
                        tabIndex={0}
                        style={{ cursor: "pointer" }}
                        onClick={() => setSelected(t)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setSelected(t);
                          }
                        }}
                        className={selected?.id === t.id ? "sess-open" : undefined}
                      >
                        <td>{formatDateTime(t.exitTime ?? t.entryTime)}</td>
                        <td className="sym">{t.symbol}</td>
                        <td>{t.direction}</td>
                        <td>
                          <span className={`chip ${t.win === true ? "up" : t.win === false ? "down" : ""}`}>
                            {t.win === true ? "WIN" : t.win === false ? "LOSS" : "—"}
                          </span>
                        </td>
                        <td className="num">{fmtPrice(t.entryPrice)}</td>
                        <td className="num">{fmtPrice(t.exitPrice)}</td>
                        <td className="num">{fmtLeverage(t.leverage)}</td>
                        <td className="num">{fmtNum(t.plannedRr)}</td>
                        <td className={`num ${signedClass(t.netPnl)}`}>{fmtMoney(t.netPnl)}</td>
                        <td className={`num ${signedClass(t.realizedR)}`}>{fmtR(t.realizedR)}</td>
                        <td className="num">{fmtR(t.maxFavorableR)}</td>
                        <td className="num">{fmtR(t.maxAdverseR)}</td>
                        <td className="num">{fmtDurationSec(t.durationSec)}</td>
                        <td className="num">{fmtScore(t.tradeQualityScore)}</td>
                        <td>
                          {(t.lessons || []).map((l, i) => (
                            <LessonChip key={`${l.tag}_${i}`} tag={l.tag} />
                          ))}
                        </td>
                        <td>
                          {t.symbol ? (
                            <Link
                              href={`/symbol/${t.symbol}?tab=overview${t.id ? `&tradeId=${t.id}` : ""}`}
                              onClick={(e) => e.stopPropagation()}
                            >
                              Chart →
                            </Link>
                          ) : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
              {selected ? <TradeDetail trade={selected} onClose={() => setSelected(null)} /> : (
                <section className="card">
                  <EmptyState>Select a trade for entry, risk, MAE/MFE, and chart link.</EmptyState>
                </section>
              )}
            </div>
          ) : null}

          {tab === "improve" ? (
            <section className="card">
              <h2>{srcChip} · Improvement opportunities</h2>
              {insights.length === 0 ? <EmptyState>No insights yet.</EmptyState> : null}
              {insights.map((ins, i) => (
                <InsightCard
                  key={i}
                  title={ins.title}
                  evidence={ins.evidence}
                  action={ins.suggestedAction}
                  strength={ins.strength}
                  sampleSize={ins.sampleSize}
                />
              ))}
            </section>
          ) : null}

          {tab === "discipline" ? <DisciplineTab /> : null}
        </>
      ) : null}
    </main>
  );
}
