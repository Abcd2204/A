"""Risk-parity targets before constrained sleeve projection."""
import numpy as np
import pytest

from portfolio import Limits, _target


@pytest.mark.parametrize(
    "cov",
    [
        np.eye(3) * 0.09280297,
        np.diag([0.01, 0.04, 0.09]),
        np.array([[0.04, 0.01, 0.0], [0.01, 0.09, -0.02], [0.0, -0.02, 0.16]]),
    ],
)
def test_equal_risk_contributions(cov):
    weights = _target("risk_parity", cov, np.zeros(3), np.zeros(3), Limits())
    assert weights.sum() == pytest.approx(1)
    assert np.all(weights > 0)
    contributions = weights * (cov @ weights)
    np.testing.assert_allclose(contributions, contributions.mean(), rtol=1e-5)
    if np.array_equal(cov, np.diag(cov.diagonal())):
        inv = 1 / np.sqrt(cov.diagonal())
        np.testing.assert_allclose(weights, inv / inv.sum(), rtol=1e-12)
