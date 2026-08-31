import { api } from "./api";

export type ReplayCandle = { i: number; t: number; o: number; h: number; l: number; c: number; v: number };

export type ReplayTrace = {
  index: number;
  virtualTs: number;
  virtualTime: string;
  strategyId: string;
  strategyVersion?: string | null;
  direction?: string | null;
  pass: boolean;
  result: string;
  blocked?: string | null;
  ruleScore?: number | null;
  ruleScoreKind?: string;
  quality?: string | null;
  setup?: string | null;
  groupScores?: Record<string, number> | null;
  conditions?: Record<string, string> | null;
  passed: string[];
  failed: string[];
  warnings: string[];
  features?: Record<string, number | string>;
  perTimeframe?: Record<string, string>;
  perTimeframeValues?: Record<string, Record<string, number>>;
  regime?: string | null;
  regimeTags?: string[];
  sessions?: string[];
};

export type ReplayEvent = {
  seq: number;
  type: string;
  message: string;
  index: number;
  virtualTs: number;
  virtualTime: string;
  signalId?: string;
  positionId?: string;
  price?: number;
};

export type ReplayPosition = {
  id: string;
  signalId: string;
  direction: string;
  entry: number;
  quantity: number;
  notional?: number;
  margin?: number;
  leverage?: number;
  stopLoss: number;
  initialStop?: number;
  takeProfit1?: number;
  takeProfit2?: number;
  takeProfitFinal?: number;
  openedAt?: number;
  maxFavorableR?: number;
  maxAdverseR?: number;
  tp1Done?: boolean;
  tp2Done?: boolean;
  unrealizedPnl?: number;
  status?: string;
  stopHistory?: { ts: number; from: number; to: number; reason: string }[];
};

export type ReplayMetrics = {
  initialCapital: number;
  balance: number;
  equity: number;
  netPnl: number;
  netPnlPct: number;
  realizedPnl: number;
  unrealizedPnl: number;
  grossPnl: number;
  fees: number;
  usedMargin: number;
  availableMargin: number;
  trades: number;
  wins: number;
  losses: number;
  winRate: number;
  lossRate: number;
  profitFactor: number | null;
  expectancy: number;
  averageR: number;
  averageWin: number;
  averageLoss: number;
  bestTrade: number;
  worstTrade: number;
  maxConsecutiveWins: number;
  maxConsecutiveLosses: number;
  averageTradeDurationS: number;
  drawdown: number;
  maxDrawdown: number;
  openPosition: ReplayPosition | null;
  signals: number;
  kind: string;
};

export type ReplaySignal = {
  id: string;
  direction: string;
  status: string;
  statusReason?: string;
  strategy?: string;
  strategyVersion?: string;
  setup?: string;
  quality?: string;
  ruleScore?: number;
  confidenceScore?: number;
  createdAt?: number;
  triggerTime?: number;
  statusAt?: number;
  entry?: number;
  expectedEntry?: number;
  triggerPrice?: number;
  entrySlippagePct?: number;
  stopLoss?: number;
  takeProfit?: number;
  takeProfit1?: number;
  takeProfit2?: number;
  takeProfitFinal?: number;
  riskReward?: number;
  positionSize?: number;
  marketRegime?: string;
  session?: string;
  timeframe?: string;
  finalR?: number;
  maxFavorableR?: number;
  maxAdverseR?: number;
  reasons?: { passed?: string[]; failed?: string[]; warnings?: string[] };
  conditions?: Record<string, string>;
  groupScores?: Record<string, number>;
  featuresAtSignal?: Record<string, number>;
  outcome?: { label?: string; exitReason?: string; finalR?: number };
  description?: Record<string, unknown>;
};

export type ReplayFrame = {
  sessionId: string;
  status: string;
  error?: string | null;
  index: number;
  startIndex: number;
  endIndex: number;
  processed: number;
  total: number;
  progress: number;
  virtualTs: number;
  virtualTime: string;
  speed: number;
  candles: ReplayCandle[];
  events: ReplayEvent[];
  signals: ReplaySignal[];
  position: ReplayPosition | null;
  metrics: ReplayMetrics;
  trace: ReplayTrace | null;
};

