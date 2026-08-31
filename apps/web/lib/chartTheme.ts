/** Read DESIGN.md tokens from CSS at paint time. Fallbacks match dark palette. */

export function cssVar(name: string, fallback: string): string {
  if (typeof document === "undefined") return fallback;
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

export function withAlpha(color: string, alpha: number): string {
  const hex = color.trim();
  if (hex.startsWith("#")) {
    let h = hex.slice(1);
    if (h.length === 3) h = h.split("").map((c) => c + c).join("");
    if (h.length >= 6) {
      const n = parseInt(h.slice(0, 6), 16);
      const r = (n >> 16) & 255;
      const g = (n >> 8) & 255;
      const b = n & 255;
      return `rgba(${r},${g},${b},${alpha})`;
    }
  }
  if (hex.startsWith("rgb(")) return hex.replace("rgb(", "rgba(").replace(")", `,${alpha})`);
  return color;
}

export type ChartTheme = {
  bg: string;
  text: string;
  muted: string;
  line: string;
  up: string;
  down: string;
  accent: string;
};

export function chartTheme(): ChartTheme {
  const text = cssVar("--color-text", "#ffffff");
  const bg = cssVar("--color-bg", "#000000");
  const muted = cssVar("--color-neutral", "#9497a9");
  const line = cssVar("--line", "#22232d");
  return {
    bg,
    text,
    muted,
    line,
    up: cssVar("--color-chart-up", "#5fbdb0"),
    down: cssVar("--color-chart-down", "#d98e5c"),
    accent: cssVar("--color-selected", text),
  };
}

export const CHART_FONT = '14px "IBM Plex Sans", Helvetica, Arial, sans-serif';
export const CHART_FONT_SM = '12px "IBM Plex Sans", Helvetica, Arial, sans-serif';
