import { api } from "./api";
import { useEffect, useRef, useState } from "react";
import Plotly from "plotly.js-basic-dist-min";
import { type Report, type Snapshot, names, correlation, pct, n, valid } from "./types";
import { Curve } from "./Curve";
import { Details } from "./Panels";

function Plot({
  title,
  trace,
  xPct = false,
  yPct = false,
}: {
  title: string;
  trace: object;
  xPct?: boolean;
  yPct?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = ref.current!;
    const axis = { gridcolor: "#28313f", linecolor: "#364051", zerolinecolor: "#505b6e", automargin: true };
    Plotly.newPlot(
      node,
      [trace],
      {
        margin: { t: 14, r: 20, b: 38, l: 52 },
        height: 250,
        autosize: true,
        font: { family: "Inter Variable, sans-serif", size: 11, color: "#9faec4" },
        paper_bgcolor: "transparent",
        plot_bgcolor: "transparent",
        xaxis: { ...axis, tickformat: xPct ? ".1%" : undefined },
        yaxis: { ...axis, tickformat: yPct ? ".1%" : undefined },
      },
      { displayModeBar: false, scrollZoom: false },
    );
    const observer = new ResizeObserver(() => {
      if (node.clientWidth) Plotly.Plots.resize(node);
    });
    observer.observe(node);
    return () => {
      observer.disconnect();
      Plotly.purge(node);
    };
  }, [trace, xPct, yPct]);
  return (
    <section className="panel">
      <h2>{title}</h2>
      <div className="mt-3 overflow-hidden" ref={ref} />
    </section>
  );
}
function Matrix({
  x,
  y,
  values,
  ratio = false,
}: {
  x: string[];
  y: string[];
  values: (number | null)[][];
  ratio?: boolean;
}) {
  return (
    <div className="tablebox mt-4">
      <table className="heat">
        <thead>
          <tr>
            <th />
            {x.map((v, i) => (
              <th key={i}>{v}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {values.map((row, i) => (
            <tr key={i}>
              <td>{y[i]}</td>
              {row.map((v, j) => (
                <td
                  key={j}
                  style={{
                    background: valid(v)
                      ? "rgba(" +
                        (v < 0 ? "255,91,125," : "35,213,174,") +
                        Math.min(0.56, 0.075 + Math.abs(v) * (ratio ? 0.5 : 8)) +
                        ")"
                      : "transparent",
                  }}
                >
                  {ratio ? n(v) : pct(v, false, 1)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export default function Analytics({ report: r, history }: { report: Report; history: Snapshot[] }) {
  const [others, add] = useState<Report[]>([]);
  const [error, setError] = useState("");
  const c = r.config;
  const matches = history.filter(
    (h) =>
      h.status === "complete" &&
      h.id !== r.id &&
      h.config.start === c.start &&
      h.config.end === c.end &&
      h.config.capital === c.capital &&
      (!h.source || h.source === r.source),
  );
  const runs = [r, ...matches];
  const sensitivity = runs.filter(
    ({ config: s }) =>
      s.strategy === c.strategy &&
      s.latency === c.latency &&
      s.regime === c.regime &&
      s.symbols.slice().sort().join() === c.symbols.slice().sort().join(),
  );
  const lookbacks = [...new Set(sensitivity.map((v) => v.config.lookback))].sort((a, b) => a - b);
  const costs = [...new Set(sensitivity.map((v) => v.config.cost_bps))].sort((a, b) => a - b);
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const years = [...new Set(r.monthly.map((m) => m.month.slice(0, 4)))];
  const returns = r.daily.slice(1).map((d, i) => d.equity / r.daily[i].equity - 1);
  const bin = Math.max(0.0005, Math.max(...returns.map(Math.abs)) / 10);
  const counts = new Map<number, number>();
  for (const v of returns) {
    const k = (Math.floor(v / bin) + 0.5) * bin;
    counts.set(k, (counts.get(k) || 0) + 1);
  }
  const selected = [r, ...others];
  const labels = selected.map((h) => h.config.strategy + " · " + h.id.slice(0, 6));
  return (
    <>
      <Curve report={r} />
      <Details report={r} />
      <section className="panel">
        <h2>Monthly returns</h2>
        <Matrix
          x={months}
          y={years}
          values={years.map((y) =>
            months.map(
              (_, m) =>
                r.monthly.find((v) => v.month === y + "-" + String(m + 1).padStart(2, "0"))?.return ?? null,
            ),
          )}
        />
      </section>
      <div className="grid md:grid-cols-2 gap-4">
        <Plot
          title="Daily return distribution"
          trace={{
            type: "bar",
            x: [...counts.keys()],
            y: [...counts.values()],
            width: bin * 0.9,
            marker: { color: [...counts.keys()].map((v) => (v < 0 ? "#fb788f" : "#3be5ba")) },
          }}
          xPct
        />
        <Plot
          title="Rolling Sharpe ratio"
          trace={{
            type: "scatter",
            mode: "lines",
            x: r.daily.map((d) => d.date),
            y: r.daily.map((d) => d.rolling_sharpe),
            line: { color: "#a391ff", width: 1.6 },
          }}
        />
        <Plot
          title="Annualized volatility vs net return"
          xPct
          yPct
          trace={{
            type: "scatter",
            mode: "markers",
            x: runs.map((s) => s.metrics.volatility),
            y: runs.map((s) => s.metrics.total_return),
            text: runs.map((s) => names[s.config.strategy] + " · " + s.id.slice(0, 6)),
            marker: { size: 11, color: runs.map((_, i) => (i ? "#a391ff" : "#3be5ba")) },
          }}
        />
        <section className="panel">
          <h2>Parameter sensitivity</h2>
          <p>Net return by lookback and cost. Run matching experiments in the lab to populate more cells.</p>
          <Matrix
            x={lookbacks.map((v) => v + " days")}
            y={costs.map((v) => v + " bps")}
            values={costs.map((bps) =>
              lookbacks.map(
                (k) =>
                  sensitivity.find((h) => h.config.cost_bps === bps && h.config.lookback === k)?.metrics
                    .total_return ?? null,
              ),
            )}
          />
        </section>
      </div>
      <section className="panel">
        <h2>Strategy correlations</h2>
        <p>
          Daily net returns for completed runs with matching dates and capital. Compare up to five additional
          runs.
        </p>
        <div className="flex gap-3 items-center flex-wrap">
          <select
            aria-label="Add comparison run"
            value=""
            disabled={others.length >= 5 || !matches.length}
            onChange={async (e) => {
              const id = e.target.value;
              if (!id) return;
              try {
                const data = await api<Report>("history/" + encodeURIComponent(id));
                if (data.source !== r.source) throw Error("Choose a run from the same data source.");
                add((prev) => (prev.some((v) => v.id === id) || prev.length >= 5 ? prev : [...prev, data]));
                setError("");
              } catch (err) {
                setError(String(err));
              }
            }}
          >
            <option value="">{matches.length ? "Choose a run" : "No matching runs"}</option>
            {matches.map((s) => (
              <option key={s.id} value={s.id}>
                {names[s.config.strategy]} · {s.id.slice(0, 6)}
              </option>
            ))}
          </select>
          <button className="link" onClick={() => add([])}>
            Clear comparisons
          </button>
          {error && <span className="loss">{error}</span>}
        </div>
        <Matrix
          x={labels}
          y={labels}
          values={selected.map((a) => selected.map((b) => correlation(a.daily, b.daily)))}
          ratio
        />
      </section>
    </>
  );
}
