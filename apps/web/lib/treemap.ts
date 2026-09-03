/**
 * Squarified treemap layout — pure function, no rendering. Algorithm: Bruls, Huizing,
 * van Wijk, "Squarified Treemaps" (1999). Greedily builds rows along the shorter side of
 * the remaining rectangle, adding items to a row only while doing so improves (does not
 * worsen) the row's worst box aspect ratio, so boxes stay close to square instead of the
 * thin slivers a naive slice-and-dice layout produces.
 *
 * No npm dependency: this is ~60 lines and fully covered by treemap.test.ts, which is
 * cheaper than pulling in a layout library for something this small and self-contained.
 */

export interface TreemapInput {
  symbol: string;
  /** Sizing metric (e.g. amount24h). Must be > 0 to appear in the output. */
  value: number;
  /** Caller-defined color metric, passed through untouched. null = no data for the active color mode. */
  colorValue: number | null;
}

export interface TreemapRect extends TreemapInput {
  x: number;
  y: number;
  width: number;
  height: number;
}

function worstAspect(rowAreas: number[], side: number): number {
  let sum = 0;
  let maxA = -Infinity;
  let minA = Infinity;
  for (const a of rowAreas) {
    sum += a;
    if (a > maxA) maxA = a;
    if (a < minA) minA = a;
  }
  if (sum <= 0 || side <= 0) return Infinity;
  const sideSq = side * side;
  const sumSq = sum * sum;
  return Math.max((sideSq * maxA) / sumSq, sumSq / (sideSq * minA));
}

/** Lay out `items` (any order) into non-overlapping rectangles tiling [0,0]..[width,height]. */
export function squarify(items: TreemapInput[], width: number, height: number): TreemapRect[] {
  const positive = items.filter((it) => it.value > 0 && Number.isFinite(it.value));
  if (!positive.length || width <= 0 || height <= 0) return [];

  const totalValue = positive.reduce((s, it) => s + it.value, 0);
  const totalArea = width * height;
  const sorted = [...positive].sort((a, b) => b.value - a.value);
  const areas = sorted.map((it) => (it.value / totalValue) * totalArea);

  const out: TreemapRect[] = [];
  let rx = 0;
  let ry = 0;
  let rw = width;
  let rh = height;
  let i = 0;

  while (i < areas.length) {
    const side = Math.min(rw, rh);
    let rowAreas = [areas[i]];
    let j = i + 1;
    while (j < areas.length) {
      const candidate = [...rowAreas, areas[j]];
      if (worstAspect(candidate, side) <= worstAspect(rowAreas, side)) {
        rowAreas = candidate;
        j++;
      } else {
        break;
      }
    }
    const rowSum = rowAreas.reduce((a, b) => a + b, 0);
    const rowLen = rowAreas.length;

    if (rw >= rh) {
      // Vertical strip on the left edge: fixed height rh, width grows to fit rowSum.
      const stripW = rowSum / rh;
      let cy = ry;
      for (let k = 0; k < rowLen; k++) {
        const itemH = areas[i + k] / stripW;
        out.push({ ...sorted[i + k], x: rx, y: cy, width: stripW, height: itemH });
        cy += itemH;
      }
      rx += stripW;
      rw -= stripW;
    } else {
      // Horizontal strip on the top edge: fixed width rw, height grows to fit rowSum.
      const stripH = rowSum / rw;
      let cx = rx;
      for (let k = 0; k < rowLen; k++) {
        const itemW = areas[i + k] / stripH;
        out.push({ ...sorted[i + k], x: cx, y: ry, width: itemW, height: stripH });
        cx += itemW;
      }
      ry += stripH;
      rh -= stripH;
    }
    i += rowLen;
  }
  return out;
}

/** A short, order-independent signature that only changes when the value/colorValue set
 * meaningfully changes (rounded) — use as a memoization key so a poll tick that nudges
 * numbers by fractions of a percent doesn't force a full re-layout. */
export function layoutSignature(items: TreemapInput[]): string {
  return items
    .map((it) => `${it.symbol}:${Math.round(it.value)}:${it.colorValue == null ? "n" : Math.round(it.colorValue * 100)}`)
    .sort()
    .join("|");
}
