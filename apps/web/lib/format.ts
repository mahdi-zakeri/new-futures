/** Display formatting for financial figures. Canonical: docs/product/design/FINANCIAL_DATA_DISPLAY.md */

export const MISSING = "—";

function finite(n: number | null | undefined): n is number {
  return n != null && Number.isFinite(n);
}

/** Account equity / balance — unsigned unless negative. Not a PnL flow. */
export function fmtUsd(n: number | null | undefined): string {
  if (!finite(n)) return MISSING;
  const body = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return n < 0 ? `-$${body}` : `$${body}`;
}

/** USD PnL / fees / funding. Always two decimals. Signed when non-zero. */
export function fmtMoney(n: number | null | undefined): string {
  if (!finite(n)) return MISSING;
  const body = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (n > 0) return `+$${body}`;
  if (n < 0) return `-$${body}`;
  return `$${body}`;
}

/** Win rate, ROI, drawdown. One decimal percent. Input is a ratio (0.642 → 64.2%). */
export function fmtPct(n: number | null | undefined, digits = 1): string {
  if (!finite(n)) return MISSING;
  return `${(n * 100).toFixed(digits)}%`;
}

/** Signed percent. Input is a ratio (0.084 → +8.4%). */
export function fmtPctSigned(n: number | null | undefined, digits = 1): string {
  if (!finite(n)) return MISSING;
  const body = `${(n * 100).toFixed(digits)}%`;
  return n > 0 ? `+${body}` : body;
}

/** 24h market change. Input is a ratio (0.012 → +1.20%). */
export function fmtPctMarket(n: number | null | undefined): string {
  return fmtPctSigned(n, 2);
}

export function fmtNum(n: number | null | undefined, digits = 2): string {
  if (!finite(n)) return MISSING;
  return n.toFixed(digits);
}

export function fmtR(n: number | null | undefined): string {
  if (!finite(n)) return MISSING;
  const body = n.toFixed(2);
  if (n > 0) return `+${body}R`;
  if (n < 0) return `${body}R`;
  return `${body}R`;
}

export function fmtLeverage(n: number | null | undefined): string {
  if (!finite(n)) return MISSING;
  return `${n.toFixed(0)}x`;
}

export function fmtPrice(n: number | null | undefined, digits = 4): string {
  if (!finite(n)) return MISSING;
  return n.toFixed(digits);
}

export function fmtQty(n: number | null | undefined, digits = 4): string {
  if (!finite(n)) return MISSING;
  return n.toFixed(digits);
}

export function fmtDurationSec(n: number | null | undefined): string {
  if (!finite(n)) return MISSING;
  const m = Math.round(n / 60);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  const rem = m % 60;
  return rem ? `${h}h ${rem}m` : `${h}h`;
}

export function fmtScore(n: number | null | undefined): string {
  if (!finite(n)) return MISSING;
  return n.toFixed(0);
}

export function signedClass(n: number | null | undefined): "up" | "down" | "" {
  if (!finite(n) || n === 0) return "";
  return n > 0 ? "up" : "down";
}
