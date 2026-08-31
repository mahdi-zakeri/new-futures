export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (res.status === 401) {
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
    throw new Error("unauthorized");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

/** Ourbit perpetual page, e.g. BTW_USDT → https://futures.ourbit.com/exchange/BTWUSDT */
export function ourbitExchangeUrl(symbol: string): string {
  const pair = String(symbol || "").toUpperCase().replace(/_/g, "");
  return `https://futures.ourbit.com/exchange/${pair}`;
}

export type Scores = {
  volatility: number;
  momentum: number;
  volume?: number;
  volumeAnomaly: number;
  liquidity: number;
  trend: number;
  orderFlow: number;
  funding: number;
  persistence: number;
  anomaly?: number;
  opportunity: number;
  overall?: number;
};

export type IntelRow = {
  rank: number;
  symbol: string;
  last: number;
  change24h: number;
  range24h: number;
  volume24h: number;
  amount24h: number;
  openInterest: number;
  fundingRate: number;
  r7: number;
  r30: number;
  scores: Scores;
  trendDirection: string;
  marketRegime: string;
  tags?: string[];
  reasons?: { positive?: string[]; negative?: string[] };
  features?: Record<string, number>;
  flags: Record<string, boolean | string>;
  coverage: string;
  answers: Record<string, string>;
  signalStrength?: number | null;
};
