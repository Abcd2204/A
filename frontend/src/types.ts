export const names = {
  momentum: "Cross-sectional momentum",
  rotation: "ETF rotation",
  reversion: "Mean reversion",
  factor: "Multi-factor",
  passive: "Risk-targeted passive",
  sma: "Simple moving average",
  spy: "SPY buy & hold",
  qqq: "QQQ buy & hold",
  cash: "Cash",
};
export const universe = "SPY QQQ IWM DIA AAPL MSFT NVDA AMZN GOOGL META XLF XLK XLE XLV TLT GLD".split(" ");
export const capitals = [10000, 20000, 30000, 40000, 50000];
export const fx = 7.8;
export const entryCost = 0.0025;
export type Config = {
  strategy: keyof typeof names;
  capital: number;
  cost_bps: number;
  start: string;
  end: string;
  symbols: string[];
  lookback: number;
  latency: number;
  regime: boolean;
};
export type Day = {
  daily_loss: number;
  weekly_loss: number;
  monthly_loss: number;
  state: string;
  unsettled: number;
  date: string;
  equity: number;
  cash: number;
  exposure: number;
  drawdown: number;
  benchmark: number;
  rolling_sharpe: number | null;
};
export type Metrics = Record<string, number | null>;
export type Trade = {
  date: string;
  symbol: string;
  side: string;
  qty: number;
  price: number;
  cost: number;
  pnl: number | null;
  status: string;
  reason: string;
};
export type Snapshot = { id: string; config: Config; status: string; metrics: Metrics; source?: string };
export type Report = Snapshot & {
  source: string;
  phase: string;
  verdict: string;
  daily: Day[];
  trades: Trade[];
  orders: Record<string, unknown>[];
  positions: Record<string, number>;
  average_weights: Record<string, number>;
  allocations: Record<string, number>;
  monthly: { month: string; return: number }[];
};
export type Maybe = number | null | undefined;
export const valid = (v: Maybe): v is number => Number.isFinite(v);
export const n = (v: Maybe, d = 2) =>
  valid(v) ? v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—";
export const usd = (v: Maybe, d = 2) => (valid(v) ? (v < 0 ? "−" : "") + "$" + n(Math.abs(v), d) : "—");
export const pct = (v: Maybe, signed = false, d = 2) =>
  valid(v) ? (signed && v > 0 ? "+" : "") + n(v * 100, d) + "%" : "—";
export const tone = (v: Maybe) => (!v ? "" : v > 0 ? "gain" : "loss");
export const date = (s: string, day = true) =>
  new Date(s + "T12:00:00Z").toLocaleDateString("en-US", {
    day: day ? "numeric" : undefined,
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });

export function annualTarget(capital: number, target: number) {
  return Math.pow(1 + target / (capital * (1 - entryCost) ** 2), 12) - 1;
}
export function scenario(capital: number, rate: number) {
  return capital * (1 - entryCost) ** 2 * (Math.pow(1 + rate, 1 / 12) - 1);
}
export function correlation(a: Day[], b: Day[]) {
  function returns(daily: Day[]) {
    return new Map(
      daily.slice(1).map((d, i) => [daily[i].date + "/" + d.date, d.equity / daily[i].equity - 1]),
    );
  }
  const other = returns(b);
  const pairs = [...returns(a)].flatMap(([k, v]) => (other.has(k) ? [[v, other.get(k)!]] : []));
  if (pairs.length < 3) return null;
  const mean = (idx: number) => pairs.reduce((sum, v) => sum + v[idx], 0) / pairs.length;
  const x = mean(0),
    y = mean(1);
  let xy = 0,
    xx = 0,
    yy = 0;
  for (const [u, v] of pairs) {
    xy += (u - x) * (v - y);
    xx += (u - x) ** 2;
    yy += (v - y) ** 2;
  }
  return xx && yy ? xy / Math.sqrt(xx * yy) : null;
}
