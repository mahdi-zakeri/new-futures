"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { AnalyticBars, FreshnessBadge } from "@/lib/AnalyticBars";

const TFS = ["5m", "15m", "1h", "4h", "24h"];
const SORTS: [string, string][] = [
  ["signalScore", "Score"],
  ["volatilityRatio", "Vol ratio"],
  ["volatilityAcceleration", "Accel"],
  ["directionalEfficiency", "Efficiency"],
  ["volumeRatio", "Volume"],
  ["oiChange", "OI"],
  ["change5m", "5m Δ"],
  ["change15m", "15m Δ"],
  ["change1h", "1h Δ"],
  ["change4h", "4h Δ"],
  ["change24hMtf", "24h Δ"],
];

type Row = {
  rank?: number;
  symbol: string;
  price?: number;
  change5m?: number | null;
  change15m?: number | null;
  change1h?: number | null;
  change4h?: number | null;
  change24h?: number | null;
  change24hMtf?: number | null;
  avgAbs5m?: number | null;
  avgAbs1h?: number | null;
  volatilityRatio?: number | null;
  volatilityAcceleration?: number | null;
  directionalEfficiency?: number | null;
  volumeRatio?: number | null;
  oiChange?: number | null;
  signalScore?: number | null;
  signalState?: string;
  direction?: string;
  dataFreshness?: string;
  coverage?: string;
};

type IngestMeta = {
  klineSymbols?: number;
  boardSymbols?: number;
  boardRows?: number;
  universeSize?: number;
  updatedAt?: number | null;
};

type HeatCell = {
  symbol: string;
  signalScore?: number | null;
  "5m"?: number | null;
  "15m"?: number | null;
  "1h"?: number | null;
  "4h"?: number | null;
  "12h"?: number | null;
  "24h"?: number | null;
};

type Alert = {
  symbol?: string;
  ts?: number;
  score?: number;
  to?: string;
  direction?: string;
  volatilityRatio?: number | null;
  volumeRatio?: number | null;
  oiChange?: number | null;
  entryStatus?: string;
  kind?: string;
};

function pct(v: number | null | undefined, digits = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}
function num(v: number | null | undefined, digits = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return v.toFixed(digits);
}
function cls(v: number | null | undefined) {
  if (v == null) return "";
  return v >= 0 ? "up" : "down";
}
function heatColor(r: number | null | undefined) {
  if (r == null) return "transparent";
  if (r >= 2.5) return "color-mix(in srgb, var(--down) 45%, transparent)";
  if (r >= 1.75) return "color-mix(in srgb, var(--warn) 40%, transparent)";
  if (r >= 1.25) return "color-mix(in srgb, var(--accent) 30%, transparent)";
  return "transparent";
}

