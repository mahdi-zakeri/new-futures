import type { Candle } from "./candles";
import { cssVar, withAlpha } from "./chartTheme";

export type OverlaySeries = {
  id: string;
  color: string;
  values: (number | null)[];
};

export type SrLevel = {
  price: number;
  label: string;
  color: string;
  tf: string;
};

function ink(alpha: number) {
  return withAlpha(cssVar("--color-text", "#ffffff"), alpha);
}

const SERIES_ALPHA: Record<string, number> = {
  EMA9: 1,
  EMA21: 0.75,
  EMA50: 0.55,
  EMA60: 0.5,
  EMA200: 0.35,
  SMA20: 0.65,
  SMA50: 0.45,
  SMA60: 0.4,
};

export function sma(values: number[], period: number): (number | null)[] {
  const out: (number | null)[] = [];
  let run = 0;
  for (let i = 0; i < values.length; i++) {
    run += values[i];
    if (i >= period) run -= values[i - period];
    out.push(i >= period - 1 ? run / period : null);
  }
  return out;
}

export function ema(values: number[], period: number): (number | null)[] {
  const out: (number | null)[] = [];
  const k = 2 / (period + 1);
  let prev: number | null = null;
  let seed = 0;
  for (let i = 0; i < values.length; i++) {
    if (i < period - 1) {
      seed += values[i];
      out.push(null);
      continue;
    }
    if (prev == null) {
      prev = (seed + values[i]) / period;
    } else {
      prev = values[i] * k + prev * (1 - k);
    }
    out.push(prev);
  }
  return out;
}

export function movingAverages(
  candles: Candle[],
  enabled: {
    ema9?: boolean;
    ema21?: boolean;
    ema50?: boolean;
    ema60?: boolean;
    ema200?: boolean;
    sma20?: boolean;
    sma50?: boolean;
    sma60?: boolean;
  }
): OverlaySeries[] {
  const closes = candles.map((c) => c.c);
  const rows: OverlaySeries[] = [];
  const add = (id: string, on: boolean | undefined, kind: "ema" | "sma", period: number) => {
    if (!on || closes.length < period) return;
    rows.push({
      id,
      color: ink(SERIES_ALPHA[id] ?? 0.5),
      values: kind === "ema" ? ema(closes, period) : sma(closes, period),
    });
  };
  add("EMA9", enabled.ema9, "ema", 9);
  add("EMA21", enabled.ema21, "ema", 21);
  add("EMA50", enabled.ema50, "ema", 50);
  add("EMA60", enabled.ema60, "ema", 60);
  add("EMA200", enabled.ema200, "ema", 200);
  add("SMA20", enabled.sma20, "sma", 20);
  add("SMA50", enabled.sma50, "sma", 50);
  add("SMA60", enabled.sma60, "sma", 60);
  return rows;
}

/** Closed-bar range plus recent swing pivots. Same idea as feature-engine range_high/low_N. */
export function supportResistance(candles: Candle[], tf: string, lookback = 20): SrLevel[] {
  if (candles.length < 8) return [];
  const closed = candles.slice(0, -1);
  const win = closed.slice(-lookback);
  if (!win.length) return [];
  const color = ink(0.55);
  const high = Math.max(...win.map((c) => c.h));
  const low = Math.min(...win.map((c) => c.l));
  const out: SrLevel[] = [
    { price: high, label: `${tf} R${lookback}`, color, tf },
    { price: low, label: `${tf} S${lookback}`, color, tf },
  ];
  const n = closed.length;
  for (let i = n - 3; i >= 3 && out.length < 6; i--) {
    const c = closed[i];
    const isHigh = c.h >= closed[i - 1].h && c.h >= closed[i - 2].h && c.h >= closed[i + 1].h && c.h > closed[i + 2].h;
    const isLow = c.l <= closed[i - 1].l && c.l <= closed[i - 2].l && c.l <= closed[i + 1].l && c.l < closed[i + 2].l;
    if (isHigh) out.push({ price: c.h, label: `${tf} swing H`, color, tf });
    if (isLow) out.push({ price: c.l, label: `${tf} swing L`, color, tf });
  }
  return dedupeLevels(out);
}

export function dedupeLevels(levels: SrLevel[], pct = 0.0015): SrLevel[] {
  const sorted = [...levels].sort((a, b) => b.price - a.price);
  const kept: SrLevel[] = [];
  for (const lv of sorted) {
    if (kept.some((k) => Math.abs(k.price - lv.price) / lv.price < pct)) continue;
    kept.push(lv);
  }
  return kept;
}

export const MTF_SR_INTERVALS = ["1h", "4h", "1d"] as const;
