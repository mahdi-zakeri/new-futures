"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { TZ_LABEL, formatClock, formatDateTime } from "@/lib/time";

type Window = {
  name: string;
  tz?: string;
  localStart?: string;
  localEnd?: string;
  localNow?: string;
  open?: boolean;
  remainingSeconds?: number;
  untilStartSeconds?: number;
  signals?: number;
  activeSignals?: number;
  active?: boolean;
  avgConfidence?: number;
  avgVolatility?: number;
  avgVolume?: number;
  breakouts?: number;
  avgChange?: number;
};

type Overlap = Window & {
  legs?: string[];
  utcStart?: string | null;
  utcEnd?: string | null;
};

type Dash = {
  nowUtc: string;
  active: string[];
  overlap: string | null;
  next: string;
  countdownSeconds: number;
  overlapLive: boolean;
  primaryOverlap: Overlap | null;
  windows: Window[];
  overlaps: Overlap[];
  live: { avgVolatility: number; avgVolume: number; avgMomentum: number; breakouts: number; avgChange: number; symbols: number };
  universe: number;
  scored: number;
  compare: Record<string, { signals: number; activeSignals: number; avgConfidence: number; longPct: number }>;
  timeline: { hourUtc: number; sessions: string[]; overlap: string | null; signalCount: number }[];
  heatmapSignals: Record<string, Record<string, number>>;
  heatmapBacktests: Record<string, Record<string, number>>;
  heatmapSessions: string[];
  topSymbols: { symbol: string; last: number; change24h: number; tags: string[]; scores?: { overall?: number; opportunity?: number; volatility?: number } }[];
  overlapSignals: { id: string; symbol: string; direction: string; strategy: string; status: string; confidenceScore: number; sessions: string[] }[];
};

