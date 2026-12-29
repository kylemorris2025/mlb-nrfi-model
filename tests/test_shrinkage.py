"""Check the shrinkage estimate on made-up pitchers whose true K is known."""

import numpy as np
import pandas as pd
import pytest

from nrfi import config, shrinkage


def _record(prior_starts, pitchers=4000, starts=40):
    """Return records for pitchers whose true rates vary as ``prior_starts`` implies."""
    rng = np.random.default_rng(config.RANDOM_SEED)
    rates = rng.beta(0.7 * prior_starts, 0.3 * prior_starts, size=pitchers)
    return pd.DataFrame({"sum": rng.binomial(starts, rates), "count": starts})


@pytest.mark.parametrize("true_value", [30, 100])
def test_recovers_the_true_value(true_value):
    best, low, high = shrinkage.estimate(_record(true_value))
    assert low < best < high
    assert best == pytest.approx(true_value, rel=0.25)


def test_identical_pitchers_are_shrunk_almost_fully():
    rng = np.random.default_rng(config.RANDOM_SEED)
    record = pd.DataFrame({"sum": rng.binomial(40, 0.7, size=4000), "count": 40})
    best, _, high = shrinkage.estimate(record)
    assert best > 500
    assert high == pytest.approx(shrinkage.CANDIDATES[1])
