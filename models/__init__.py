"""Chronological, append-only research evaluation. This module cannot submit orders."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.ensemble import (
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
    VotingClassifier,
    VotingRegressor,
)
from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from xgboost import XGBClassifier, XGBRegressor

import features

MODELS = ("logistic", "linear", "ridge", "forest", "boosting", "xgboost", "ensemble")
OBJECTIVES = ("net", "probability", "risk_adjusted", "volatility", "downside")


def _dataset(df, horizon, cost, objective):
    p = features.panel(df)
    # Entry at t+1 open, exit t+h+1 open. Round-trip costs charged both ways.
    entry = p.opening.shift(-1)
    gross = p.opening.shift(-1 - horizon) / entry
    net = gross * (1 - cost) / (1 + cost) - 1
    daily = p.opening.pct_change()
    if objective == "probability":
        target = (net > 0).astype(float).where(net.notna())
    elif objective == "risk_adjusted":
        target = net / (p.returns.rolling(20).std() * np.sqrt(horizon))
    elif objective == "volatility":
        target = np.sqrt(252 * daily.pow(2).rolling(horizon).mean().shift(-1 - horizon))
    elif objective == "downside":
        target = np.sqrt(
            252 * daily.clip(upper=0).pow(2).rolling(horizon).mean().shift(-1 - horizon)
        )
    else:
        target = net
    fields = features.features(p)
    records = {name: frame.stack(future_stack=True) for name, frame in fields.items()}
    records["target"] = target.stack(future_stack=True)
    records["net"] = net.stack(future_stack=True)
    return pd.DataFrame(records).replace([np.inf, -np.inf], np.nan).dropna()


def _model(name, binary, variant):
    # Two fixed complexity levels for the inner chronological comparison.
    if name == "logistic":
        estimator = LogisticRegression(C=(0.1, 1)[variant], max_iter=500)
    elif name == "linear":
        estimator = LinearRegression()
    elif name == "ridge":
        estimator = Ridge(alpha=(100.0, 10.0)[variant])
    elif name == "forest":
        cls = RandomForestClassifier if binary else RandomForestRegressor
        estimator = cls(
            n_estimators=48,
            max_depth=(3, 5)[variant],
            min_samples_leaf=10,
            n_jobs=1,
            random_state=42,
        )
    elif name == "boosting":
        cls = GradientBoostingClassifier if binary else GradientBoostingRegressor
        estimator = cls(
            n_estimators=32, max_depth=(1, 2)[variant], learning_rate=0.05, random_state=42
        )
    elif name == "xgboost":
        cls = XGBClassifier if binary else XGBRegressor
        estimator = cls(
            n_estimators=32,
            max_depth=(2, 3)[variant],
            learning_rate=0.05,
            n_jobs=1,
            random_state=42,
            tree_method="hist",
        )
    else:
        base = ["logistic" if binary else "ridge", "forest", "boosting"]
        members = [(m, _model(m, binary, variant)) for m in base]
        estimator = VotingClassifier(members, voting="soft") if binary else VotingRegressor(members)
    return make_pipeline(StandardScaler(), estimator)


def _prediction(model, x, binary, calibration=None):
    if not binary:
        return model.predict(x)
    raw = model.predict_proba(x)[:, 1:2]
    return raw.ravel() if calibration is None else calibration.predict_proba(raw)[:, 1]


def _mse(pred, observed):
    return float(np.mean((pred - np.asarray(observed)) ** 2))


def _fold(data, dates, outer, model, objective, gap):
    binary = objective == "probability"
    start = outer[0]
    train = dates[: start - gap]
    # Separate tuning, calibration, and test subperiods with label purge + embargo.
    boundary = int(len(train) * 0.8)
    tune = int(len(train) * 0.58)
    idx = data.index.get_level_values("date")
    x = data.drop(columns=["target", "net"])
    y = data.target

    def get(segment):
        sel = idx.isin(segment)
        if len(segment) < 5 or (binary and y.loc[sel].nunique() < 2):
            raise ValueError("Insufficient samples/class variation in purged fold")
        return x.loc[sel], y.loc[sel]

    inner_x, inner_y = get(train[: tune - gap])
    tune_x, tune_y = get(train[tune : boundary - gap])
    fit_x, fit_y = get(train[: boundary - gap])
    cal_x, cal_y = get(train[boundary:])
    test = idx.isin(dates[outer])
    test_x, test_y = x.loc[test], y.loc[test]
    losses = []
    for variant in range(1 if model == "linear" else 2):
        candidate = _model(model, binary, variant).fit(inner_x, inner_y)
        losses.append(_mse(_prediction(candidate, tune_x, binary), tune_y))
    choice = int(np.argmin(losses))
    fitted = _model(model, binary, choice).fit(fit_x, fit_y)
    raw = _prediction(fitted, cal_x, binary)
    calibration = None
    if binary:
        calibration = LogisticRegression(C=1.0).fit(raw[:, None], cal_y)

    def predict(a):
        return _prediction(fitted, a, binary, calibration)

    predictions = predict(test_x)
    baseline = float(fit_y.mean())
    error = _mse(predictions, test_y)
    reference_error = _mse(baseline, test_y)
    if not np.isfinite([error, reference_error]).all():
        raise ValueError("Nonfinite prediction error")
    importance = {}
    medians = fit_x.median()
    for feature in x.columns:
        masked = test_x.copy()
        masked[feature] = medians[feature]
        importance[feature] = _mse(predict(masked), test_y) - error
    train_predictions = predict(fit_x)
    standardized = (test_x.mean() - fit_x.mean()) / fit_x.std().clip(lower=1e-9)
    # Residual cut is a descriptive one-sided diagnostic, never execution authority.
    q05 = float(np.quantile(cal_y - raw, 0.05)) if objective == "net" else None
    passed = (
        (predictions > 0) & (predictions + q05 > 0)
        if q05 is not None
        else np.zeros(len(test_y), bool)
    )
    metrics = {
        "train_last": str(train[boundary - gap - 1]),
        "calibration_first": str(train[boundary]),
        "calibration_last": str(train[-1]),
        "test_first": str(dates[start]),
        "test_last": str(dates[outer[-1]]),
        "n": len(test_y),
        "variant": choice,
        "inner_errors": losses,
        "error": error,
        "baseline_error": reference_error,
        "feature_importance": importance,
        "feature_drift": standardized.to_dict(),
        "prediction_drift": float(
            (predictions.mean() - train_predictions.mean()) / max(1e-9, train_predictions.std())
        ),
        "residual_p05": q05,
        "positive_lower_bound_count": int(passed.sum()),
        "mean_forecast": float(predictions.mean()),
        "mean_observed": float(test_y.mean()),
    }
    bundle = {
        "pipeline": fitted,
        "calibrator": calibration,
        "residual_p05": q05,
        "features": list(x.columns),
    }
    return metrics, bundle


def _save(path, obj, binary=False):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            if binary:
                joblib.dump(obj, out, compress=3)
            else:
                out.write(json.dumps(obj, allow_nan=False, sort_keys=True).encode())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def evaluate(
    df,
    model="ridge",
    objective="net",
    horizon=5,
    cost_bps=10.0,
    folds=3,
    embargo=2,
    artifact_dir="var/models",
):
    """Supply pre-holdout bars only. Uses a training-mean reference forecast."""
    if model not in MODELS or objective not in OBJECTIVES:
        raise ValueError("Unknown model or objective")
    binary = objective == "probability"
    if (model == "logistic" and not binary) or (binary and model in ("linear", "ridge")):
        raise ValueError("Use logistic, forest, boosting, xgboost or ensemble for probabilities")
    if not (
        1 <= horizon <= 20 and 2 <= folds <= 8 and 1 <= embargo <= 20 and 0 <= cost_bps <= 1000
    ):
        raise ValueError("Invalid evaluation configuration")
    gap = horizon + 1 + embargo
    data = _dataset(df, horizon, cost_bps / 10000, objective)
    dates = data.index.get_level_values("date").unique().sort_values()
    if len(dates) < max(120, folds * 20) or (len(dates) // 2 - gap) * 0.22 < gap + 5:
        raise ValueError(
            "Insufficient complete sessions for independent training, tuning and calibration"
        )
    config = dict(
        model=model,
        objective=objective,
        horizon=horizon,
        cost_bps=cost_bps,
        folds=folds,
        embargo=embargo,
        sklearn=sklearn.__version__,
        xgboost=xgboost.__version__,
        source=str(df.attrs.get("source", "unspecified")),
        pandas=pd.__version__,
        numpy=np.__version__,
        code=_sha(__file__),
        features=_sha(features.__file__),
        dataset=hashlib.sha256(pd.util.hash_pandas_object(data).values.tobytes()).hexdigest(),
    )
    version = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    root = Path(artifact_dir) / version
    root.mkdir(parents=True, exist_ok=True)
    results = []
    with threadpool_limits(limits=1):
        for i, outer in enumerate(np.array_split(np.arange(len(dates) // 2, len(dates)), folds)):
            summary = root / f"fold-{i}.json"
            artifact = root / f"fold-{i}.joblib"
            if summary.exists() and artifact.exists():
                cached = json.loads(summary.read_text())
                if cached["model_sha256"] == _sha(artifact):
                    results.append(cached)
                    continue
            stats, bundle = _fold(data, dates, outer, model, objective, gap)
            _save(artifact, bundle, binary=True)
            stats["model_sha256"] = _sha(artifact)
            _save(summary, stats)
            results.append(stats)
    errors = {
        k: float(np.average([r[k] for r in results], weights=[r["n"] for r in results]))
        for k in ("error", "baseline_error")
    }
    report = {
        "version": version,
        "config": config,
        "metric": "Brier" if binary else "MSE",
        "folds": results,
        "improvement": errors["baseline_error"] - errors["error"],
        "deployment_allowed": False,
        **errors,
    }
    _save(root / "report.json", report)
    return report