function fmtDur(sec?: number) {
  const s = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

function heatBg(v: number, max: number) {
  // Was a hardcoded, non-tokenized rgba(62,224,197,...) — the same teal family as
  // --color-chart-up but disconnected from it. Now reads the real token so a future
  // palette change (see docs/product/design/decisions/002-chart-data-viz-color.md)
  // updates this automatically instead of drifting again.
  if (!max) return "transparent";
  const t = Math.min(1, v / max);
  const chartUp = typeof document !== "undefined"
    ? getComputedStyle(document.documentElement).getPropertyValue("--color-chart-up").trim() || "#5fbdb0"
    : "#5fbdb0";
  const hex = chartUp.replace("#", "");
  const n = parseInt(hex.length === 3 ? hex.split("").map((c) => c + c).join("") : hex, 16);
  const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
  return `rgba(${r}, ${g}, ${b}, ${0.08 + t * 0.55})`;
}

export default function SessionsPage() {
  const [d, setD] = useState<Dash | null>(null);
  const [metric, setMetric] = useState("count");
  const [err, setErr] = useState("");
  useEffect(() => {
    const load = () =>
      api<Dash>(`/api/v1/trading/sessions/dashboard?metric=${metric}`)
        .then((r) => {
          setD(r);
          setErr("");
        })
        .catch((e) => setErr(e.message));
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, [metric]);

  const ov = d?.primaryOverlap;
  const sessions = d?.heatmapSessions || ["ASIA", "LONDON", "NEW_YORK", "ASIA_LONDON", "LONDON_NEW_YORK"];
  const heat = Object.keys(d?.heatmapBacktests || {}).length ? d?.heatmapBacktests : d?.heatmapSignals;
  const heatMax = Math.max(0.0001, ...Object.values(heat || {}).flatMap((row) => Object.values(row)));
  const liveOverlap = d?.overlapLive;

  return (
    <main>
      <section className={`banner ${liveOverlap ? "" : "off"}`}>
        {liveOverlap ? (
          <p>
            <b>Overlap live</b> · {d?.overlap} · remaining {fmtDur(ov?.remainingSeconds)} · {TZ_LABEL}{" "}
            {formatClock(ov?.utcStart)}–{formatClock(ov?.utcEnd)}
          </p>
        ) : (
          <p>
            <b>No overlap now</b> · next {ov?.name || "LONDON_NEW_YORK"} in {fmtDur(ov?.untilStartSeconds)} · next cash session{" "}
            {d?.next} in {fmtDur(d?.countdownSeconds)}
          </p>
        )}
        <p style={{ color: "var(--muted)", fontSize: 12, margin: "6px 0 0" }}>
          Now {formatDateTime(d?.nowUtc)} · IANA zones with DST · Asia/Tokyo 09–18 · Europe/London 08–16:30 · America/New_York 09:30–16:00
        </p>
      </section>

      {err ? <p className="err">{err}</p> : null}

      <div className="kpis kpis6">
        <div className="kpi">
          <span>Active</span>
          <strong>{(d?.active || []).filter((x) => !x.includes("_")).join("+") || "—"}</strong>
        </div>
        <div className="kpi">
          <span>Overlap</span>
          <strong>{d?.overlap || "off"}</strong>
        </div>
        <div className="kpi">
          <span>Universe</span>
          <strong>{d?.scored ?? 0}</strong>
        </div>
        <div className="kpi">
          <span>Volatility</span>
          <strong>{d?.live?.avgVolatility?.toFixed?.(0) ?? "—"}</strong>
        </div>
        <div className="kpi">
          <span>Breakouts</span>
          <strong>{d?.live?.breakouts ?? 0}</strong>
        </div>
        <div className="kpi">
          <span>Avg change</span>
          <strong>{d?.live?.avgChange?.toFixed?.(2) ?? "—"}%</strong>
        </div>
      </div>

      <div className="grid4" style={{ marginBottom: "var(--space-16)" }}>
        {(d?.windows || []).map((w) => (
          <section key={w.name} className={`card ${w.open ? "sess-open" : ""}`}>
            <h2>
              {w.name} {w.open ? "open" : "closed"}
            </h2>
            <p>
              {w.tz} {w.localNow} · {w.localStart}–{w.localEnd}
            </p>
            <p style={{ color: "var(--muted)", fontSize: 12 }}>
              {w.open ? `closes in ${fmtDur(w.remainingSeconds)}` : `opens in ${fmtDur(w.untilStartSeconds)}`}
            </p>
            <div className="qa">
              <div>
                <b>Signals</b>
                <span>{w.signals ?? 0}</span>
              </div>
              <div>
                <b>Active</b>
                <span>{w.activeSignals ?? 0}</span>
              </div>
              <div>
                <b>Confidence</b>
                <span>{w.avgConfidence ?? 0}</span>
              </div>
            </div>
          </section>
        ))}
      </div>

      <div className="grid2" style={{ marginBottom: "var(--space-16)" }}>
        {(d?.overlaps || []).map((o) => (
          <section key={o.name} className={`card ${o.active ? "sess-open" : ""}`}>
            <h2>
              {o.name?.replaceAll("_", " + ")} {o.active ? "LIVE" : "scheduled"}
            </h2>
            <p>
              {(o.legs || []).join(" ∩ ")} · {TZ_LABEL} {formatClock(o.utcStart)}–{formatClock(o.utcEnd)}
            </p>
            <p style={{ color: "var(--muted)", fontSize: 12 }}>
              {o.active ? `remaining ${fmtDur(o.remainingSeconds)}` : `starts in ${fmtDur(o.untilStartSeconds)}`}
            </p>
            <div className="qa">
              <div>
                <b>Signals in overlap</b>
                <span>{o.signals ?? 0}</span>
              </div>
              <div>
                <b>Vol / volume scores</b>
                <span>
                  {o.avgVolatility ?? "—"} / {o.avgVolume ?? "—"}
                </span>
              </div>
              <div>
                <b>Breakouts (live tape)</b>
                <span>{o.breakouts ?? "—"}</span>
              </div>
            </div>
          </section>
        ))}
      </div>

      <section className="card" style={{ marginBottom: "var(--space-16)" }}>
        <h2>{TZ_LABEL} hour occupancy (today) · bar height = signal count</h2>
        <div className="tl">
          {(d?.timeline || []).map((h) => (
            <i
              key={h.hourUtc}
              className={h.overlap ? "ov" : h.sessions.length ? "on" : ""}
              title={`${formatClock(Date.UTC(2000, 0, 1, h.hourUtc))} ${TZ_LABEL} ${(h.sessions || []).join(", ") || "closed"} · ${h.signalCount} signals`}
              style={{ opacity: 0.35 + Math.min(1, (h.signalCount || 0) / 8) * 0.65 }}
            />
          ))}
        </div>
        <p style={{ color: "var(--muted)", fontSize: 11, marginTop: 8 }}>Teal = cash session · gold = overlap. Hover a bar for detail.</p>
      </section>

      <div className="grid2" style={{ marginBottom: "var(--space-16)" }}>
        <section className="card">
          <h2>Overlap vs solo (rule signals)</h2>
          <table>
            <thead>
              <tr>
                <th>Bucket</th>
                <th>Signals</th>
                <th>Active</th>
                <th>Conf</th>
                <th>Long %</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(d?.compare || {}).map(([k, v]) => (
                <tr key={k}>
                  <td>{k.replaceAll("_", " ")}</td>
                  <td>{v.signals}</td>
                  <td>{v.activeSignals}</td>
                  <td>{v.avgConfidence}</td>
                  <td>{v.longPct}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card">
          <h2>Strategy × session</h2>
          <div className="toolbar">
            {["count", "confidence", "active", "net", "winRate"].map((m) => (
              <button key={m} className={m === metric ? "primary" : ""} onClick={() => setMetric(m)}>
                {m}
              </button>
            ))}
          </div>
          <table>
            <thead>
              <tr>
                <th>Strategy</th>
                {sessions.map((x) => (
                  <th key={x}>{x.replace("LONDON_NEW_YORK", "LN+NY").replace("ASIA_LONDON", "AS+LN")}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(heat || {}).map(([id, row]) => (
                <tr key={id}>
                  <td>{id}</td>
                  {sessions.map((sess) => (
                    <td key={sess} className="heat-cell" style={{ background: heatBg(row[sess] || 0, heatMax) }}>
                      {(row[sess] || 0).toFixed(metric === "count" || metric === "active" || metric === "net" ? 0 : 2)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {!Object.keys(heat || {}).length ? <p style={{ color: "var(--muted)" }}>Waiting for worker evaluations.</p> : null}
        </section>
      </div>

      <div className="grid2">
        <section className="card">
          <h2>Tape during current session</h2>
          <table>
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Last</th>
                <th>24h</th>
                <th>Vol</th>
                <th>Tags</th>
              </tr>
            </thead>
            <tbody>
              {(d?.topSymbols || []).map((r) => (
                <tr key={r.symbol}>
                  <td className="sym">
                    <Link href={`/symbol/${r.symbol}`}>{r.symbol}</Link>
                  </td>
                  <td>{r.last}</td>
                  <td className={(r.change24h || 0) >= 0 ? "up" : "down"}>{((r.change24h || 0) * 100).toFixed(2)}%</td>
                  <td>{r.scores?.volatility?.toFixed?.(0)}</td>
                  <td>
                    {(r.tags || []).slice(0, 2).map((t) => (
                      <span key={t} className="chip">
                        {t}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card">
          <h2>Signals tagged overlap</h2>
          <table>
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Dir</th>
                <th>Strategy</th>
                <th>Conf</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {(d?.overlapSignals || []).map((s) => (
                <tr key={s.id}>
                  <td className="sym">
                    <Link href={`/signals/${s.id}`}>{s.symbol}</Link>
                  </td>
                  <td className={s.direction === "LONG" ? "up" : "down"}>{s.direction}</td>
                  <td>{s.strategy}</td>
                  <td>{s.confidenceScore}</td>
                  <td>{s.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!d?.overlapSignals?.length ? <p style={{ color: "var(--muted)" }}>No overlap-tagged signals in the current eval window.</p> : null}
        </section>
      </div>
    </main>
  );
}
