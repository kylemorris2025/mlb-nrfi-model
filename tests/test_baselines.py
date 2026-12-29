"""Behavior any reasonable version of the baselines should have.

These skip until the baselines are written. They do not assume a particular
averaging window or amount of shrinkage.
"""

import pandas as pd
import pytest
from walk_forward_checks import synthetic_games

from nrfi import baselines, dataset

DAY = pd.Timestamp("2023-04-18")


@pytest.fixture
def history():
    games = synthetic_games()
    return games[games["completed_date"] < DAY]


def _upcoming(*pairs):
    """Return upcoming games from (home starter, away starter) pairs."""
    return pd.DataFrame(
        {
            "season": 2023,
            "date": DAY,
            "home_starter_id": [home for home, _ in pairs],
            "away_starter_id": [away for _, away in pairs],
        },
        index=range(500, 500 + len(pairs)),  # Not 0..n, to catch misalignment.
    )


def _run(predict, history, upcoming):
    before = history.copy()
    try:
        result = predict(history, upcoming)
    except NotImplementedError as error:
        pytest.skip(str(error))
    pd.testing.assert_frame_equal(history, before)  # Input must not be changed.
    assert result.index.equals(upcoming.index)
    assert result.between(0, 1, inclusive="neither").all()
    return result


def test_league_average_is_constant_and_plausible(history):
    result = _run(baselines.league_average, history, _upcoming((1, 2), (3, 4)))
    assert result.nunique() == 1
    rates = history.groupby("season")["nrfi"].mean()
    assert rates.min() - 0.05 <= result.iloc[0] <= rates.max() + 0.05


def test_better_starters_get_higher_probabilities(history):
    result = _run(
        baselines.starting_pitchers, history, _upcoming((1, 3), (999, 3), (2, 3))
    )
    good, unknown, bad = result
    assert good > unknown > bad


def test_both_starters_matter(history):
    result = _run(baselines.starting_pitchers, history, _upcoming((3, 1), (3, 2)))
    assert result.iloc[0] > result.iloc[1]


def test_unknown_starters_are_near_the_league_rate(history):
    result = _run(baselines.starting_pitchers, history, _upcoming((998, 999)))
    rate = dataset.starter_first_innings(history)["scoreless"].mean()
    assert result.iloc[0] == pytest.approx(rate**2, abs=0.10)


def test_a_short_record_moves_the_forecast_less_than_a_long_one(history):
    """One scoreless start should count for less than twenty."""
    template = history.iloc[[0]].assign(
        date=DAY - pd.Timedelta(days=5),
        completed_date=DAY - pd.Timedelta(days=5),
        away_first_inning_runs=0,
        home_first_inning_runs=0,
        nrfi=1,
        away_starter_id=3,
    )
    extra = pd.concat(
        [template.assign(home_starter_id=901)]
        + [template.assign(home_starter_id=902)] * 20,
        ignore_index=True,
    )
    extra["game_pk"] = range(10_000, 10_000 + len(extra))
    longer = pd.concat([history, extra], ignore_index=True)
    unknown, one_start, many_starts = _run(
        baselines.starting_pitchers, longer, _upcoming((999, 3), (901, 3), (902, 3))
    )
    assert unknown < one_start < many_starts


def test_league_average_ignores_games_older_than_a_year(history):
    old = history.assign(date=DAY - pd.Timedelta(days=800), nrfi=1)
    old["game_pk"] += 10_000
    combined = pd.concat([old, history], ignore_index=True)
    upcoming = _upcoming((1, 2))
    assert (
        baselines.league_average(combined, upcoming).iloc[0]
        == baselines.league_average(history, upcoming).iloc[0]
    )
