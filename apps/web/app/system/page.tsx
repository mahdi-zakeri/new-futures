"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Db = {
  name: string;
  status: string;
  pingMs?: number;
  error?: string;
  reason?: string;
  [k: string]: unknown;
};

type Stats = {
  api: string;
  status: string;
  ourbitRest?: string;
  ourbitWsEnabled?: boolean;
  memoryStore?: boolean;
  credentialsConfigured?: boolean;
  host: {
    hostname?: string;
    os?: string;
    python?: string;
    pid?: number;
    cpuCount?: number;
    cpuPercent?: number | null;
    loadavg?: number[];
    uptimeSeconds?: number | null;
    memory?: { totalBytes?: number; usedBytes?: number; availableBytes?: number; usedPercent?: number | null; swapTotalBytes?: number; swapFreeBytes?: number };
    disk?: { path: string; ok?: boolean; totalBytes?: number; usedBytes?: number; freeBytes?: number; usedPercent?: number | null }[];
    network?: { rxBytes?: number; txBytes?: number; rxBytesPerSec?: number | null; txBytesPerSec?: number | null };
    process?: { rssBytes?: number | null };
  };
  databases: { redis: Db; postgres: Db; clickhouse: Db };
  usage: {
    universe: number;
    scored: number;
    alerts: number;
    depths: number;
    klineSymbols: number;
    klineSeries: number;
    backtests: number;
    notifications: number;
    signals: { total: number; live: number; byStatus: Record<string, number>; byStrategy: Record<string, number>; byDirection: Record<string, number>; bySetup: Record<string, number> };
    paper: { equity?: number; balance?: number; drawdown?: number; openCount?: number; closedCount?: number };
    session?: { active?: string[]; next?: string; overlap?: string | null };
    freshness?: { dataFreshnessSeconds?: number | null; lastMarketEvent?: number | null; lastSuccessfulSync?: number | null };
  };
};

function fmtBytes(n?: number | null): string {
  if (n == null || !Number.isFinite(n)) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let x = n;
  while (x >= 1024 && i < u.length - 1) {
    x /= 1024;
    i += 1;
  }
  return `${x.toFixed(i === 0 ? 0 : 1)} ${u[i]}`;
}

function fmtRate(n?: number | null): string {
  if (n == null) return "—";
  return `${fmtBytes(n)}/s`;
}

function Meter({ label, pct, sub }: { label: string; pct?: number | null; sub?: string }) {
  const v = pct == null ? 0 : Math.max(0, Math.min(100, pct));
  const hot = v >= 85;
  const warn = v >= 70 && v < 85;
  return (
    <div className="meter">
      <div className="meter-top">
        <b>{label}</b>
        <span>{pct == null ? "…" : `${pct.toFixed(1)}%`}</span>
      </div>
      <div className={`bar meter-bar ${hot ? "hot" : warn ? "warn" : ""}`}>
        <i style={{ width: `${v}%` }} />
      </div>
      {sub ? <small>{sub}</small> : null}
    </div>
  );
}

function Status({ s }: { s?: string }) {
  const v = (s || "?").toLowerCase();
  const cls = v === "ok" || v === "up" ? "up" : v === "down" || v === "degraded" ? "down" : "";
  return <span className={`chip ${cls}`}>{s || "—"}</span>;
}

