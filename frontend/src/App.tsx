import { api } from "./api";
import { lazy, Suspense, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutGrid,
  FlaskConical,
  ChartNoAxesCombined,
  ShieldCheck,
  Radio,
  Calculator,
  Plus,
  CalendarDays,
  ChevronDown,
  Database,
  ArrowDownToLine,
  LoaderCircle,
  Menu,
  X,
  AlertTriangle,
  Check,
} from "lucide-react";
import "@fontsource-variable/inter/wght.css";
import "./theme.css";
import { names, type Report, type Snapshot, type Config, date } from "./types";
import { Overview, Risk, Profitability, Monitor } from "./Panels";
import { Lab } from "./Lab";
const Analytics = lazy(() => import("./Analytics"));

const tabs = [
  ["Overview", LayoutGrid, "Portfolio overview"],
  ["Research Lab", FlaskConical, "Research Lab"],
  ["Analytics", ChartNoAxesCombined, "Performance analytics"],
  ["Profitability", Calculator, "Profitability analysis"],
  ["Risk", ShieldCheck, "Risk management"],
  ["Monitor", Radio, "Trading monitor"],
] as const;
const hash = () =>
  Math.max(
    0,
    tabs.findIndex(([label]) => "#" + label.toLowerCase().split(" ")[0] === location.hash),
  );
function App() {
  const [tab, choose] = useState(hash),
    [r, update] = useState<Report>(),
    [history, save] = useState<Snapshot[]>([]);
  const [busy, wait] = useState(true),
    [error, fail] = useState(""),
    [menu, open] = useState(false),
    [config, show] = useState(false);
  function go(i: number) {
    location.hash = tabs[i][0].toLowerCase().split(" ")[0];
    open(false);
    show(false);
    window.scrollTo(0, 0);
  }
  async function refresh() {
    try {
      save(await api<Snapshot[]>("history"));
    } catch {
      fail("Experiment registry unavailable.");
    }
  }
  async function load(input?: Config | string) {
    fail("");
    wait(true);
    try {
      const report = await (typeof input === "string"
        ? api<Report>("history/" + encodeURIComponent(input))
        : input
          ? api<Report>("run", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(input),
            })
          : api<Report>("demo"));
      if (!report?.daily?.length || !report?.metrics) throw Error("No replay sessions to display.");
      update(report);
      if (input) go(0);
    } catch (e) {
      fail(e instanceof Error ? e.message : "Unable to load replay.");
      window.scrollTo(0, 0);
    } finally {
      wait(false);
      void refresh();
    }
  }
  useEffect(() => {
    const onHash = () => choose(hash());
    window.addEventListener("hashchange", onHash);
    void load();
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  useEffect(() => {
    document.title = tabs[tab][2] + " · QuantFlow";
  }, [tab]);
  function download() {
    const a = document.createElement("a");
    const url = URL.createObjectURL(new Blob([JSON.stringify(r)], { type: "application/json" }));
    a.href = url;
    a.download = "QuantFlow-" + r?.id + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <>
      <header>
        <div className="wrap">
          <a href="#overview" className="brand" onClick={() => go(0)}>
            <img src="/logo.svg" alt="" />
            QuantFlow<span>V3</span>
          </a>
          <nav className={menu ? "open" : ""}>
            {tabs.map(([label, Icon], i) => (
              <button className={i === tab ? "selected" : ""} key={label} onClick={() => go(i)}>
                <Icon />
                {label}
              </button>
            ))}
          </nav>
          <div className="flex gap-3 items-center">
            <div className="offline">
              <i />
              Offline simulation
            </div>
            <button
              className="menu icon"
              aria-label="Navigation"
              aria-expanded={menu}
              onClick={() => open(!menu)}
            >
              {menu ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        {error && (
          <div role="alert" className="alert">
            <AlertTriangle size={18} />
            {error}
            {!r && (
              <button className="link" onClick={() => load()}>
                Retry
              </button>
            )}
          </div>
        )}
        {busy && (
          <div role="status" className="flex items-center gap-3 py-8">
            <LoaderCircle className="animate-spin gain" />
            Running offline replay…
          </div>
        )}
        {r && (
          <>
            <div className="heading">
              <div>
                <div className="flex gap-3 items-center flex-wrap">
                  <h1>{tabs[tab][2]}</h1>
                  <span className="source">
                    <Database />
                    {r.source.charAt(0).toUpperCase() + r.source.slice(1)} data
                  </span>
                </div>
                <div className="context">
                  <button title="Run configuration" onClick={() => show(!config)}>
                    {names[r.config.strategy]} <ChevronDown size={14} />
                  </button>
                  <span>
                    <CalendarDays size={14} />
                    {r.phase==="validation" ? "Validation · " : ""}{date(r.daily[0].date)} – {date(r.daily[r.daily.length-1].date)}
                  </span>
                </div>
              </div>
              <div className="flex gap-2.5">
                <button className="secondary" onClick={download}>
                  <ArrowDownToLine />
                  Export
                </button>
                {tab !== 1 && (
                  <button className="primary" onClick={() => go(1)}>
                    <Plus />
                    New backtest
                  </button>
                )}
              </div>
            </div>
            {config && (
              <section className="panel">
                <h2>Run configuration</h2>
                <p>
                  Run {r.id} · {r.config.lookback} session lookback · {r.config.cost_bps} bps one way ·{" "}
                  {r.config.latency} session delay · Regime {r.config.regime ? "on" : "off"} · HKD{" "}
                  {r.config.capital}
                </p>
                <b>{r.config.symbols.join(" · ")}</b>
              </section>
            )}
            <div className="stack" key={r.id}>
              {tab === 0 ? (
                <Overview report={r} monitor={() => go(5)} risk={() => go(4)} />
              ) : tab === 1 ? (
                <Lab locked={r.phase==="validation"} config={r.config} busy={busy} run={load} load={load} history={history} />
              ) : tab === 2 ? (
                <Suspense fallback={<p>Loading charts…</p>}>
                  <Analytics report={r} history={history} />
                </Suspense>
              ) : tab === 3 ? (
                <Profitability report={r} />
              ) : tab === 4 ? (
                <Risk report={r} />
              ) : (
                <Monitor report={r} />
              )}
            </div>
            <footer>
              <span>
                <Check size={14} />
                Offline replay · USD unless specified
              </span>
              <b>{r.verdict}</b>{" "}
              {r.source === "synthetic"
                ? "Synthetic results provide no evidence of profitability."
                : "Past results cannot establish future income."}
            </footer>
          </>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
