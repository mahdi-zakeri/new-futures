"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { FreshnessBadge } from "@/lib/AnalyticBars";

const TFS = ["5m", "15m", "1h", "4h", "24h"];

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
  atrPercentage?: number | null;
  oiChange?: number | null;
  keyMaTest?: { period: number; type: string; role: string; distance_atr: number; test_bars: number } | null;
  keyMaTestAtr?: number | null;
  compressionWarning?: boolean | null;
  compressionRatio?: number | null;
  signalScore?: number | null;
  signalState?: string;
  direction?: string;
  dataFreshness?: string;
  coverage?: string;
  activityScore?: number | null;
  activityState?: string;
  activityDirection?: string;
  activityCategory?: string;
  activityAcceleration?: boolean;
  activityBreakout?: boolean;
  pattern?: string | null;
  capitalFlowScore?: number | null;
  flowConfidence?: number | null;
  flowState?: string;
  flowBias?: string;
  flowLeveragePressure?: string;
  flowDataQuality?: string;
  flowChaseRisk?: boolean;
  hasVolExpansion?: boolean;
  hasActivity?: boolean;
  hasFlow?: boolean;
};

const SORTS: [string, string][] = [
  ["signalScore", "Vol-Exp score"],
  ["activityScore", "Activity score"],
  ["capitalFlowScore", "Flow score"],
  ["volatilityRatio", "Vol ratio"],
  ["volumeRatio", "Volume"],
  ["oiChange", "OI"],
  ["keyMaTestAtr", "MA test"],
  ["compressionRatio", "Compression"],
];

