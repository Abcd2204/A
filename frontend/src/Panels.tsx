import { useState } from "react";
import {
  Wallet,
  ChartNoAxesCombined,
  TrendingDown,
  Activity,
  ArrowUpRight,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";
import {
  type Report,
  pct,
  n,
  usd,
  tone,
  valid,
  fx,
  capitals,
  annualTarget,
  scenario,
  entryCost,
} from "./types";
import { Spark, Curve } from "./Curve";

const colors = ["#3be5ba", "#9989fc", "#559ef3", "#fac475", "#ea8bb0", "#35d2ed", "#cd96fe"];
function Allocation({ report: r }: { report: Report }) {
  const [average, select] = useState(false);
  const equity = average ? 1 : r.metrics.equity!;
  const last = r.daily.at(-1)!;
  const unsettled: [string, number] = ["Unsettled", last.unsettled];

  const rows = average
    ? Object.entries(r.average_weights).sort((a, b) => b[1] - a[1])
    : [
        ...(last.unsettled > 0 ? [unsettled] : []),
        ...Object.entries(r.allocations)
          .filter(([, v]) => v > 0)
          .sort((a, b) => b[1] - a[1]),
        ["Cash", r.metrics.cash!] as [string, number],
      ];
  const palette = rows.map(([k], i) => (k === "Cash" ? "#546783" : colors[i % colors.length]));
  let sum = 0;
  return (
    <section className="panel allocation">
      <div className="row">
        <h2>Allocation</h2>
        {Object.keys(r.average_weights || {}).length ? (
          <div className="segments">
            <button className={average ? "" : "active"} onClick={() => select(false)}>
              Close
            </button>
            <button className={average ? "active" : ""} onClick={() => select(true)}>
              Average
            </button>
          </div>
        ) : (
          <small>USD</small>
        )}
      </div>
      <div className="donut">
        <svg viewBox="0 0 170 170" aria-hidden>
          {rows.map(([k, v], i) => {
            const offset = sum;
            sum += v / equity;
            return (
              <circle
                key={k}
                cx="85"
                cy="85"
                r="73"
                fill="none"
                stroke={palette[i]}
                strokeWidth="15"
                transform="rotate(-90 85 85)"
                pathLength="100"
                strokeDasharray={Math.max(0, (v / equity) * 100 - (v >= equity ? 0 : 0.45)) + " 100"}
                strokeDashoffset={-offset * 100}
              />
            );
          })}
        </svg>
        <div>
          <strong>{pct(average ? r.metrics.avg_exposure : r.metrics.exposure, false, 1)}</strong>
          <small>Invested</small>
        </div>
      </div>
      <div className="balance">
        {rows.map(([k, v], i) => (
          <div key={k}>
            <span>
              <i style={{ background: palette[i] }} />
              {k}
            </span>
            <span>{average ? "" : usd(v)}</span>
            <span>{pct(v / equity, false, 1)}</span>
          </div>
        ))}
      </div>
      <div className="row mt-auto pt-4 border-t border-line">
        <span>Portfolio value</span>
        <b>{usd(r.metrics.equity)}</b>
      </div>
      <div className="row text-[13px] pt-3">
        <span>Risk state at close</span>
        <b className={last.state === "normal" ? "gain" : "amber"}>
          {(
            { pause: "Paused", normal: "Normal", reduce: "Reduced", emergency: "Emergency" } as Record<
              string,
              string
            >
          )[last.state] || last.state}
        </b>
      </div>
    </section>
  );
}
export function Details({ report: r }: { report: Report }) {
  return (
    <section className="panel">
      <h2>Performance summary</h2>
      <div className="details">
        {[
          ["Daily P&L", usd(r.metrics.daily)],
          ["Weekly P&L", usd(r.metrics.weekly)],
          ["Monthly P&L", usd(r.metrics.monthly)],
          ["Available cash", usd(r.metrics.cash)],
          ["Annualized return", pct(r.metrics.cagr)],
          ["Annual volatility", pct(r.metrics.volatility)],
          ["Sortino ratio", n(r.metrics.sortino)],
          ["Calmar ratio", n(r.metrics.calmar)],
          ["Profit factor", n(r.metrics.profit_factor)],
          ["Win rate", pct(r.metrics.win_rate)],
          ["Trade expectancy", usd(r.metrics.expectancy)],
          ["Turnover", pct(r.metrics.turnover)],
          ["Trading costs", usd(r.metrics.costs)],
          ["Benchmark return", pct(r.metrics.benchmark_return)],
          ["Losing months", pct(r.metrics.losing_month)],
          ["Gross return", pct(r.metrics.gross_return)],
          ["Average win", usd(r.metrics.avg_win)],
          ["Average loss", usd(r.metrics.avg_loss)],
          ["Mean exposure", pct(r.metrics.avg_exposure)],
          ["After FX (HKD)", pct(r.metrics.hkd_return_after_fx)],
        ].map(([key, v]) => (
          <div key={key}>
            <small>{key}</small>
            <b>{v}</b>
          </div>
        ))}
      </div>
    </section>
  );
}
export function Trades({ report: r, more }: { report: Report; more?: () => void }) {
  const [page, go] = useState(0);
  const size = more ? 5 : 25;
  const rows = r.trades
    .slice()
    .reverse()
    .slice(page * size, (page + 1) * size);
  return (
    <section className="panel">
      <div className="row mb-4">
        <h2>{more ? "Recent trades" : "Trade history"}</h2>
        {more ? (
          <button className="link" onClick={more}>
            View all <ArrowUpRight />
          </button>
        ) : (
          <span>{r.trades.length} fills</span>
        )}
      </div>
      <div className="tablebox">
        <table>
          <thead>
            <tr>
              {[
                "Date",
                "Symbol",
                "Side",
                "Shares",
                "Price",
                "Cost",
                "Net P&L",
                ...(more ? [] : ["Status", "Reason"]),
              ].map((k) => (
                <th key={k}>{k}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((t, i) => (
              <tr key={i}>
                <td>{t.date}</td>
                <td>
                  <b>{t.symbol}</b>
                </td>
                <td>
                  <span className={"tag " + (t.side === "buy" ? "buy" : "sell")}>{t.side}</span>
                </td>
                <td>{t.qty}</td>
                <td>{usd(t.price)}</td>
                <td>{usd(t.cost)}</td>
                <td className={tone(t.pnl)}>{usd(t.pnl)}</td>
                {!more && (
                  <>
                    <td>{t.status}</td>
                    <td>{t.reason}</td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!rows.length && <p>No fills in this run.</p>}
      {!more && r.trades.length > size && (
        <div className="row pt-4">
          <button className="secondary" disabled={!page} onClick={() => go(page - 1)}>
            Previous
          </button>
          <small>
            {page + 1} / {Math.ceil(r.trades.length / size)}
          </small>
          <button
            className="secondary"
            disabled={(page + 1) * size >= r.trades.length}
            onClick={() => go(page + 1)}
          >
            Next
          </button>
        </div>
      )}
    </section>
  );
}

export function Overview({
  report: r,
  monitor,
  risk,
}: {
  report: Report;
  monitor: () => void;
  risk: () => void;
}) {
  const { metrics: m, daily: d } = r;
  const last = d;
  const cards = [
    {
      title: "Portfolio equity",
      Icon: Wallet,
      value: usd(m.equity),
      detail: "Daily P&L",
      aux: usd(m.daily),
      tone: tone(m.daily),
      series: last.map((v) => v.equity),
    },
    {
      title: "Net return",
      Icon: ChartNoAxesCombined,
      value: pct(m.total_return, true),
      detail: "Benchmark",
      aux: pct(m.benchmark_return, true),
      tone: tone(m.benchmark_return),
      series: d.map((v) => v.benchmark),
      color: "#9990ff",
      accent: tone(m.total_return),
    },
    {
      title: "Drawdown",
      Icon: TrendingDown,
      value: pct(m.drawdown ? -m.drawdown : 0),
      detail: "Maximum",
      aux: pct(m.max_drawdown ? -m.max_drawdown : 0),
      tone: "loss",
      series: last.map((v) => -v.drawdown),
      color: "#fa7a91",
    },
    {
      title: "Sharpe ratio",
      Icon: Activity,
      value: n(m.sharpe),
      detail: "Sortino",
      aux: n(m.sortino),
      series: last.map((v) => v.rolling_sharpe),
      color: "#61a7fa",
    },
  ];
  return (
    <>
      <div className="metrics">
        {cards.map(({ Icon, title, value, series, color, detail, aux, tone, accent }) => (
          <section className="panel metric" key={title}>
            <div className="flex items-center gap-2">
              <Icon size={16} color={color || colors[0]} />
              {title}
            </div>
            <div className="row">
              <strong className={accent}>{value}</strong>
              <Spark values={series} color={color} />
            </div>
            <small>
              {detail} <span className={tone}>{aux}</span>
            </small>
          </section>
        ))}
      </div>
      <div className="gridMain">
        <Curve report={r} />
        <Allocation report={r} />
      </div>
      <div className="gridMain">
        <Trades report={r} more={monitor} />
        <Limits report={r} more={risk} />
      </div>
      <Details report={r} />
    </>
  );
}
export function Limits({ report: r, more }: { report: Report; more?: () => void }) {
  const m = r.metrics;
  const last = r.daily.at(-1)!;
  const items = [
    ["Daily loss", last.daily_loss, 0.005],
    ["Weekly loss", last.weekly_loss, 0.015],
    ["Monthly loss", last.monthly_loss, 0.03],
    ["Drawdown", m.drawdown, 0.1],
  ] as const;
  return (
    <section className="panel">
      <div className="row">
        <h2>Risk limits</h2>
        {more ? (
          <button className="link" onClick={more}>
            Details <ArrowUpRight />
          </button>
        ) : (
          <ShieldCheck size={17} />
        )}
      </div>
      {items.map(([label, v, limit]) => (
        <div key={label} className="meter">
          <div className="row">
            {label}
            <span>
              <b>{pct(v)}</b> / {pct(limit)}
            </span>
          </div>
          <div>
            <i
              style={{
                width: pct(Math.min(1, (v ?? 0) / limit)),
                background: !valid(v)
                  ? "transparent"
                  : v >= limit
                    ? "var(--loss)"
                    : v >= 0.5 * limit
                      ? "var(--amber)"
                      : "var(--mint)",
              }}
            />
          </div>
        </div>
      ))}
      <p>
        Measured at replay close. Risk state · <b>{last.state}</b>
      </p>
    </section>
  );
}
export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const resp = await fetch("/api/" + path, { ...options, cache: "no-store" });
  if (!resp.ok) {
    const problem = await resp.json().catch(() => ({}));
    throw new Error(
      typeof problem.detail === "string" ? problem.detail : "Request failed (HTTP " + resp.status + ").",
    );
  }
  return resp.json();
}
export function Risk({ report: r }: { report: Report }) {
  const [state, change] = useState<string>("Unknown"),
    [pending, set] = useState(false);
  async function request(token?: string) {
    set(true);
    try {
      const result = await api<{ halted: boolean }>(
        token ? "stop" : "status",
        token ? { method: "POST", headers: { Authorization: "Bearer " + token } } : undefined,
      );
      change(
        result.halted === true ? "Halt requested" : result.halted === false ? "No halt requested" : "Unknown",
      );
    } catch {
      change("Unconfirmed. Verify local service and authorization.");
    } finally {
      set(false);
    }
  }
  return (
    <>
      <div className="grid md:grid-cols-2 gap-4">
        <Limits report={r} />
        <section className="panel">
          <h2>Drawdown policy</h2>
          <p>
            Planned risk per trade is 0.25% of equity. Gaps, halts and failed fills can cause losses above
            policy limits.
          </p>
          {[
            ["5%", "Reduce risk"],
            ["7%", "Suspend new risk"],
            ["10%", "Trigger emergency procedure"],
          ].map(([k, v]) => (
            <div className="row py-4 border-t border-line" key={k}>
              <b>{k}</b>
              {v}
            </div>
          ))}
          <small>Historical maximum &nbsp; {pct(r.metrics.max_drawdown)}</small>
        </section>
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        <Allocation report={r} />
        <section className="panel">
          <h2 className="loss flex gap-2 items-center">
            <TriangleAlert size={20} />
            Emergency stop
          </h2>
          <p>
            Request a local paper halt. Confirm cancellations, cash and positions independently with the
            broker. This control cannot confirm exits. Live execution is disabled.
          </p>
          <div className="row py-4 border-y border-line gap-5">
            <small>Paper stop flag</small>
            <b>{state}</b>
            <button className="link" disabled={pending} onClick={() => request()}>
              Refresh
            </button>
          </div>
          <form
            autoComplete="off"
            onSubmit={(e) => {
              e.preventDefault();
              const token = String(new FormData(e.currentTarget).get("token") || "").trim();
              e.currentTarget.reset();
              if (token) void request(token);
            }}
          >
            <label className="my-5">
              Local control token
              <input
                name="token"
                type="password"
                required
                autoComplete="off"
                placeholder="Operator access only"
              />
            </label>
            <button className="danger" disabled={pending}>
              Request paper stop
            </button>
          </form>
        </section>
      </div>
    </>
  );
}
export function Monitor({ report: r }: { report: Report }) {
  const [visible, more] = useState(20);
  return (
    <>
      <section className="panel">
        <h2>Replay status</h2>
        <p>
          Local {r.source} data · {r.config.latency} session execution delay · {r.config.cost_bps} bps
          configured cost · No broker connection
        </p>
        <p>
          {r.config.lookback} sessions of configured lookback.{" "}
          {r.config.regime ? "Regime filter enabled." : "Regime filter disabled."} Expected net return
          estimates and broker errors are unavailable in offline replay.
        </p>
        <div className="flex gap-4 flex-wrap">
          {Object.entries(r.positions)
            .filter(([, q]) => q > 0)
            .map(([s, q]) => (
              <span key={s}>
                <b>{s}</b> · {q} shares
              </span>
            ))}
          {!Object.values(r.positions).some((q) => q > 0) && "No positions held at replay close."}
        </div>
      </section>
      <Trades report={r} />
      <section className="panel">
        <h2>Order log</h2>
        {r.orders?.length ? (
          <>
            <div className="tablebox mt-4">
              <table>
                <thead>
                  <tr>
                    {Object.keys(r.orders[0]).map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {r.orders
                    .slice(-visible)
                    .reverse()
                    .map((o, i) => (
                      <tr key={i}>
                        {Object.keys(r.orders[0]).map((k) => (
                          <td key={k}>{String(o[k] ?? "—")}</td>
                        ))}
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
            {visible < r.orders.length && (
              <button className="link" onClick={() => more(visible + 50)}>
                More orders
              </button>
            )}
          </>
        ) : (
          <p>No replay orders.</p>
        )}
      </section>
    </>
  );
}
export function Profitability({ report: r }: { report: Report }) {
  const [capital, change] = useState(r.config.capital);
  const targets = [1000, 3000, 5000];
  return (
    <>
      <section className="panel">
        <div className="row gap-2 flex-wrap">
          <h2>Monthly profit targets</h2>
          <select value={capital} aria-label="Starting HKD" onChange={(e) => change(+e.target.value)}>
            {capitals.map((k) => (
              <option key={k} value={k}>
                HKD {n(k, 0)}
              </option>
            ))}
          </select>
        </div>
        <p>
          {usd((capital * (1 - entryCost)) / fx)} invested at HKD {fx} per USD after a 25 bps entry charge.
          Fixed exchange rate and 25 bps to repatriate profits. Targets reflect compound equivalents without
          withdrawals.
        </p>
        <div className="tablebox">
          <table>
            <thead>
              <tr>
                <th>HKD target</th>
                <th>Monthly return</th>
                <th>Annual equivalent</th>
                <th>Replay months clearing target</th>
              </tr>
            </thead>
            <tbody>
              {targets.map((t) => (
                <tr key={t}>
                  <td>{n(t, 0)}</td>
                  <td>{pct(t / (capital * (1 - entryCost) ** 2))}</td>
                  <td>{pct(annualTarget(capital, t))}</td>
                  <td>
                    {capital !== r.config.capital
                      ? "Re-run at this capital"
                      : r.monthly.filter((m) => m.return * capital * (1 - entryCost) ** 2 >= t).length +
                        " / " +
                        r.monthly.length}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="amber">
          A 10% drawdown target can be exceeded. Monthly observations from this replay exclude changes to
          principal in this calculation and cannot establish future income probabilities.
        </p>
      </section>
      <section className="panel">
        <h2>Monthly HKD equivalents</h2>
        <p>Based on assumed net annual returns. No income is guaranteed.</p>
        <div className="tablebox">
          <table>
            <thead>
              <tr>
                <th>Annual rate</th>
                {capitals.map((k) => (
                  <th key={k}>HKD {n(k, 0)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[0.05, 0.1, 0.15, 0.2, 0.24, 0.3].map((v) => (
                <tr key={v}>
                  <td>{pct(v, false, 0)}</td>
                  {capitals.map((k) => (
                    <td className={capital === k ? "gain" : ""} key={k}>
                      {n(scenario(k, v))}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <Details report={r} />
    </>
  );
}
