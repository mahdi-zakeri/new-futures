"use client";

import { useEffect, useMemo, useState, type CSSProperties } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

const TFS = ["1m", "5m", "15m", "30m", "1h", "4h", "1d"];
const BOARDS = [
  ["activity", "Activity"],
  ["price_movement", "Price"],
  ["volatility", "Volatility"],
  ["volume_anomaly", "Volume"],
  ["momentum", "Momentum"],
  ["oi_activity", "OI"],
];

const HEATMAP_TFS = ["5m", "15m", "1h", "4h", "1d"];

type MatrixCell = {
  activityScore?: number | null;
  category?: string | null;
  state?: string | null;
  direction?: string | null;
  activityAcceleration?: boolean;
  regimeType?: string | null;
  weight?: number | null;
} | null;

type MatrixRow = { symbol: string; pattern?: string | null; bestWeight?: number | null } & Record<string, MatrixCell | string | number | null | undefined>;

function heatStyle(cell: MatrixCell): CSSProperties {
  if (!cell || cell.weight == null) return {};
  const token =
    cell.regimeType === "TREND_UP" ? "var(--color-chart-up)" : cell.regimeType === "TREND_DOWN" ? "var(--color-chart-down)" : "var(--color-neutral)";
  const pct = Math.max(0, Math.min(1, cell.weight / 2.5)) * 70;
  return { background: `color-mix(in srgb, ${token} ${pct.toFixed(0)}%, transparent)` };
}

function isDivergent(row: MatrixRow): boolean {
  const types = HEATMAP_TFS.map((tf) => (row[tf] as MatrixCell)?.regimeType).filter(Boolean) as string[];
  return new Set(types.filter((t) => t === "TREND_UP" || t === "TREND_DOWN")).size > 1;
}

type Row = {
  rank?: number;
  symbol: string;
  activityScore?: number | null;
  direction?: string;
  movementPct?: number;
  relativeVolume?: number | null;
  volatilityRatio?: number | null;
  oiChange?: number | null;
  state?: string;
  category?: string;
  highActivityHighRisk?: boolean;
  activityAcceleration?: boolean;
  activityBreakout?: boolean;
  pattern?: string | null;
  coverage?: string;
  breakdown?: Record<string, { points?: number | null; maxPoints?: number; status?: string; score?: number | null }>;
};