function pct(v: number | null | undefined, digits = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}
function pctPoints(v: number | null | undefined, digits = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${v.toFixed(digits)}%`;
}
function num(v: number | null | undefined, digits = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return v.toFixed(digits);
}
function cls(v: number | null | undefined) {
  if (v == null) return "";
  return v >= 0 ? "up" : "down";
}

const GROUP_BORDER = { borderLeft: "2px solid var(--line)" } as const;

function MarketBoardInner() {
  const router = useRouter();
  const search = useSearchParams();

  const tf = search.get("tf") || "15m";
  const sort = search.get("sort") || "signalScore";
  const sortDir = (search.get("dir") === "asc" ? "asc" : "desc") as "asc" | "desc";
  const q = search.get("q") || "";
  const minScore = search.get("minScore") || "";
  const minVolRatio = search.get("minVolRatio") || "";
  const minVolumeRatio = search.get("minVolumeRatio") || "";
  const minOiChange = search.get("minOiChange") || "";
  const direction = search.get("direction") || "";
  const state = search.get("state") || "";

  const [rows, setRows] = useState<Row[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [freshness, setFreshness] = useState("NO_DATA");
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);
  const [initialLoad, setInitialLoad] = useState(true);
  const [appliedSort, setAppliedSort] = useState(sort);
  const [appliedSortDir, setAppliedSortDir] = useState<"asc" | "desc">(sortDir);

  function setParam(key: string, value: string) {
    const params = new URLSearchParams(search.toString());
    if (value) params.set(key, value);
    else params.delete(key);
    router.replace(`/market?${params.toString()}`, { scroll: false });
  }

  function load() {
    if (initialLoad) setLoading(true);
    const params = new URLSearchParams({ timeframe: tf, sort, dir: sortDir, limit: "150" });
    if (minScore) params.set("min_score", minScore);
    if (minVolRatio) params.set("min_vol_ratio", minVolRatio);
    if (minVolumeRatio) params.set("min_volume_ratio", minVolumeRatio);
    if (minOiChange) params.set("min_oi_change", minOiChange);
    if (direction) params.set("direction", direction);
    if (state) params.set("state", state);
    if (q) params.set("q", q);
    api<{ items: Row[]; total?: number; updatedAt?: number }>(`/api/v1/trading/market?${params}`)
      .then((r) => {
        setRows(r.items || []);
        setTotal(r.total ?? null);
        setUpdatedAt(r.updatedAt ? r.updatedAt * 1000 : null);
        setFreshness(r.items?.[0]?.dataFreshness || (r.items?.length ? "STALE" : "NO_DATA"));
        setAppliedSort(sort);
        setAppliedSortDir(sortDir);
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
  }, [tf, sort, sortDir, minScore, minVolRatio, minVolumeRatio, minOiChange, direction, state, q, rows.length, initialLoad]);

  function toggleSort(sortKey: string) {
    if (sort === sortKey) {
      setParam("dir", sortDir === "desc" ? "asc" : "desc");
    } else {
      const params = new URLSearchParams(search.toString());
      params.set("sort", sortKey);
      params.set("dir", "desc");
      router.replace(`/market?${params.toString()}`, { scroll: false });
    }
  }

  function SortableTh({ label, sortKey, groupStart }: { label: string; sortKey: string; groupStart?: boolean }) {
    const sortPending = sort !== appliedSort || sortDir !== appliedSortDir;
    const pendingHere = sortPending && sort === sortKey;
    const appliedHere = appliedSort === sortKey;
    return (
      <th
        onClick={() => {
          if (sortPending) return;
          toggleSort(sortKey);
        }}
        aria-sort={appliedHere ? (appliedSortDir === "asc" ? "ascending" : "descending") : "none"}
        aria-busy={pendingHere || undefined}
        aria-disabled={sortPending || undefined}
        style={{
          cursor: sortPending ? "default" : "pointer",
          userSelect: "none",
          whiteSpace: "nowrap",
          ...(groupStart ? GROUP_BORDER : {}),
        }}
        title={
          pendingHere
            ? `Sorting by ${label} — table still shows the previous order`
            : sortPending
              ? "Wait for the current sort to land before changing columns"
              : `Sort whole board by ${label} (click again to reverse)`
        }
      >
        {label}
        {appliedHere ? (appliedSortDir === "asc" ? " ▲" : " ▼") : null}
        {pendingHere ? <span style={{ color: "var(--muted)", fontWeight: "var(--weight-body)" }}> …</span> : null}
      </th>
    );
  }

  return (
    <main>
      <h2>Market</h2>
      <p style={{ color: "var(--muted)" }}>
        Unified board — Activity (تحرک), Vol-Expansion (volatility regime), and Flow (positioning hypotheses) side by
        side, one row per symbol. Three different lenses on the same feature snapshot, not three separate signals.
        Not a BUY/SELL.
      </p>
      <div className="toolbar">
        <FreshnessBadge freshness={freshness} lastUpdate={updatedAt} />
        {loading ? <span className="chip">Refreshing…</span> : null}
        {total != null ? (
          <span className="chip" title="Full live universe scanned before the display limit truncated it">
            Showing {rows.length} of {total}
          </span>
        ) : null}
      </div>
      <div className="toolbar">
        {TFS.map((x) => (
          <button key={x} type="button" className={x === tf ? "primary" : ""} onClick={() => setParam("tf", x)}>
            {x}
          </button>
        ))}
      </div>
      <div className="toolbar">
        <input placeholder="Symbol" defaultValue={q} onBlur={(e) => setParam("q", e.target.value)} style={{ width: 100 }} />
        <input
          placeholder="Min Vol-Exp score"
          defaultValue={minScore}
          onBlur={(e) => setParam("minScore", e.target.value)}
          style={{ width: 130 }}
        />
        <input
          placeholder="Min Vol ratio"
          defaultValue={minVolRatio}
          onBlur={(e) => setParam("minVolRatio", e.target.value)}
          title="Minimum volatilityRatio (Vol-Expansion vol× vs 7d baseline)"
          style={{ width: 110 }}
        />
        <input
          placeholder="Min Volume ratio"
          defaultValue={minVolumeRatio}
          onBlur={(e) => setParam("minVolumeRatio", e.target.value)}
          title="Minimum volumeRatio (USDT relative volume)"
          style={{ width: 130 }}
        />
        <input
          placeholder="Min |OI change|"
          defaultValue={minOiChange}
          onBlur={(e) => setParam("minOiChange", e.target.value)}
          title="Minimum absolute oiChange (long or short OI move)"
          style={{ width: 120 }}
        />
        <select value={direction} onChange={(e) => setParam("direction", e.target.value)}>
          <option value="">Any direction</option>
          <option value="LONG_BIAS">Long bias</option>
          <option value="SHORT_BIAS">Short bias</option>
          <option value="NOISE">Noise</option>
          <option value="NEUTRAL">Neutral</option>
        </select>
        <select value={state} onChange={(e) => setParam("state", e.target.value)}>
          <option value="">Any state</option>
          <option value="EARLY_EXPANSION">Early</option>
          <option value="CONFIRMED_EXPANSION">Confirmed</option>
          <option value="EXTREME">Extreme</option>
          <option value="EXHAUSTION">Exhaustion</option>
          <option value="NORMALIZATION">Normalization</option>
          <option value="NORMAL">Normal</option>
        </select>
      </div>
      <div className="toolbar" style={{ marginTop: 4 }}>
        {SORTS.map(([id, label]) => (
          <button key={id} type="button" className={id === sort ? "primary" : ""} onClick={() => toggleSort(id)}>
            sort:{label}
          </button>
        ))}
      </div>
      {err ? <p className="err">{err}</p> : null}

      <section className="card" style={{ overflowX: "auto", maxHeight: "75vh", marginTop: "var(--space-16)" }}>
        <table>
          <thead>
            <tr>
              <th colSpan={2} />
              <th colSpan={7} style={GROUP_BORDER}>
                Activity
              </th>
              <th colSpan={18} style={GROUP_BORDER}>
                Vol-Expansion
              </th>
              <th colSpan={7} style={GROUP_BORDER}>
                Flow
              </th>
            </tr>
            <tr>
              <th>#</th>
              <th>Symbol</th>
              <SortableTh label="Score" sortKey="activityScore" groupStart />
              <th>State</th>
              <th>Dir</th>
              <th>Category</th>
              <th>Accel</th>
              <th>Breakout</th>
              <th>Pattern</th>
              <SortableTh label="Price" sortKey="price" groupStart />
              <SortableTh label="5m" sortKey="change5m" />
              <SortableTh label="15m" sortKey="change15m" />
              <SortableTh label="1h" sortKey="change1h" />
              <SortableTh label="4h" sortKey="change4h" />
              <SortableTh label="24h" sortKey="change24h" />
              <SortableTh label="5m |Δ|" sortKey="avgAbs5m" />
              <SortableTh label="1h |Δ|" sortKey="avgAbs1h" />
              <SortableTh label="Vol×" sortKey="volatilityRatio" />
              <SortableTh label="ATR" sortKey="atrPercentage" />
              <SortableTh label="Accel" sortKey="volatilityAcceleration" />
              <SortableTh label="Eff" sortKey="directionalEfficiency" />
              <SortableTh label="Volu×" sortKey="volumeRatio" />
              <SortableTh label="OI" sortKey="oiChange" />
              <SortableTh label="MA test" sortKey="keyMaTestAtr" />
              <SortableTh label="Compress" sortKey="compressionRatio" />
              <SortableTh label="Score" sortKey="signalScore" />
              <th>State</th>
              <th>Dir</th>
              <SortableTh label="Score" sortKey="capitalFlowScore" groupStart />
              <th>Conf</th>
              <th>State</th>
              <th>Bias</th>
              <th>Leverage</th>
              <th>Quality</th>
              <th>Chase</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.symbol}>
                <td>{r.rank}</td>
                <td>
                  <Link className="sym" href={`/symbol/${r.symbol}`}>
                    {r.symbol}
                  </Link>
                </td>
                <td style={GROUP_BORDER}>{r.hasActivity ? num(r.activityScore, 0) : "—"}</td>
                <td>{r.activityState || "—"}</td>
                <td className={r.activityDirection === "BULLISH" ? "up" : r.activityDirection === "BEARISH" ? "down" : ""}>
                  {r.activityDirection || "—"}
                </td>
                <td>{r.activityCategory || "—"}</td>
                <td>{r.activityAcceleration ? "yes" : r.hasActivity ? "no" : "—"}</td>
                <td>{r.activityBreakout ? "yes" : r.hasActivity ? "no" : "—"}</td>
                <td>{r.pattern || "—"}</td>
                <td style={GROUP_BORDER}>{num(r.price, 4)}</td>
                <td className={cls(r.change5m)}>{pct(r.change5m)}</td>
                <td className={cls(r.change15m)}>{pct(r.change15m)}</td>
                <td className={cls(r.change1h)}>{pct(r.change1h)}</td>
                <td className={cls(r.change4h)}>{pct(r.change4h)}</td>
                <td className={cls(r.change24h ?? r.change24hMtf)}>{pct(r.change24h ?? r.change24hMtf)}</td>
                <td>{pct(r.avgAbs5m)}</td>
                <td>{pct(r.avgAbs1h)}</td>
                <td>{num(r.volatilityRatio)}×</td>
                <td title="14-period ATR as % of price">{pctPoints(r.atrPercentage)}</td>
                <td>{num(r.volatilityAcceleration, 4)}</td>
                <td>{pct(r.directionalEfficiency, 0)}</td>
                <td>{num(r.volumeRatio)}×</td>
                <td className={cls(r.oiChange)}>{pct(r.oiChange)}</td>
                <td title={r.keyMaTest ? `${r.keyMaTest.test_bars} of last bars within threshold` : "Not testing any key MA"}>
                  {r.keyMaTest ? (
                    <span className="chip">
                      {r.keyMaTest.role === "RESISTANCE_TEST" ? "R" : "S"}:{r.keyMaTest.type}
                      {r.keyMaTest.period} {num(r.keyMaTest.distance_atr, 2)}
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
                <td title={r.compressionRatio != null ? `Recent-half range is ${(r.compressionRatio * 100).toFixed(0)}% of the older-half range` : "Not enough 1h bars yet"}>
                  {r.compressionWarning ? <span className="chip warn">Compressing</span> : "—"}
                </td>
                <td>
                  <b>{num(r.signalScore, 0)}</b>
                </td>
                <td>{r.signalState ? <span className="chip">{r.signalState}</span> : "—"}</td>
                <td>{r.direction || "—"}</td>
                <td style={GROUP_BORDER}>{r.hasFlow ? num(r.capitalFlowScore, 0) : "—"}</td>
                <td>{r.hasFlow ? num(r.flowConfidence, 0) : "—"}</td>
                <td>{r.flowState || "—"}</td>
                <td>{r.flowBias || "—"}</td>
                <td>{r.flowLeveragePressure || "—"}</td>
                <td>{r.flowDataQuality || "—"}</td>
                <td className={r.flowChaseRisk ? "down" : undefined}>{r.hasFlow ? (r.flowChaseRisk ? "yes" : "no") : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && !loading ? (
          <p style={{ color: "var(--muted)" }}>No rows yet — waiting for the worker to score the market.</p>
        ) : null}
      </section>
    </main>
  );
}

export default function MarketPage() {
  return (
    <Suspense fallback={<p>Loading market…</p>}>
      <MarketBoardInner />
    </Suspense>
  );
}