function Rows({ obj }: { obj: Record<string, number> }) {
  const entries = Object.entries(obj || {}).sort((a, b) => b[1] - a[1]);
  if (!entries.length) return <p style={{ color: "var(--muted)" }}>none yet</p>;
  return (
    <table>
      <tbody>
        {entries.map(([k, v]) => (
          <tr key={k}>
            <td>{k}</td>
            <td>{v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

type TrafficRow = { feature: string; requests?: number; bytes?: number; errors?: number; lastStatus?: string; lastAt?: number };
type Traffic = { enabled?: boolean; since?: number; uptimeSeconds?: number; rows?: TrafficRow[] };

export default function SystemPage() {
  const [data, setData] = useState<Stats | null>(null);
  const [traffic, setTraffic] = useState<Traffic | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const load = () => {
      api<Stats>("/api/v1/system")
        .then((r) => {
          setData(r);
          setErr("");
        })
        .catch((e) => setErr(e.message));
      api<Traffic>("/api/v1/system/traffic")
        .then(setTraffic)
        .catch(() => {});
    };
    load();
    const id = setInterval(load, 3000);
    return () => clearInterval(id);
  }, []);

  if (err) return <p className="err">{err}</p>;
  if (!data) return <p>Loading ops stats…</p>;
  const h = data.host || ({} as Stats["host"]);
  const mem = h.memory || {};
  const net = h.network || {};
  const u = data.usage;
  const paper = u.paper || {};
  const fresh = u.freshness?.dataFreshnessSeconds;
  const dbs = [data.databases.redis, data.databases.postgres, data.databases.clickhouse];

  return (
    <main>
      <div className="banner">
        <p>
          API <Status s={data.api} /> · overall <Status s={data.status} /> · store{" "}
          {data.memoryStore ? "memory" : "redis"} · Ourbit WS {data.ourbitWsEnabled ? "on" : "off"} · credentials{" "}
          {data.credentialsConfigured ? "set" : "missing"} · refresh 3s
        </p>
      </div>

      <h2>Host</h2>
      <p style={{ color: "var(--muted)", fontSize: 12 }}>
        {h.hostname} · {h.os} · Python {h.python} · pid {h.pid} · {h.cpuCount} CPUs
        {h.loadavg ? ` · load ${h.loadavg.join(" / ")}` : ""}
        {h.uptimeSeconds != null ? ` · up ${Math.floor(h.uptimeSeconds / 3600)}h` : ""}
      </p>
      <div className="grid4" style={{ marginBottom: "var(--space-16)" }}>
        <section className="card">
          <Meter label="CPU" pct={h.cpuPercent} sub={h.loadavg ? `load ${h.loadavg[0]}` : undefined} />
        </section>
        <section className="card">
          <Meter
            label="Memory"
            pct={mem.usedPercent}
            sub={`${fmtBytes(mem.usedBytes)} / ${fmtBytes(mem.totalBytes)} · proc RSS ${fmtBytes(h.process?.rssBytes)}`}
          />
        </section>
        <section className="card">
          {(h.disk || []).filter((d) => d.ok !== false).slice(0, 1).map((d) => (
            <Meter key={d.path} label={`Disk ${d.path}`} pct={d.usedPercent} sub={`${fmtBytes(d.usedBytes)} / ${fmtBytes(d.totalBytes)}`} />
          ))}
        </section>
        <section className="card">
          <h2>Network</h2>
          <div className="qa">
            <div>
              <b>rx</b>
              <span>{fmtRate(net.rxBytesPerSec)}</span>
            </div>
            <div>
              <b>tx</b>
              <span>{fmtRate(net.txBytesPerSec)}</span>
            </div>
            <div>
              <b>rx total</b>
              <span>{fmtBytes(net.rxBytes)}</span>
            </div>
            <div>
              <b>tx total</b>
              <span>{fmtBytes(net.txBytes)}</span>
            </div>
          </div>
        </section>
      </div>

      <h2>Databases</h2>
      <div className="grid3" style={{ marginBottom: "var(--space-16)" }}>
        {dbs.map((d) => (
          <section key={d.name} className="card">
            <h2>
              {d.name} <Status s={d.status} />
            </h2>
            <div className="qa">
              <div>
                <b>ping</b>
                <span>{d.pingMs != null ? `${d.pingMs} ms` : "—"}</span>
              </div>
              {d.version != null ? (
                <div>
                  <b>version</b>
                  <span>{String(d.version)}</span>
                </div>
              ) : null}
              {d.usedMemoryHuman != null ? (
                <div>
                  <b>memory</b>
                  <span>{String(d.usedMemoryHuman)}</span>
                </div>
              ) : null}
              {d.connectedClients != null ? (
                <div>
                  <b>clients</b>
                  <span>{String(d.connectedClients)}</span>
                </div>
              ) : null}
              {d.keys != null ? (
                <div>
                  <b>keys</b>
                  <span>{String(d.keys)}</span>
                </div>
              ) : null}
              {d.sizeBytes != null ? (
                <div>
                  <b>size</b>
                  <span>{fmtBytes(Number(d.sizeBytes))}</span>
                </div>
              ) : null}
              {d.activity != null ? (
                <div>
                  <b>sessions</b>
                  <span>{String(d.activity)}</span>
                </div>
              ) : null}
              {d.database != null ? (
                <div>
                  <b>database</b>
                  <span>{String(d.database)}</span>
                </div>
              ) : null}
              {d.parts != null ? (
                <div>
                  <b>parts</b>
                  <span>{String(d.parts)}</span>
                </div>
              ) : null}
              {d.bytesOnDisk != null ? (
                <div>
                  <b>on disk</b>
                  <span>{fmtBytes(Number(d.bytesOnDisk))}</span>
                </div>
              ) : null}
              {d.reason ? (
                <div>
                  <b>note</b>
                  <span>{String(d.reason)}</span>
                </div>
              ) : null}
              {d.error ? (
                <div>
                  <b>error</b>
                  <span className="down">{String(d.error)}</span>
                </div>
              ) : null}
            </div>
          </section>
        ))}
      </div>

      <h2>Ourbit traffic by feature</h2>
      <p style={{ color: "var(--muted)", fontSize: 12 }}>
        Cumulative since process start ({traffic?.uptimeSeconds != null ? `${Math.floor(traffic.uptimeSeconds / 60)}m up` : "—"}) ·
        metrics {traffic?.enabled ? "on" : "off"}
      </p>
      <div className="card" style={{ marginBottom: "var(--space-16)" }}>
        {traffic?.rows?.length ? (
          <table>
            <thead>
              <tr>
                <th>Feature</th>
                <th>Requests</th>
                <th>Bytes</th>
                <th>Errors</th>
                <th>Last status</th>
              </tr>
            </thead>
            <tbody>
              {traffic.rows.map((r) => (
                <tr key={r.feature}>
                  <td>{r.feature}</td>
                  <td>{r.requests ?? 0}</td>
                  <td>{fmtBytes(r.bytes)}</td>
                  <td>{r.errors ?? 0}</td>
                  <td>{r.lastStatus || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p style={{ color: "var(--muted)" }}>No traffic recorded yet.</p>
        )}
      </div>

      <h2>App usage</h2>
      <div className="kpis kpis6">
        <div className="kpi">
          <span>Universe</span>
          <strong>{u.universe}</strong>
        </div>
        <div className="kpi">
          <span>Scored</span>
          <strong>{u.scored}</strong>
        </div>
        <div className="kpi">
          <span>Live signals</span>
          <strong>{u.signals?.live ?? 0}</strong>
        </div>
        <div className="kpi">
          <span>Kline symbols</span>
          <strong>{u.klineSymbols}</strong>
        </div>
        <div className="kpi">
          <span>Paper equity</span>
          <strong>{paper.equity != null ? Number(paper.equity).toFixed(0) : "—"}</strong>
        </div>
        <div className="kpi">
          <span>Data age</span>
          <strong>{fresh == null ? "—" : `${Math.round(fresh)}s`}</strong>
        </div>
      </div>
      <p style={{ color: "var(--muted)", fontSize: 12 }}>
        Session {(u.session?.active || []).join("+") || "—"}
        {u.session?.overlap ? ` · overlap ${u.session.overlap}` : ""} · next {u.session?.next || "—"} · alerts {u.alerts} ·
        depths {u.depths} · kline series {u.klineSeries} · backtests {u.backtests} · paper open {paper.openCount ?? 0} / closed{" "}
        {paper.closedCount ?? 0}
        {paper.drawdown != null ? ` · DD ${(Number(paper.drawdown) * 100).toFixed(2)}%` : ""}
      </p>
      <div className="grid3">
        <section className="card">
          <h2>Signals by status</h2>
          <Rows obj={u.signals?.byStatus || {}} />
        </section>
        <section className="card">
          <h2>Signals by strategy</h2>
          <Rows obj={u.signals?.byStrategy || {}} />
        </section>
        <section className="card">
          <h2>Direction / setup</h2>
          <Rows obj={{ ...(u.signals?.byDirection || {}), ...(u.signals?.bySetup || {}) }} />
        </section>
      </div>
    </main>
  );
}
