import {
  type Config,
  type Snapshot,
  universe,
  capitals,
  names,
  n,
  pct,
  tone,
  usd,
  entryCost,
  fx,
} from "./types";
import { Play, SlidersHorizontal } from "lucide-react";
import { useState } from "react";

export function Lab({
  config,
  locked,
  history,
  run,
  load,
  busy,
}: {
  config: Config;
  locked: boolean;
  history: Snapshot[];
  run: (c: Config) => void;
  load: (id: string) => void;
  busy: boolean;
}) {
  const [c, edit] = useState(config);
  const set = (fields: Partial<Config>) => edit({ ...c, ...fields });
  const numeric = (key: "lookback" | "latency" | "cost_bps", label: string, min: number, max: number) => (
    <label>
      {label}
      <input
        type="number"
        min={min}
        max={max}
        step={key === "cost_bps" ? 0.1 : 1}
        value={Number.isNaN(c[key]) ? "" : c[key]}
        required
        onChange={(e) => set({ [key]: e.target.valueAsNumber })}
      />
    </label>
  );
  return (
    <>
      <form
        className="panel lab"
        onSubmit={(e) => {
          e.preventDefault();
          run(c);
        }}
      >
        <div className="row">
          <h2 className="flex items-center gap-2">
            <SlidersHorizontal size={17} />
            Experiment settings
          </h2>
          <span className="amber">{locked ? "Fixed historical split" : "Synthetic only"}</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mt-6">
          <label>
            Strategy
            <select
              value={c.strategy}
              onChange={(e) => set({ strategy: e.target.value as Config["strategy"] })}
            >
              {Object.entries(names).map(([id, label]) => (
                <option value={id} key={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Initial capital
            <select value={c.capital} onChange={(e) => set({ capital: +e.target.value })}>
              {capitals.map((v) => (
                <option value={v} key={v}>
                  HKD {n(v, 0)} · {usd((v * (1 - entryCost)) / fx, 0)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Start date
            <input
              required
              min="2010-01-01"
              max={c.end}
              type="date" disabled={locked}
              value={c.start}
              onChange={(e) => set({ start: e.target.value })}
            />
          </label>
          <label>
            End date
            <input
              required
              min={c.start}
              max="2025-12-31"
              type="date" disabled={locked}
              value={c.end}
              onChange={(e) => set({ end: e.target.value })}
            />
          </label>
          {numeric("lookback", "Lookback (sessions)", 5, 252)}
          {numeric("cost_bps", "One-way cost (bps)", 0, 100)}
          {numeric("latency", "Latency (sessions)", 1, 5)}
          <label>
            Regime filter
            <select value={String(c.regime)} onChange={(e) => set({ regime: e.target.value === "true" })}>
              <option value="false">Off</option>
              <option value="true">On</option>
            </select>
          </label>
        </div>
        <div className="row mt-6">
          <span>Instruments ({c.symbols.length})</span>
          <button
            type="button"
            className="link"
            onClick={() => set({ symbols: c.symbols.length === universe.length ? [] : universe })}
          >
            {c.symbols.length === universe.length ? "Clear" : "Select all"}
          </button>
        </div>
        <div className="flex flex-wrap gap-2 my-3">
          {universe.map((s) => {
            const chosen = c.symbols.includes(s);
            return (
              <button
                className="choice"
                key={s}
                type="button"
                aria-pressed={chosen}
                onClick={() =>
                  set({ symbols: chosen ? c.symbols.filter((sym) => sym !== s) : [...c.symbols, s] })
                }
              >
                {s}
              </button>
            );
          })}
        </div>
        <div className="row gap-4 mt-5 flex-wrap">
          <small>HKD 7.80 per USD · 25 bps FX entry · Delayed fills · Long only</small>
          <button className="primary" disabled={!c.symbols.length || busy}>
            <Play />
            {busy ? "Running…" : "Run backtest"}
          </button>
        </div>
      </form>
      <section className="panel">
        <h2>Experiment history</h2>
        <p>Review net performance and open a completed run for detailed analytics.</p>
        <div className="tablebox">
          <table>
            <thead>
              <tr>
                {[
                  "Run",
                  "Strategy",
                  "Period",
                  "HKD",
                  "Lookback",
                  "Cost",
                  "Net return",
                  "Max DD",
                  "Sharpe",
                  "Status",
                  "",
                ].map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {history.map((h) => (
                <tr key={h.id}>
                  <td>{h.id.slice(0, 7)}</td>
                  <td>
                    <b>{names[h.config.strategy]}</b>
                  </td>
                  <td>
                    {h.config.start} – {h.config.end}
                  </td>
                  <td>{n(h.config.capital, 0)}</td>
                  <td>{h.config.lookback}</td>
                  <td>{h.config.cost_bps} bps</td>
                  <td className={tone(h.metrics?.total_return)}>{pct(h.metrics?.total_return, true)}</td>
                  <td>{pct(h.metrics?.max_drawdown)}</td>
                  <td>{n(h.metrics?.sharpe)}</td>
                  <td>{h.status}</td>
                  <td>
                    <div className="flex gap-3">
                      <button
                        type="button"
                        className="link"
                        onClick={() => {
                          edit(h.config);
                          window.scrollTo(0, 0);
                        }}
                      >
                        Copy
                      </button>
                      {h.status === "complete" && (
                        <button type="button" className="link" disabled={busy} onClick={() => load(h.id)}>
                          Open
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!history.length && <p>No saved experiments in the registry.</p>}
      </section>
    </>
  );
}
