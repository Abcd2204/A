import { useEffect, useRef, useState, useId } from "react";
import { type Report, date, usd, pct, valid } from "./types";
import { Expand, Shrink } from "lucide-react";
const mint = "#3be5ba",
  violet = "#a391ff";
export function Spark({ values, color = mint }: { values: (number | null)[]; color?: string }) {
  const id = useId(),
    vs = values.filter(valid);
  if (vs.length < 2) return null;
  const lo = Math.min(...vs),
    span = Math.max(...vs) - lo;
  const line = vs
    .map(
      (y, i) =>
        (i ? "L" : "M") +
        ((i * 100) / (vs.length - 1)).toFixed(2) +
        " " +
        (span ? 34 - (32 * (y - lo)) / span : 18).toFixed(2),
    )
    .join("");
  return (
    <svg className="spark" viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden>
      <defs>
        <linearGradient id={id} x2="0" y2="1">
          <stop stopColor={color} stopOpacity=".35" />
          <stop offset="1" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path fill={"url(#" + id + ")"} d={line + " L100 40H0Z"} />
      <path d={line} fill="none" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  );
}
export function Curve({ report }: { report: Report }) {
  const [range, choose] = useState("All"),
    [focus, pick] = useState<number>(),
    [expanded, expand] = useState(false);
  const [benchmark, show] = useState(true);
  const ref = useRef<HTMLDivElement>(null);
  const [width, resize] = useState(800);
  useEffect(() => {
    const o = new ResizeObserver(([e]) => resize(e.contentRect.width));
    o.observe(ref.current!);
    function close(e: KeyboardEvent) {
      if (e.key === "Escape") expand(false);
    }
    window.addEventListener("keydown", close);
    return () => {
      o.disconnect();
      window.removeEventListener("keydown", close);
    };
  }, []);
  const last = report.daily.at(-1)!,
    since = new Date(last.date);
  if (range === "YTD") since.setUTCMonth(0, 1);
  else since.setUTCMonth(since.getUTCMonth() - (range === "1Y" ? 12 : parseInt(range) || 1), 1);
  const days = range === "All" ? report.daily : report.daily.filter((d) => new Date(d.date) >= since);
  const values = days.flatMap((d) => (benchmark ? [d.equity, d.benchmark] : [d.equity])).filter(valid);
  const lo = Math.min(...values),
    hi = Math.max(...values);
  const rough = (hi - lo || hi * 0.02) / 4,
    mag = 10 ** Math.floor(Math.log10(rough));
  const tick = ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((t) => t * mag >= rough) ?? 10) * mag;
  const bottom = Math.floor(lo / tick - 0.08) * tick,
    top = Math.ceil(hi / tick + 0.08) * tick;
  const height = expanded ? window.innerHeight - 190 : width < 525 ? 205 : 246;
  const left = 60,
    right = width - 20;
  const x = (i: number) => left + (i * (right - left)) / Math.max(days.length - 1, 1);
  const y = (v: number) => 8 + ((top - v) * (height - 18)) / (top - bottom);
  const path = (key: "equity" | "benchmark") =>
    days.map((d, i) => (i ? "L" : "M") + x(i).toFixed(2) + " " + y(d[key]).toFixed(2)).join("");
  const i = Math.min(focus ?? days.length - 1, days.length - 1),
    current = days[i];
  const intervals = Math.max(2, Math.floor((right - left) / 113));
  const paused = days.findIndex((d) => d.state === "pause" || d.state === "emergency");
  const maxDD = Math.max(0.01, ...days.map((d) => d.drawdown));
  return (
    <section className={"panel chart " + (expanded ? "expanded" : "")}>
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h2>Equity curve</h2>
        <div className="flex items-center gap-2">
          <div className="segments">
            {["1M", "3M", "6M", "YTD", "1Y", "All"].map((r) => (
              <button
                className={range === r ? "active" : ""}
                key={r}
                onClick={() => {
                  choose(r);
                  pick(undefined);
                }}
              >
                {r}
              </button>
            ))}
          </div>
          <button className="icon" aria-label="Toggle expanded chart" onClick={() => expand(!expanded)}>
            {expanded ? <Shrink /> : <Expand />}
          </button>
        </div>
      </div>
      <div className="legend">
        <span>
          <i style={{ background: mint }} />
          Net equity
        </span>
        <button
          title="Toggle passive benchmark"
          onClick={() => show(!benchmark)}
          className={benchmark ? "" : "muted line-through"}
        >
          <i style={{ background: violet }} />
          Risk-targeted SPY
        </button>
      </div>
      <div ref={ref} className="relative">
        <svg
          width="100%"
          height={height + 98}
          aria-label="Portfolio equity in USD and drawdown"
          style={{ touchAction: "pan-y" }}
          onPointerMove={(e) =>
            pick(
              Math.min(
                days.length - 1,
                Math.max(
                  0,
                  Math.round(
                    ((e.clientX - e.currentTarget.getBoundingClientRect().left - left) * (days.length - 1)) /
                      (right - left),
                  ),
                ),
              ),
            )
          }
          onPointerLeave={() => pick(undefined)}
        >
          <defs>
            <linearGradient id="aqua" x2="0" y2="1">
              <stop stopColor={mint} stopOpacity=".27" />
              <stop offset="1" stopColor={mint} stopOpacity=".008" />
            </linearGradient>
          </defs>
          {Array.from({ length: Math.round((top - bottom) / tick) + 1 }, (_, k) => {
            const v = top - tick * k;
            return (
              <g key={k}>
                <path d={"M" + left + " " + y(v) + " H" + right} stroke="#293340" strokeDasharray="3 4" />
                <text y={y(v) + 4} x={0}>
                  {usd(v, tick < 5 ? 2 : 0)}
                </text>
              </g>
            );
          })}
          {benchmark && (
            <path d={path("benchmark")} stroke={violet} strokeWidth="1.65" opacity=".88" fill="none" />
          )}
          <path
            d={path("equity") + " L" + x(days.length - 1) + " " + height + " H" + left + " Z"}
            fill="url(#aqua)"
          />
          <path d={path("equity")} stroke={mint} strokeWidth="2" strokeLinejoin="round" fill="none" />
          <text x="0" y={height + 22}>
            DD
          </text>
          <text x="0" y={height + 62}>
            {pct(-maxDD, false, 1)}
          </text>
          <path d={"M" + left + " " + (height + 18) + "H" + right} stroke="#34404c" />
          <path
            d={
              "M" +
              left +
              " " +
              (height + 18) +
              days.map((d, j) => "L" + x(j) + " " + (height + 18 + (d.drawdown / maxDD) * 42)).join("") +
              " V" +
              (height + 18) +
              "Z"
            }
            fill="#fa7a91"
            stroke="#fa7a91"
            strokeWidth="1"
            fillOpacity=".23"
          />
          {Array.from({ length: intervals + 1 }, (_, k) => {
            const j = Math.round(((days.length - 1) * k) / intervals);
            return (
              <text
                key={k}
                x={x(j)}
                y={height + 90}
                textAnchor={k === 0 ? "start" : k === intervals ? "end" : "middle"}
              >
                {date(days[j].date, days.length < 125)}
              </text>
            );
          })}
          {paused >= 0 && (
            <g>
              <path
                d={"M" + x(paused) + " 16 V" + (height + 63)}
                stroke="#f7be63"
                strokeDasharray="4 5"
                opacity=".53"
              />
              <text
                x={x(paused) + (paused > days.length / 2 ? -7 : 7)}
                y={17}
                textAnchor={paused > days.length / 2 ? "end" : "start"}
                style={{ fill: "#f7be63" }}
              >
                Risk pause · {date(days[paused].date)}
              </text>
            </g>
          )}
          {focus != null && (
            <path d={"M" + x(i) + " 0 V" + (height + 63)} stroke="#8696ad" strokeDasharray="4 4" />
          )}
          <circle cx={x(i)} cy={y(current.equity)} r="7" fill={mint} opacity=".2" />
          <circle cx={x(i)} cy={y(current.equity)} r="3.7" fill={mint} />
        </svg>
        {focus != null && (
          <div
            className="tooltip"
            style={{ left: Math.min(Math.max(0, x(i) > width / 2 ? x(i) - 197 : x(i) + 15), width - 176) }}
          >
            <strong>
              {date(current.date)} · {current.state}
            </strong>
            <div>
              Net equity <b className="gain">{usd(current.equity)}</b>
            </div>
            {benchmark && (
              <div>
                Passive <b style={{ color: violet }}>{usd(current.benchmark)}</b>
              </div>
            )}
            <div>
              Drawdown <b className="loss">{pct(current.drawdown)}</b>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
