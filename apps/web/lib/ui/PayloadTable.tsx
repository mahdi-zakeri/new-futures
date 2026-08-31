"use client";

import { EmptyState } from "./States";

const NEST = ["data", "result", "list", "items", "rows", "records", "content"];

function isRecord(v: unknown): v is Record<string, unknown> {
  return v != null && typeof v === "object" && !Array.isArray(v);
}

/** Unwrap common API envelopes for display only. Does not interpret trading fields. */
export function asTableRows(payload: unknown, depth = 0): Record<string, unknown>[] {
  if (payload == null || depth > 5) return [];
  if (Array.isArray(payload)) {
    return payload.filter(isRecord);
  }
  if (!isRecord(payload)) return [];
  for (const k of NEST) {
    if (payload[k] != null) {
      const inner = asTableRows(payload[k], depth + 1);
      if (inner.length) return inner;
    }
  }
  const primitive = Object.values(payload).every((v) => v == null || ["string", "number", "boolean"].includes(typeof v));
  return primitive ? [payload] : [];
}

function cell(v: unknown): string {
  if (v == null) return "—";
  if (typeof v === "number" && Number.isFinite(v)) return String(v);
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "string") return v;
  if (Array.isArray(v)) return v.length ? `[${v.length}]` : "—";
  if (typeof v === "object") return "…";
  return String(v);
}

export function PayloadTable({ payload, empty }: { payload: unknown; empty: string }) {
  const rows = asTableRows(payload);
  if (!rows.length) return <EmptyState>{empty}</EmptyState>;
  const keys = Object.keys(rows[0]).filter((k) => k !== "events" && k !== "executions" && k !== "stopHistory").slice(0, 14);
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {keys.map((k) => (
              <th key={k}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {keys.map((k) => (
                <td key={k} className={typeof r[k] === "number" ? "num" : undefined} title={typeof r[k] === "object" ? JSON.stringify(r[k]) : undefined}>
                  {cell(r[k])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
