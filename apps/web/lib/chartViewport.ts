/** Shared candle chart viewport math (pan / zoom). */

export const CHART_PAD_L = 12;
export const CHART_PAD_R = 92;
export const CHART_MIN_BARS = 12;
export const CHART_DEFAULT_BARS = 80;

export type ChartViewport = { start: number; count: number };

export function clampViewport(total: number, view: ChartViewport): ChartViewport {
  if (total < 1) return { start: 0, count: 1 };
  const count = Math.min(total, Math.max(CHART_MIN_BARS, Math.round(view.count)));
  const start = Math.min(Math.max(0, Math.round(view.start)), Math.max(0, total - count));
  return { start, count };
}

export function defaultViewport(total: number): ChartViewport {
  if (total < 1) return { start: 0, count: 1 };
  const count = Math.min(CHART_DEFAULT_BARS, total);
  return { start: Math.max(0, total - count), count };
}

export function isViewAtEnd(total: number, view: ChartViewport): boolean {
  return view.start + view.count >= total - 1;
}

export function zoomViewport(
  total: number,
  view: ChartViewport,
  factor: number,
  anchorRatio: number,
): ChartViewport {
  const anchor = view.start + anchorRatio * view.count;
  const nextCount = Math.round(view.count * factor);
  const nextStart = anchor - anchorRatio * nextCount;
  return clampViewport(total, { start: nextStart, count: nextCount });
}

export function panViewport(total: number, view: ChartViewport, deltaBars: number): ChartViewport {
  return clampViewport(total, { start: view.start + deltaBars, count: view.count });
}

export function plotWidth(cssWidth: number): number {
  return cssWidth - CHART_PAD_L - CHART_PAD_R;
}

export function barIndexAtX(
  total: number,
  view: ChartViewport,
  cssWidth: number,
  clientX: number,
  rectLeft: number,
): number | null {
  if (total < 1) return null;
  const plotW = plotWidth(cssWidth);
  if (plotW <= 0) return null;
  const x = clientX - rectLeft - CHART_PAD_L;
  const local = Math.floor((x / plotW) * view.count);
  const idx = view.start + local;
  if (idx < 0 || idx >= total) return null;
  return idx;
}

export function deltaBarsFromDrag(plotW: number, viewCount: number, deltaPx: number): number {
  if (plotW <= 0 || viewCount <= 0) return 0;
  return -Math.round((deltaPx / plotW) * viewCount);
}

/** Zoom viewport to bar indices selected by a horizontal drag (inclusive). */
export function viewportFromBarRange(total: number, startIdx: number, endIdx: number): ChartViewport {
  const a = Math.min(startIdx, endIdx);
  const b = Math.max(startIdx, endIdx);
  const count = Math.max(CHART_MIN_BARS, b - a + 1);
  return clampViewport(total, { start: a, count });
}

export function barIndicesFromClientX(
  total: number,
  view: ChartViewport,
  cssWidth: number,
  clientX: number,
  rectLeft: number,
): number {
  if (total < 1) return 0;
  const plotW = plotWidth(cssWidth);
  if (plotW <= 0) return view.start;
  const x = clientX - rectLeft - CHART_PAD_L;
  const ratio = Math.min(1, Math.max(0, x / plotW));
  const local = Math.min(view.count - 1, Math.max(0, Math.floor(ratio * view.count)));
  return Math.min(total - 1, Math.max(0, view.start + local));
}

export function plotXFromClient(clientX: number, rectLeft: number, cssWidth: number): number {
  const plotW = plotWidth(cssWidth);
  const x = clientX - rectLeft;
  return Math.min(rectLeft + cssWidth - CHART_PAD_R, Math.max(rectLeft + CHART_PAD_L, x)) - rectLeft;
}
