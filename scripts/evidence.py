"""Generate a compact, no-data, synthetic verification snapshot from the default study."""

from pathlib import Path
from types import SimpleNamespace
import json

from models import MODELS
from research import DEFAULTS, Run, VERDICT
from research.pipeline import dataset, data_hash
from research.registry import code_hash, digest, dump, trial
from research.__main__ import execute
from research.statistics import scenarios


def snapshot():
    c = Run(**DEFAULTS)
    df = dataset(c)
    code = code_hash()
    output = dict(
        source="synthetic",
        verdict=VERDICT,
        config=DEFAULTS,
        seed=42,
        code=code,
        dataset=data_hash(df),
        sessions=df.date.nunique(),
        scenarios=scenarios(),
    )

    def run(name, **kwargs):
        print(name, kwargs, flush=True)
        args = SimpleNamespace(
            command=name,
            rules=Path("config/prop/hypothetical-v1.json"),
            pair=["SPY", "QQQ"],
            **kwargs,
        )
        cfg = {"command": name, "config": DEFAULTS, **kwargs}
        fp = digest(dump(["evidence", code, output["dataset"], cfg]).encode())
        return trial("analysis/synthetic", cfg, fp, lambda: {"result": execute(args, c, df)})[
            "result"
        ]

    out = run("backtest")
    output["demo"] = out["metrics"]
    output["demo_final_state"] = out["daily"][-1]["state"]
    for name in ("compare", "robust", "pairs", "prop"):
        result = run(name)
        for item in result.get("trials", {}).values():
            item.pop("id")
        output[name] = result
    output["models"] = {}
    for model in MODELS:
        result = run(
            "train", model=model, objective="probability" if model == "logistic" else "net"
        )
        output["models"][model] = {
            k: result[k] for k in ["metric", "error", "baseline_error", "improvement", "version"]
        }
    return json.loads(dump(output))


if __name__ == "__main__":
    report = snapshot()
    Path("experiments").mkdir(exist_ok=True)
    Path("experiments/synthetic.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