export default function VolExpansionPage() {
  const [tf, setTf] = useState("15m");
  const [sort, setSort] = useState("signalScore");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [minScore, setMinScore] = useState("");
  const [minVol, setMinVol] = useState("");
  const [minVolu, setMinVolu] = useState("");
  const [dir, setDir] = useState("");
  const [state, setState] = useState("");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<Row[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [heat, setHeat] = useState<HeatCell[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [rankBy, setRankBy] = useState("signalScore");
  const [freshness, setFreshness] = useState("NO_DATA");
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  const [ingest, setIngest] = useState<IngestMeta | null>(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);
  const [initialLoad, setInitialLoad] = useState(true);

  function load() {
    if (initialLoad) setLoading(true);
    const params = new URLSearchParams({ timeframe: tf, sort, dir: sortDir, limit: "150" });
    if (minScore) params.set("min_score", minScore);
    if (minVol) params.set("min_vol_ratio", minVol);
    if (minVolu) params.set("min_volume_ratio", minVolu);
    if (dir) params.set("direction", dir);
    if (state) params.set("state", state);
    if (q) params.set("q", q);
    Promise.all([
      api<{ items: Row[]; freshness?: string; updatedAt?: number; ingest?: IngestMeta; total?: number }>(
        `/api/v1/trading/vol-expansion?${params}`
      ),
      api<{ items: HeatCell[] }>(`/api/v1/trading/vol-expansion/heatmap?limit=30`),
      api<{ items: Alert[] }>(`/api/v1/trading/vol-expansion/signals?limit=20&min_score=50`),
      api<{ items: Row[] }>(`/api/v1/trading/vol-expansion/rankings?by=${rankBy}&timeframe=${tf}&limit=8`),
    ])
      .then(([scan, hm, al, _rk]) => {
        setRows(scan.items || []);
        setTotal(scan.total ?? scan.ingest?.universeSize ?? null);
        setFreshness(scan.freshness || "STALE");
        setUpdatedAt(scan.updatedAt ? scan.updatedAt * 1000 : null);
        setIngest(scan.ingest || null);
        setHeat(hm.items || []);
        setAlerts(al.items || []);
        setErr("");
        setInitialLoad(false);
      })
      .catch((e) => setErr(e.message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
    const ms = rows.length === 0 && initialLoad ? 3000 : 8000;
    const id = setInterval(load, ms);
    return () => clearInterval(id);
  }, [tf, sort, sortDir, minScore, minVol, minVolu, dir, state, q, rankBy, rows.length, initialLoad]);

  const topRank = useMemo(() => rows.slice(0, 8), [rows]);

  function toggleSort(sortKey: string) {
    if (sort === sortKey) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSort(sortKey);
      setSortDir("desc");
    }
  }

  function SortableTh({ label, sortKey }: { label: string; sortKey: string }) {
    const active = sort === sortKey;
    return (
      <th
        onClick={() => toggleSort(sortKey)}
        style={{ cursor: "pointer", userSelect: "none", whiteSpace: "nowrap" }}
        title={`Sort whole board by ${label} (click again to reverse)`}
      >
        {label}
        {active ? (sortDir === "asc" ? " ▲" : " ▼") : ""}
      </th>
    );
  }

  return (
    <main>
      <h2>Volatility Expansion</h2>
      <p style={{ color: "var(--muted)" }}>
        Early detection of abnormal volatility regimes on Ourbit futures. Distinguishes high vol vs expansion vs
        directional vs exhaustion. Not a generic gainer board. Not a BUY/SELL signal.
      </p>
      <div className="toolbar">
        <FreshnessBadge freshness={freshness} lastUpdate={updatedAt} />
        {loading ? <span className="chip">Refreshing…</span> : null}
        {ingest ? (
          <span className="chip">
            Klines {ingest.klineSymbols ?? 0} · Board {ingest.boardSymbols ?? 0}
            {rows.length === 0 && (ingest.klineSymbols ?? 0) > 0 ? " · scoring…" : ""}
          </span>
        ) : null}
        {total != null ? (
          <span className="chip" title="Full live universe scanned before the display limit truncated it">
            Showing {rows.length} of {total}
          </span>
        ) : null}
      </div>
      <div className="toolbar">
        {TFS.map((x) => (
          <button key={x} type="button" className={x === tf ? "primary" : ""} onClick={() => setTf(x)}>
            {x}
          </button>
        ))}
      </div>
      <div className="toolbar">
        <input placeholder="Symbol" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 100 }} />
        <input placeholder="Min score" value={minScore} onChange={(e) => setMinScore(e.target.value)} style={{ width: 90 }} />
        <input placeholder="Min vol×" value={minVol} onChange={(e) => setMinVol(e.target.value)} style={{ width: 80 }} />
        <input placeholder="Min volu×" value={minVolu} onChange={(e) => setMinVolu(e.target.value)} style={{ width: 90 }} />
        <select value={dir} onChange={(e) => setDir(e.target.value)}>
          <option value="">Any direction</option>
          <option value="LONG_BIAS">Long bias</option>
          <option value="SHORT_BIAS">Short bias</option>
          <option value="NOISE">Noise</option>
          <option value="NEUTRAL">Neutral</option>
        </select>
        <select value={state} onChange={(e) => setState(e.target.value)}>
          <option value="">Any state</option>
          <option value="EARLY_EXPANSION">Early</option>
          <option value="CONFIRMED_EXPANSION">Confirmed</option>
          <option value="EXTREME">Extreme</option>
          <option value="EXHAUSTION">Exhaustion</option>
          <option value="NORMALIZATION">Normalization</option>
          <option value="NORMAL">Normal</option>
        </select>
      </div>
      {err ? <p className="err">{err}</p> : null}

      <div className="grid2" style={{ marginBottom: "var(--space-16)" }}>
        <section className="card">
          <h3>Top expansion</h3>
          <ol style={{ margin: 0, paddingLeft: 18 }}>
            {topRank.map((r) => (
              <li key={r.symbol} style={{ marginBottom: 6 }}>
                <Link href={`/vol-expansion/${r.symbol}`}>{r.symbol}</Link>{" "}
                <span style={{ color: "var(--muted)" }}>
                  {num(r.signalScore, 0)} · {r.signalState} · {num(r.volatilityRatio)}×
                </span>
              </li>
            ))}
          </ol>
          <div className="toolbar" style={{ marginTop: 8 }}>
            {SORTS.map(([id, label]) => (
              <button key={id} type="button" className={id === rankBy ? "primary" : ""} onClick={() => setRankBy(id)}>
                rank:{label}
              </button>
            ))}
          </div>
        </section>
        <section className="card">
          <h3>Signal alerts</h3>
          <ul style={{ listStyle: "none", padding: 0, margin: 0, maxHeight: 220, overflow: "auto" }}>
            {alerts.length === 0 ? <li style={{ color: "var(--muted)" }}>No expansion alerts yet</li> : null}
            {alerts.map((a, i) => (
              <li key={`${a.symbol}-${a.ts}-${i}`} style={{ borderBottom: "1px solid var(--line)", padding: "8px 0" }}>
                <Link href={`/vol-expansion/${a.symbol}`}>
                  <b>{a.symbol}</b>
                </Link>{" "}
                <span className="chip">{a.to}</span>{" "}
                <span className="chip">{a.direction}</span>
                <div style={{ color: "var(--muted)", fontSize: 12 }}>
                  Score {num(a.score, 0)} · Vol {num(a.volatilityRatio)}× · Volume {num(a.volumeRatio)}× · OI{" "}
                  {pct(a.oiChange)} · Entry {a.entryStatus || "NONE"}
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="card" style={{ marginBottom: "var(--space-16)", overflowX: "auto" }}>
        <h3>Volatility ratio heatmap</h3>
        <table>
          <thead>
            <tr>
              <th>Symbol</th>
              {["5m", "15m", "1h", "4h", "12h", "24h"].map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {heat.map((h) => (
              <tr key={h.symbol}>
                <td>
                  <Link className="sym" href={`/vol-expansion/${h.symbol}`}>
                    {h.symbol}
                  </Link>
                </td>
                {(["5m", "15m", "1h", "4h", "12h", "24h"] as const).map((c) => (
                  <td key={c} style={{ background: heatColor(h[c]), textAlign: "right" }}>
                    {h[c] == null ? "—" : `${Number(h[c]).toFixed(1)}×`}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <p style={{ color: "var(--muted)", fontSize: 12 }}>12h cells use derived Min60 windows when Hour12 is not ingested.</p>
      </section>

      <section className="card" style={{ overflowX: "auto", maxHeight: "70vh" }}>
        <h3>Market scanner</h3>
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Symbol</th>
              <SortableTh label="Price" sortKey="price" />
              <SortableTh label="5m" sortKey="change5m" />
              <SortableTh label="15m" sortKey="change15m" />
              <SortableTh label="1h" sortKey="change1h" />
              <SortableTh label="4h" sortKey="change4h" />
              <SortableTh label="24h" sortKey="change24h" />
              <SortableTh label="5m |Δ|" sortKey="avgAbs5m" />
              <SortableTh label="1h |Δ|" sortKey="avgAbs1h" />
              <SortableTh label="Vol×" sortKey="volatilityRatio" />
              <SortableTh label="Accel" sortKey="volatilityAcceleration" />
              <SortableTh label="Eff" sortKey="directionalEfficiency" />
              <SortableTh label="Volu×" sortKey="volumeRatio" />
              <SortableTh label="OI" sortKey="oiChange" />
              <SortableTh label="Score" sortKey="signalScore" />
              <th>State</th>
              <th>Dir</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.symbol}>
                <td>{r.rank}</td>
                <td>
                  <Link className="sym" href={`/vol-expansion/${r.symbol}`}>
                    {r.symbol}
                  </Link>
                </td>
                <td>{num(r.price, 4)}</td>
                <td className={cls(r.change5m)}>{pct(r.change5m)}</td>
                <td className={cls(r.change15m)}>{pct(r.change15m)}</td>
                <td className={cls(r.change1h)}>{pct(r.change1h)}</td>
                <td className={cls(r.change4h)}>{pct(r.change4h)}</td>
                <td className={cls(r.change24h ?? r.change24hMtf)}>{pct(r.change24h ?? r.change24hMtf)}</td>
                <td>{pct(r.avgAbs5m)}</td>
                <td>{pct(r.avgAbs1h)}</td>
                <td>{num(r.volatilityRatio)}×</td>
                <td>{num(r.volatilityAcceleration, 4)}</td>
                <td>{pct(r.directionalEfficiency, 0)}</td>
                <td>{num(r.volumeRatio)}×</td>
                <td className={cls(r.oiChange)}>{pct(r.oiChange)}</td>
                <td>
                  <b>{num(r.signalScore, 0)}</b>
                </td>
                <td>
                  <span className="chip">{r.signalState}</span>
                </td>
                <td>{r.direction}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && !loading ? (
          <p style={{ color: "var(--muted)" }}>
            {ingest && (ingest.klineSymbols ?? 0) > 0
              ? `Scoring ${ingest.boardSymbols ?? 0}/${ingest.klineSymbols ?? 0} symbols — rows appear as Min15 klines land (usually 1–3 min).`
              : "Waiting for kline ingest — tickers load first, then candles stream in from the worker."}
          </p>
        ) : null}
      </section>

      {topRank.length > 0 ? (
        <div style={{ marginTop: "var(--space-16)" }}>
          <AnalyticBars
            title="Top signal scores"
            mode="magnitude"
            items={topRank.map((r) => ({ label: r.symbol.replace("_USDT", ""), value: r.signalScore ?? null }))}
            format={(v) => v.toFixed(0)}
          />
        </div>
      ) : null}
    </main>
  );
}