export type ReplayConfigView = {
  symbol: string;
  strategy_id: string;
  strategy_name?: string;
  strategy_version?: string;
  timeframe: string;
  initial_capital: number;
  fee: number;
  slippage: number;
  risk_per_trade: number;
  leverage: number;
  ambiguity_policy: string;
  candle_source: string;
  warmup: number;
  parameters: Record<string, unknown>;
  overrides: Record<string, unknown>;
  feature_version: string;
  lifecycle_version: string;
  risk_version: string;
  startTs: number;
  endTs: number;
  startTime: string;
  endTime: string;
  barMs: number;
  warmupBars: number;
  startClamped: boolean;
  loadedIntervals: string[];
  aggregatedIntervals: string[];
};

export type ReplaySessionView = ReplayFrame & { config: ReplayConfigView; symbol: string; strategyId: string };

export type ReplayTrade = {
  tradeId: string;
  signalId: string;
  direction: string;
  entryTime: number;
  entryTimeIso?: string;
  entryPrice: number;
  expectedEntry?: number;
  entrySlippagePct?: number;
  exitTime: number;
  exitTimeIso?: string;
  exitPrice: number;
  exitReason: string;
  quantity: number;
  notional?: number;
  margin?: number;
  leverage?: number;
  fees: number;
  grossPnl: number;
  netPnl: number;
  r?: number;
  mfe?: number;
  mae?: number;
  maxFavorableR?: number;
  maxAdverseR?: number;
  givebackR?: number;
  durationS?: number;
  outcome?: string;
  session?: string;
  regime?: string;
  quality?: string;
  ruleScore?: number;
  tp1Done?: boolean;
  tp2Done?: boolean;
};

const ROOT = "/api/v1/trading/replay";

export type CreateReplayBody = {
  symbol: string;
  strategyId: string;
  timeframe: string;
  startTs?: number | null;
  endTs?: number | null;
  capital: number;
  fee: number;
  slippage: number;
  riskPerTrade: number;
  leverage: number;
  ambiguityPolicy: string;
  speed: number;
  config?: Record<string, unknown> | null;
};

export const createReplay = (body: CreateReplayBody) =>
  api<ReplaySessionView>(ROOT, { method: "POST", body: JSON.stringify(body) });

export const getReplay = (id: string) => api<ReplaySessionView>(`${ROOT}/${id}`);

export const stepReplay = (id: string, n = 1) =>
  api<ReplayFrame>(`${ROOT}/${id}/step`, { method: "POST", body: JSON.stringify({ n }) });

export const commandReplay = (id: string, cmd: "start" | "pause" | "resume" | "stop") =>
  api<ReplayFrame>(`${ROOT}/${id}/${cmd}`, { method: "POST" });

export const resetReplay = (id: string) => api<ReplaySessionView>(`${ROOT}/${id}/reset`, { method: "POST" });

export const runReplay = (id: string) =>
  api<{ trades: ReplayTrade[]; metrics: ReplayMetrics; segments: Record<string, Record<string, unknown>> }>(
    `${ROOT}/${id}/run`,
    { method: "POST" }
  );

export const replayTrades = (id: string) =>
  api<{ items: ReplayTrade[]; segments: Record<string, Record<string, unknown>> }>(`${ROOT}/${id}/trades`);

export const replayTraces = (id: string, onlySignals = false) =>
  api<{ items: ReplayTrace[] }>(`${ROOT}/${id}/decision-traces?only_signals=${onlySignals ? "true" : "false"}`);

export function fmtNum(x: number | null | undefined, digits = 2): string {
  if (x == null || !Number.isFinite(Number(x))) return "—";
  return Number(x).toFixed(digits);
}

export function fmtPrice(x: number | null | undefined): string {
  if (x == null || !Number.isFinite(Number(x))) return "—";
  const n = Number(x);
  return n >= 1000 ? n.toFixed(2) : n.toPrecision(6);
}

export { formatDateTime as fmtUtc } from "./time";
