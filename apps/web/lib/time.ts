/** Every clock in the UI is UTC+3:30. Storage and the API stay UTC. */

export const DISPLAY_TZ = "UTC+03:30";
export const TZ_LABEL = "UTC+3:30";
const OFFSET_MS = (3 * 60 + 30) * 60 * 1000;

function toMs(value: number | string | Date | null | undefined): number | null {
  if (value == null || value === "") return null;
  if (value instanceof Date) {
    const t = value.getTime();
    return Number.isFinite(t) && t > 0 ? t : null;
  }
  if (typeof value === "number") {
    if (!Number.isFinite(value) || value <= 0) return null;
    return value < 1e11 ? value * 1000 : value;
  }
  const raw = String(value).trim();
  if (!raw) return null;
  const stripped = raw.replace(/\s+UTC$/i, "").trim();
  const isoish = stripped.includes("T") ? stripped : stripped.replace(" ", "T");
  const stamped = /[zZ]|[+-]\d{2}:?\d{2}$/.test(isoish) ? isoish : `${isoish}Z`;
  const t = Date.parse(stamped);
  return Number.isFinite(t) ? t : null;
}

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

function parts(ms: number): { year: string; month: string; day: string; hour: string; minute: string; second: string } {
  const d = new Date(ms + OFFSET_MS);
  return {
    year: String(d.getUTCFullYear()),
    month: pad(d.getUTCMonth() + 1),
    day: pad(d.getUTCDate()),
    hour: pad(d.getUTCHours()),
    minute: pad(d.getUTCMinutes()),
    second: pad(d.getUTCSeconds()),
  };
}

export function formatDateTime(value: number | string | Date | null | undefined): string {
  const ms = toMs(value);
  if (ms == null) return "—";
  const p = parts(ms);
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}:${p.second} ${TZ_LABEL}`;
}

export function formatClock(value: number | string | Date | null | undefined): string {
  const ms = toMs(value);
  if (ms == null) return "—";
  const p = parts(ms);
  return `${p.hour}:${p.minute}`;
}

export function formatTimeHms(value: number | string | Date | null | undefined): string {
  const ms = toMs(value);
  if (ms == null) return "—";
  const p = parts(ms);
  return `${p.hour}:${p.minute}:${p.second}`;
}

export function formatChartTime(ms: number): string {
  const t = toMs(ms);
  if (t == null) return "";
  const p = parts(t);
  return `${Number(p.month)}/${Number(p.day)} ${p.hour}:${p.minute}`;
}

/** datetime-local value is wall time in UTC+3:30, not the browser zone and not UTC. */
export function parseDisplayLocal(value: string): number | null {
  if (!value) return null;
  const t = Date.parse(`${value}:00+03:30`);
  return Number.isFinite(t) ? t : null;
}

export function rewriteUtcInText(text: string): string {
  return text.replace(
    /\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\s+UTC)(?!\+)/g,
    (m) => formatDateTime(m)
  );
}
