/** Chart overlay feature flags. Multiple independent toggles; persisted in localStorage. */

export type ChartFlagId =
  | "ema9"
  | "ema21"
  | "ema50"
  | "ema60"
  | "ema200"
  | "sma20"
  | "sma50"
  | "sma60"
  | "sr"
  | "srMtf";

export type ChartFlagDef = {
  id: ChartFlagId;
  label: string;
  group: "ma" | "sr";
  defaultOn: boolean;
  hint: string;
};

export const CHART_FLAGS: ChartFlagDef[] = [
  { id: "ema9", label: "EMA9", group: "ma", defaultOn: true, hint: "Fast EMA on this timeframe" },
  { id: "ema21", label: "EMA21", group: "ma", defaultOn: true, hint: "Pullback reference used by continuation" },
  { id: "ema50", label: "EMA50", group: "ma", defaultOn: true, hint: "Trend EMA" },
  { id: "ema60", label: "EMA60", group: "ma", defaultOn: false, hint: "Key S/R EMA (see key_ma_test)" },
  { id: "ema200", label: "EMA200", group: "ma", defaultOn: false, hint: "Slow trend filter" },
  { id: "sma20", label: "SMA20", group: "ma", defaultOn: false, hint: "Simple 20-bar mean" },
  { id: "sma50", label: "SMA50", group: "ma", defaultOn: false, hint: "Simple 50-bar mean" },
  { id: "sma60", label: "SMA60", group: "ma", defaultOn: false, hint: "Key S/R MA (see key_ma_test)" },
  { id: "sr", label: "S/R", group: "sr", defaultOn: true, hint: "Support/resistance from this timeframe (20-bar + swings)" },
  { id: "srMtf", label: "S/R MTF", group: "sr", defaultOn: false, hint: "Add 1h / 4h / 1d support and resistance" },
];

const STORAGE_KEY = "ourbit.chart.flags.v1";

export type ChartFlagState = Record<ChartFlagId, boolean>;

export function defaultChartFlags(): ChartFlagState {
  return Object.fromEntries(CHART_FLAGS.map((f) => [f.id, f.defaultOn])) as ChartFlagState;
}

export function loadChartFlags(): ChartFlagState {
  const base = defaultChartFlags();
  if (typeof window === "undefined") return base;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return base;
    const parsed = JSON.parse(raw) as Partial<ChartFlagState>;
    for (const f of CHART_FLAGS) {
      if (typeof parsed[f.id] === "boolean") base[f.id] = parsed[f.id] as boolean;
    }
  } catch {
    return base;
  }
  return base;
}

export function saveChartFlags(state: ChartFlagState): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
}
