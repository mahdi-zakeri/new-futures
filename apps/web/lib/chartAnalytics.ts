/** Compression → expansion analytics on chart candles (rule-based, no invented data). */

import type { Candle } from "./candles";

export type RangeStats = {
  startIdx: number;
  endIdx: number;
  startTs: number;
  endTs: number;
  bars: number;
  avgAbsChange: number | null;
  maxAbsChange: number | null;
  signedNet: number | null;
  avgVolume: number | null;
};

export type ExpansionEvent = {
  /** Quiet window start (inclusive) */
  quietStartIdx: number;
  quietEndIdx: number;
  /** Jump bar index */
  jumpIdx: number;
  quietAvgAbs: number;
  jumpAbs: number;
  jumpSigned: number;
  expansionRatio: number;
  volumeRatio: number | null;
  direction: "LONG_BIAS" | "SHORT_BIAS" | "NEUTRAL";
  /** Predictive watch score 0–100 (analytical, not a trade) */
  watchScore: number;
  label: string;
  ts: number;
};

export type ChartVolInsight = {
  range: RangeStats | null;
  /** Events found on full series (or after selected range) */
  events: ExpansionEvent[];
  /** Latest live watch if quiet just ended / jump forming */
  liveWatch: ExpansionEvent | null;
  note: string;
};

function absChange(c: Candle): number | null {
  if (!c.o || c.o <= 0) return null;
  return Math.abs(c.c / c.o - 1);
}

function signedChange(c: Candle): number | null {
  if (!c.o || c.o <= 0) return null;
  return c.c / c.o - 1;
}

export function rangeStats(candles: Candle[], startIdx: number, endIdx: number): RangeStats | null {
  if (candles.length < 2) return null;
  const a = Math.max(0, Math.min(startIdx, endIdx));
  const b = Math.min(candles.length - 1, Math.max(startIdx, endIdx));
  if (b < a) return null;
  const slice = candles.slice(a, b + 1);
  const abs: number[] = [];
  let volSum = 0;
  let volN = 0;
  for (const c of slice) {
    const v = absChange(c);
    if (v != null) abs.push(v);
    if (c.v != null && Number.isFinite(c.v)) {
      volSum += c.v;
      volN++;
    }
  }
  const first = slice[0];
  const last = slice[slice.length - 1];
  let signedNet: number | null = null;
  if (first?.o && first.o > 0 && last?.c && last.c > 0) {
    signedNet = last.c / first.o - 1;
  }
  return {
    startIdx: a,
    endIdx: b,
    startTs: first.t,
    endTs: last.t,
    bars: slice.length,
    avgAbsChange: abs.length ? abs.reduce((s, x) => s + x, 0) / abs.length : null,
    maxAbsChange: abs.length ? Math.max(...abs) : null,
    signedNet,
    avgVolume: volN ? volSum / volN : null,
  };
}

/**
 * Scan for quiet stretches then a jump candle.
 * Example: avg |Δ| < quietMax (e.g. 0.2%) for ≥ minQuiet bars, then one bar ≥ jumpMin (or × quietAvg).
 */
export function findCompressionExpansions(
  candles: Candle[],
  opts?: {
    quietMax?: number;
    minQuietBars?: number;
    jumpMin?: number;
    jumpMultiple?: number;
    lookback?: number;
  },
): ExpansionEvent[] {
  const quietMax = opts?.quietMax ?? 0.002; // 0.2%
  const minQuiet = opts?.minQuietBars ?? 8;
  const jumpMin = opts?.jumpMin ?? 0.008; // 0.8%
  const jumpMultiple = opts?.jumpMultiple ?? 4;
  const lookback = opts?.lookback ?? Math.min(candles.length, 400);
  if (candles.length < minQuiet + 2) return [];

  const start = Math.max(0, candles.length - lookback);
  const events: ExpansionEvent[] = [];

  let quietStart = -1;
  for (let i = start; i < candles.length; i++) {
    const a = absChange(candles[i]);
    if (a == null) continue;
    if (a <= quietMax) {
      if (quietStart < 0) quietStart = i;
      continue;
    }
    // End of quiet or jump
    if (quietStart >= 0) {
      const quietEnd = i - 1;
      const quietLen = quietEnd - quietStart + 1;
      if (quietLen >= minQuiet) {
        const quiet = rangeStats(candles, quietStart, quietEnd);
        const quietAvg = quiet?.avgAbsChange ?? 0;
        const jump = absChange(candles[i]) ?? 0;
        const signed = signedChange(candles[i]) ?? 0;
        const threshold = Math.max(jumpMin, quietAvg * jumpMultiple);
        if (jump >= threshold) {
          const volQ = quiet?.avgVolume;
          const volJ = candles[i].v;
          const volumeRatio = volQ && volQ > 0 && volJ != null ? volJ / volQ : null;
          const expansionRatio = quietAvg > 1e-12 ? jump / quietAvg : jump / quietMax;
          let watchScore = 40;
          watchScore += Math.min(25, expansionRatio * 4);
          if (volumeRatio != null && volumeRatio >= 1.5) watchScore += 15;
          if (quietLen >= 20) watchScore += 10;
          if (jump >= 0.015) watchScore += 10;
          watchScore = Math.min(100, Math.round(watchScore));
          const direction =
            signed > 0.001 ? "LONG_BIAS" : signed < -0.001 ? "SHORT_BIAS" : "NEUTRAL";
          events.push({
            quietStartIdx: quietStart,
            quietEndIdx: quietEnd,
            jumpIdx: i,
            quietAvgAbs: quietAvg,
            jumpAbs: jump,
            jumpSigned: signed,
            expansionRatio,
            volumeRatio,
            direction,
            watchScore,
            label: `VE×${expansionRatio.toFixed(1)}`,
            ts: candles[i].t,
          });
        }
      }
    }
    quietStart = -1;
  }
  return events;
}

