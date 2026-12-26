"""Tests for scoring, checked by hand and against scikit-learn."""

import math

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import brier_score_loss
from sklearn.metrics import log_loss as sklearn_log_loss

from nrfi import config, metrics


def test_coin_flip_scores():
    assert metrics.log_loss([0, 1, 1], [0.5] * 3) == pytest.approx(math.log(2))
    assert metrics.brier_score([0, 1, 1], [0.5] * 3) == pytest.approx(0.25)


def test_hand_worked_example():
    assert metrics.log_loss([1, 0], [0.8, 0.4]) == pytest.approx(
        -(math.log(0.8) + math.log(0.6)) / 2
    )
    assert metrics.brier_score([1, 0], [0.8, 0.4]) == pytest.approx(0.10)


def test_matches_scikit_learn():
    rng = np.random.default_rng(config.RANDOM_SEED)
    y, p = rng.integers(0, 2, 500), rng.uniform(0.01, 0.99, 500)
    assert metrics.log_loss(y, p) == pytest.approx(sklearn_log_loss(y, p))
    assert metrics.brier_score(y, p) == pytest.approx(brier_score_loss(y, p))


@pytest.mark.parametrize(
    "outcomes, probabilities",
    [
        ([1, 0], [1.0, 0.5]),
        ([1, 0], [0.0, 0.5]),
        ([1, 0], [np.nan, 0.5]),
        ([1, np.nan], [0.5, 0.5]),
        ([1, 0], [0.5]),
        ([], []),
    ],
)
def test_bad_input_is_rejected(outcomes, probabilities):
    with pytest.raises(ValueError):
        metrics.log_loss(outcomes, probabilities)


def test_score_by_season_pools_games_not_seasons():
    table = metrics.score_by_season(
        pd.DataFrame(
            {
                "season": [2021, 2021, 2021, 2022],
                "nrfi": [1, 1, 0, 0],
                "probability": [0.5, 0.5, 0.5, 0.1],
            }
        )
    )
    assert table.index.tolist() == ["2021", "2022", "All"]
    assert table.loc["All", "brier"] == pytest.approx((3 * 0.25 + 0.01) / 4)


def test_paired_difference():
    y, better, worse = [1, 1, 0], [0.7, 0.6, 0.4], [0.5, 0.5, 0.5]
    mean, error = metrics.paired_log_loss_difference(y, better, worse)
    assert mean == pytest.approx(
        metrics.log_loss(y, better) - metrics.log_loss(y, worse)
    )
    assert mean < 0 < error
    assert metrics.paired_log_loss_difference(y, worse, worse) == (0, 0)