export default function ActivityPage() {
  const [tf, setTf] = useState("15m");
  const [board, setBoard] = useState("activity");
  const [liq, setLiq] = useState("ALL");
  const [minScore, setMinScore] = useState("");
  const [dir, setDir] = useState("");
  const [state, setState] = useState("");
  const [sort, setSort] = useState("activity");
  const [rows, setRows] = useState<Row[]>([]);
  const [picked, setPicked] = useState<Row | null>(null);
  const [err, setErr] = useState("");
  const [matrix, setMatrix] = useState<MatrixRow[]>([]);
  const [alignOnly, setAlignOnly] = useState(false);

  useEffect(() => {
    api<{ items: MatrixRow[] }>("/api/v1/trading/activity/matrix")
      .then((r) => setMatrix(r.items || []))
      .catch(() => setMatrix([]));
  }, []);

  const sortedMatrix = useMemo(() => {
    const source = alignOnly ? matrix.filter(isDivergent) : matrix;
    return [...source].sort((a, b) => (b.bestWeight ?? -1) - (a.bestWeight ?? -1));
  }, [matrix, alignOnly]);

  useEffect(() => {
    const params = new URLSearchParams({ timeframe: tf, board, liquidity: liq, sort, limit: "80" });
    if (minScore) params.set("min_score", minScore);
    if (dir) params.set("direction", dir);
    if (state) params.set("state", state);
    api<{ items: Row[] }>(`/api/v1/trading/activity?${params}`)
      .then((r) => {
        setRows(r.items || []);
        setErr("");
      })
      .catch((e) => setErr(e.message));
  }, [tf, board, liq, minScore, dir, state, sort]);

  const detail = useMemo(() => picked || null, [picked]);

  return (
    <main>
      <h2>Market Activity</h2>
      <p style={{ color: "var(--muted)" }}>
        تحرک بازار — timeframe-specific unusual movement vs the coin&apos;s own baseline. Not 24h gainers. Not a trade signal.
      </p>
      <div className="toolbar">
        {TFS.map((x) => (
          <button key={x} className={x === tf ? "primary" : ""} type="button" onClick={() => setTf(x)}>
            {x}
          </button>
        ))}
      </div>
      <div className="toolbar">
        {BOARDS.map(([id, label]) => (
          <button key={id} className={id === board ? "primary" : ""} type="button" onClick={() => setBoard(id)}>
            {label}
          </button>
        ))}
        <select value={liq} onChange={(e) => setLiq(e.target.value)}>
          <option value="ALL">All markets</option>
          <option value="LIQUID">Liquid</option>
          <option value="HIGH_LIQUIDITY">High liquidity</option>
        </select>
        <select value={dir} onChange={(e) => setDir(e.target.value)}>
          <option value="">Any direction</option>
          <option value="BULLISH">Bullish</option>
          <option value="BEARISH">Bearish</option>
          <option value="NEUTRAL">Neutral</option>
        </select>
        <select value={state} onChange={(e) => setState(e.target.value)}>
          <option value="">Any state</option>
          <option value="QUIET">Quiet</option>
          <option value="NORMAL">Normal</option>
          <option value="ACTIVE">Active</option>
          <option value="EXPANDING">Expanding</option>
          <option value="EXTREME">Extreme</option>
        </select>
        <input placeholder="Min score" value={minScore} onChange={(e) => setMinScore(e.target.value)} style={{ width: 90 }} />
      </div>
      {err ? <p className="err">{err}</p> : null}
      <section className="card" style={{ marginBottom: "var(--space-16)", overflowX: "auto" }}>
        <div className="toolbar">
          <h3 style={{ margin: 0 }}>Cross-timeframe heatmap</h3>
          <label style={{ display: "flex", alignItems: "center", gap: "var(--space-5)" }}>
            <input type="checkbox" checked={alignOnly} onChange={(e) => setAlignOnly(e.target.checked)} />
            Divergence only (higher/lower TF disagree)
          </label>
        </div>
        <table>
          <thead>
            <tr>
              <th>Symbol</th>
              {HEATMAP_TFS.map((tf) => (
                <th key={tf}>{tf}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sortedMatrix.map((row) => (
              <tr key={row.symbol}>
                <td className="sym">
                  <Link href={`/chart?symbol=${row.symbol}`}>{row.symbol}</Link>
                </td>
                {HEATMAP_TFS.map((tf) => {
                  const cell = row[tf] as MatrixCell;
                  const label = cell?.weight != null ? cell.weight.toFixed(2) : "—";
                  const title = cell ? `${cell.regimeType ?? "—"} · weight ${label}` : "no data";
                  return (
                    <td key={tf} style={heatStyle(cell)} title={title}>
                      {label}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        {sortedMatrix.length === 0 ? <p style={{ color: "var(--muted)" }}>No matrix rows yet. Wait for kline enrich (Min5+).</p> : null}
      </section>
      <div className="grid2">
        <section className="card">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Symbol</th>
                <th>
                  <button type="button" onClick={() => setSort("activity")}>
                    Score
                  </button>
                </th>
                <th>Dir</th>
                <th>
                  <button type="button" onClick={() => setSort("priceChange")}>
                    Move
                  </button>
                </th>
                <th>
                  <button type="button" onClick={() => setSort("relativeVolume")}>
                    RVOL
                  </button>
                </th>
                <th>
                  <button type="button" onClick={() => setSort("volatility")}>
                    Vol
                  </button>
                </th>
                <th>OI</th>
                <th>State</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.symbol} onClick={() => setPicked(r)} style={{ cursor: "pointer" }}>
                  <td>{r.rank}</td>
                  <td className="sym">
                    <Link href={`/chart?symbol=${r.symbol}`}>{r.symbol}</Link>
                    {r.highActivityHighRisk ? <span className="chip"> HIGH_RISK</span> : null}
                    {r.activityAcceleration ? <span className="chip"> accel</span> : null}
                  </td>
                  <td>{r.activityScore ?? "—"}</td>
                  <td className={r.direction === "BULLISH" ? "up" : r.direction === "BEARISH" ? "down" : ""}>{r.direction}</td>
                  <td className={(r.movementPct || 0) >= 0 ? "up" : "down"}>{r.movementPct?.toFixed?.(2)}%</td>
                  <td>{r.relativeVolume != null ? r.relativeVolume.toFixed(2) : "—"}</td>
                  <td>{r.volatilityRatio != null ? r.volatilityRatio.toFixed(2) : "—"}</td>
                  <td>{r.oiChange != null ? `${(r.oiChange * 100).toFixed(1)}%` : "—"}</td>
                  <td>{r.state}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 ? <p style={{ color: "var(--muted)" }}>No activity rows yet. Wait for kline enrich (Min5+).</p> : null}
        </section>
        <section className="card">
          <h2>Breakdown</h2>
          {!detail ? (
            <p style={{ color: "var(--muted)" }}>Click a row. Points are earned / max weight (unavailable components are omitted, not zero).</p>
          ) : (
            <>
              <p>
                <b>{detail.symbol}</b> {tf} · {detail.activityScore} · {detail.state} · {detail.category}
              </p>
              <p style={{ color: "var(--muted)", fontSize: 12 }}>
                {detail.coverage} coverage · pattern {detail.pattern || "—"}
                {detail.activityBreakout ? " · ACTIVITY_BREAKOUT" : ""}
              </p>
              <table>
                <thead>
                  <tr>
                    <th>Component</th>
                    <th>Pts</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(detail.breakdown || {}).map(([k, v]) => (
                    <tr key={k}>
                      <td>{k}</td>
                      <td>{v.points != null ? `${v.points}/${v.maxPoints}` : `—/${v.maxPoints}`}</td>
                      <td>{v.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p>
                <Link href={`/symbol/${detail.symbol}`}>Symbol</Link> · <Link href={`/chart?symbol=${detail.symbol}`}>Chart</Link>
              </p>
            </>
          )}
        </section>
      </div>
    </main>
  );
}
