import pytest
import numpy as np
from research.statistics import bootstrap, scenarios
from research import DEFAULTS, Run


def test_reproducible_intervals():
    x = np.random.default_rng(44).normal(0, 0.01, 150)
    a = bootstrap(x, 10)
    assert a == bootstrap(x, 10)
    assert a["bonferroni_p"] == min(1, 10 * a["one_sided_p"])
    assert bootstrap(np.zeros(150), 1)["psr_vs_zero_iid"] is None
    with pytest.raises(ValueError):
        bootstrap(np.ones(20), 1)


def test_config():
    assert len(scenarios()) == 30
    assert scenarios()[-1]["month_profit_hkd"] < 1100
    for bad in (
        dict(symbols=["QQQ", "QQQ"]),
        dict(cost_bps=float("nan")),
        dict(live=True),
        dict(capital=0),
    ):
        with pytest.raises(ValueError):
            Run(**(DEFAULTS | bad))


def test_selection_controls():
    import pandas as pd
    from research.statistics import selection_risk

    x = pd.DataFrame(np.random.default_rng(5).normal(0, 0.01, (300, 5)))
    stats = selection_risk(x)
    assert stats["valid_partitions"] == 70
    assert 0 <= stats["deflated_sharpe_probability"] <= 1
    assert 0 <= stats["pbo"] <= 1
