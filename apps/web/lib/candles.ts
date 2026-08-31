/** Ourbit contract kline: parallel arrays. `time` is usually unix seconds. */

export type Candle = {
  t: number;
  o: number;
  h: number;
  l: number;
  c: number;
  v: number;
};

function nums(x: unknown): number[] {
  if (!Array.isArray(x)) return [];
  return x.map((n) => Number(n)).filter((n) => Number.isFinite(n));
}

function toMs(t: number): number {
  return t < 1e11 ? t * 1000 : t;
}

export function parseOurbitCandles(payload: unknown): Candle[] {
  const root = payload && typeof payload === "object" ? (payload as Record<string, unknown>) : {};
  const inner =
    root.data && typeof root.data === "object" && !Array.isArray(root.data)
      ? (root.data as Record<string, unknown>)
      : root;
  const time = nums(inner.time);
  const open = nums(inner.open);
  const high = nums(inner.high);
  const low = nums(inner.low);
  const close = nums(inner.close);
  const vol = nums(inner.vol);
  const n = Math.min(time.length, open.length, high.length, low.length, close.length);
  const out: Candle[] = [];
  for (let i = 0; i < n; i++) {
    out.push({ t: toMs(time[i]), o: open[i], h: high[i], l: low[i], c: close[i], v: vol[i] || 0 });
  }
  out.sort((a, b) => a.t - b.t);
  return out;
}

export function eventToMs(ts: unknown): number | null {
  const n = Number(ts);
  if (!Number.isFinite(n) || n <= 0) return null;
  return toMs(n);
}