/** After a user-selected quiet range, score the next candle(s) as expansion candidate. */
export function analyzeSelectedQuietRange(
  candles: Candle[],
  startIdx: number,
  endIdx: number,
  quietMax = 0.002,
): ChartVolInsight {
  const range = rangeStats(candles, startIdx, endIdx);
  const events = findCompressionExpansions(candles);
  let liveWatch: ExpansionEvent | null = null;
  let note = "Select a quiet range (Range drag) or wait for auto compression→expansion markers.";

  if (range && range.avgAbsChange != null) {
    const quiet = range.avgAbsChange <= quietMax;
    const nextIdx = range.endIdx + 1;
    if (nextIdx < candles.length) {
      const jump = absChange(candles[nextIdx]) ?? 0;
      const signed = signedChange(candles[nextIdx]) ?? 0;
      const ratio = range.avgAbsChange > 1e-12 ? jump / range.avgAbsChange : null;
      if (quiet && jump >= Math.max(0.008, range.avgAbsChange * 4)) {
        const volQ = range.avgVolume;
        const volJ = candles[nextIdx].v;
        liveWatch = {
          quietStartIdx: range.startIdx,
          quietEndIdx: range.endIdx,
          jumpIdx: nextIdx,
          quietAvgAbs: range.avgAbsChange,
          jumpAbs: jump,
          jumpSigned: signed,
          expansionRatio: ratio ?? jump / quietMax,
          volumeRatio: volQ && volQ > 0 && volJ != null ? volJ / volQ : null,
          direction: signed > 0.001 ? "LONG_BIAS" : signed < -0.001 ? "SHORT_BIAS" : "NEUTRAL",
          watchScore: Math.min(100, Math.round(50 + (ratio || 0) * 5)),
          label: "RANGE→JUMP",
          ts: candles[nextIdx].t,
        };
        note = `Selected range avg |Δ| ${(range.avgAbsChange * 100).toFixed(2)}% (< ${(quietMax * 100).toFixed(1)}% quiet). Next bar jumped ${(jump * 100).toFixed(2)}% — expansion watch.`;
      } else if (quiet) {
        note = `Selected range is quiet (avg |Δ| ${(range.avgAbsChange * 100).toFixed(2)}%). Watching for a jump ≥ max(0.8%, 4× quiet avg).`;
      } else {
        note = `Selected range avg |Δ| ${(range.avgAbsChange * 100).toFixed(2)}% is not quiet (threshold ${(quietMax * 100).toFixed(1)}%).`;
      }
    } else if (quiet) {
      note = `Quiet compression selected (${range.bars} bars, avg |Δ| ${(range.avgAbsChange * 100).toFixed(2)}%). No next bar yet — predictive WATCH until a jump prints.`;
      liveWatch = {
        quietStartIdx: range.startIdx,
        quietEndIdx: range.endIdx,
        jumpIdx: range.endIdx,
        quietAvgAbs: range.avgAbsChange,
        jumpAbs: 0,
        jumpSigned: 0,
        expansionRatio: 0,
        volumeRatio: null,
        direction: "NEUTRAL",
        watchScore: Math.min(70, 35 + Math.min(20, range.bars)),
        label: "COMPRESS",
        ts: candles[range.endIdx].t,
      };
    } else {
      note = `Range avg |Δ| ${(range.avgAbsChange! * 100).toFixed(2)}% · net ${((range.signedNet ?? 0) * 100).toFixed(2)}%.`;
    }
  }

  return { range, events, liveWatch, note };
}

export function pct(v: number | null | undefined, d = 2): string {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${(v * 100).toFixed(d)}%`;
}
