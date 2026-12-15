import { useState } from "react";
import { Scale, Play } from "lucide-react";
import { type Report, n, usd, pct, tone, valid } from "./types";
import { api } from "./api";

type Band = [number, number];
type Monthly = {
  mean_net_hkd: number;
  p05_p95_net_hkd: Band;
  annualized_cashflow_ratio: number | null;
  loss_probability: number;
  target_probability: Record<string, number>;
  p05_p95_path_hit_fraction: Record<string, Band>;
};
type Simulation = {
  decision: string;
  reason: string;
  limitations: string[];
  rules: {
    name: string;
    version: number;
    nominal_usd: number;
    daily_loss_usd: number;
    trader_share: number;
    target_usd: number;
    minimum_trading_days: number;
    maximum_evaluation_sessions: number;
    evaluation_fee_usd: number;
    subscription_usd: number;
    reset_fee_usd: number;
    max_resets: number;
  };
  simulation: {
    paths: number;
    horizon: number;
    block: number;
    sessions: number;
    seed: number;
    hkd_per_usd: number;
    fx_bps: number;
  };
  initial_loss_budget_usd: number;
  pass_probability: number;
  termination_probability: number;
  payout_probability: number;
  awaiting_evaluation_at_horizon_probability: number;
  mean_sessions_to_pass_if_passed: number | null;
  expected_evaluation_cost_usd: number;
  expected_total_fees_usd: number;
  expected_net_payout_usd: number;
  expected_net_payout_hkd: number;
  p05_p95_net_payout_usd: Band;
  monthly: Monthly;
  personal: Record<string, Monthly>;
};
const targets = ["1000", "3000", "5000"];
function ScenarioTable({ s }: { s: Simulation }) {
  const rows: [string, Monthly][] = [
    ["Prop programme", s.monthly],
    ...Object.entries(s.personal).map(([k, m]): [string, Monthly] => ["HKD " + n(+k, 0), m]),
  ];
  return (
    <>
      <h2 className="mt-7">Monthly outcomes vs personal capital</h2>
      <p>
        Each 21-session month compares net programme cash flows with changes in personal liquidation value.
        The same net return paths are scaled to each capital amount. Target columns show the fraction of
        months earning at least that amount.
      </p>
      <div className="tablebox">
        <table>
          <thead>
            <tr>
              <th>Scenario</th>
              <th>Mean HKD</th>
              <th>5th – 95th percentile HKD</th>
              <th>Loss</th>
              {targets.map((t) => (
                <th key={t}>HKD {n(+t, 0)}</th>
              ))}
              <th>Cash flow ratio</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, v]) => (
              <tr key={label}>
                <td>
                  <b>{label}</b>
                </td>
                <td className={tone(v.mean_net_hkd)}>{n(v.mean_net_hkd)}</td>
                <td>{v.p05_p95_net_hkd.map((k) => n(k)).join(" to ")}</td>
                <td>{pct(v.loss_probability)}</td>
                {targets.map((t) => (
                  <td key={t}>{pct(v.target_probability[t])}</td>
                ))}
                <td>{n(v.annualized_cashflow_ratio)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <small>
        Cash flow ratio equals mean monthly net HKD divided by its standard deviation, annualized by √12.
      </small>
      <details className="mt-5">
        <summary>Uncertainty in monthly target frequencies</summary>
        <p>
          5th to 95th percentiles across paths for each target. These ranges describe variation within the
          simulation.
        </p>
        <div className="tablebox">
          <table>
            <thead>
              <tr>
                <th>Scenario</th>
                {targets.map((t) => (
                  <th key={t}>HKD {n(+t, 0)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, v]) => (
                <tr key={label}>
                  <td>{label}</td>
                  {targets.map((t) => (
                    <td key={t}>{v.p05_p95_path_hit_fraction[t].map((k) => pct(k)).join(" to ")}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
function Outcome({ result: s }: { result: Simulation }) {
  const rules = s.rules,
    model = s.simulation;
  const time = s.mean_sessions_to_pass_if_passed;
  const headline = [
    ["Initial loss budget", usd(s.initial_loss_budget_usd)],
    ["Pass frequency", pct(s.pass_probability)],
    ["Termination frequency", pct(s.termination_probability)],
    ["Any payout", pct(s.payout_probability)],
    ["Mean net payout", "HKD " + n(s.expected_net_payout_hkd)],
    ["Daily loss limit", usd(rules.daily_loss_usd)],
    ["Sessions to pass¹", valid(time) ? n(time, 1) : "No passes"],
    ["Pending at horizon", pct(s.awaiting_evaluation_at_horizon_probability)],
    ["Mean evaluation cost", usd(s.expected_evaluation_cost_usd)],
    ["Mean total fees", usd(s.expected_total_fees_usd)],
  ];
  return (
    <>
      <div className="alert flex-wrap" role="status">
        <strong className="loss">{s.decision}</strong> {s.reason}
      </div>
      <p>
        {rules.name} v{rules.version} · {usd(rules.nominal_usd, 0)} nominal · {model.paths} bootstrap paths ·{" "}
        {model.horizon} sessions per path · {model.block}-session blocks
      </p>
      <div className="details">
        {headline.map(([label, v]) => (
          <div key={label}>
            <small>{label}</small>
            <b>{v}</b>
          </div>
        ))}
      </div>
      <p>
        ¹ Time to pass includes successful paths only. Both passing and termination can occur on one path. A
        gross payout can still leave a net loss.
      </p>
      <p>
        After all fees and FX, the 5th to 95th percentile of net payouts across the full horizon is{" "}
        {s.p05_p95_net_payout_usd.map((v) => usd(v)).join(" to ")} in USD equivalents. Frequencies describe
        simulated outcomes only.
      </p>
      <ScenarioTable s={s} />
      <details className="mt-3">
        <summary>Rules and data limitations</summary>
        <p>
          Profit target {usd(rules.target_usd)} · Minimum {rules.minimum_trading_days} trading days ·
          Evaluation expires at {rules.maximum_evaluation_sessions} sessions · Trader split{" "}
          {pct(rules.trader_share)}
        </p>
        <p>
          Entry fee {usd(rules.evaluation_fee_usd)} · Subscription {usd(rules.subscription_usd)} each 21
          sessions · Up to {rules.max_resets} resets at {usd(rules.reset_fee_usd)} each
        </p>
        <p>
          {model.sessions} input sessions · Seed {model.seed} · HKD {model.hkd_per_usd} per USD ·{" "}
          {model.fx_bps} bps FX cost
        </p>
        {s.limitations.map((w) => (
          <p key={w}>{w}</p>
        ))}
      </details>
    </>
  );
}
export function PropSimulation({ report }: { report: Report }) {
  const [result, show] = useState<Simulation>();
  const [busy, setBusy] = useState(false);
  const [failed, fail] = useState("");
  async function simulate() {
    fail("");
    setBusy(true);
    try {
      const response = await api<Simulation>("prop/" + encodeURIComponent(report.id), { method: "POST" });
      show(response);
    } catch (e) {
      fail(e instanceof Error ? e.message : "Simulation unavailable.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel prop-sim">
      <div className="row gap-4 flex-wrap">
        <h2 className="flex gap-2 items-center">
          <Scale className="gain" size={18} />
          Prop firm simulator
        </h2>
        {result ? (
          <button className="link" onClick={() => show(undefined)}>
            Hide results
          </button>
        ) : (
          <button className="primary" disabled={busy || report.source !== "synthetic"} onClick={simulate}>
            <Play />
            {busy ? "Simulating…" : "Simulate evaluation"}
          </button>
        )}
      </div>
      <p>
        Hypothetical rules applied to the selected synthetic replay. The nominal balance is a sizing
        reference. Loss limits determine the risk budget. No accounts, purchases or orders are involved.
      </p>
      {failed && (
        <div className="alert" role="alert">
          {failed}
        </div>
      )}
      {result && <Outcome result={result} />}
      <small className="block mt-4">
        See <code>docs/prop.md</code> in the repository for versioned assumptions and the historical research
        workflow.
      </small>
    </section>
  );
}
