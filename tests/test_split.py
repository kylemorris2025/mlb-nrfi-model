"""Leakage tests for the walk-forward function.

The first test skips until ``split.walk_forward`` is written. The second proves
the checks work, by confirming that they reject functions that leak.
"""

import pytest
from walk_forward_checks import check_walk_forward

from nrfi import split


def test_walk_forward_does_not_leak():
    try:
        check_walk_forward(split.walk_forward)
    except NotImplementedError as error:
        pytest.skip(str(error))


def _leaky(cutoff, hide_outcomes=True):
    """Return a walk-forward function whose history is chosen by ``cutoff``."""

    def walk_forward(games, predict, test_seasons):
        from nrfi.dataset import OUTCOME_COLUMNS

        games = games.copy()
        games["probability"] = 0.0
        season = games[games["season"].isin(test_seasons)]
        for day, today in season.groupby("date"):
            upcoming = today.drop(columns=["probability"])
            if hide_outcomes:
                upcoming = upcoming.drop(columns=list(OUTCOME_COLUMNS))
            history = games[cutoff(games, day)]
            games.loc[today.index, "probability"] = predict(history, upcoming)
        return games[games["season"].isin(test_seasons)]

    return walk_forward


@pytest.mark.parametrize(
    "function, message",
    [
        (_leaky(lambda g, day: g["completed_date"] <= day), "on or after"),
        (_leaky(lambda g, day: g["date"] < day), "on or after"),
        (_leaky(lambda g, day: g["season"] <= day.year), "on or after"),
        (_leaky(lambda g, day: g["season"] < day.year), "missing completed"),
        (
            _leaky(lambda g, day: g["completed_date"] < day, hide_outcomes=False),
            "expose outcomes",
        ),
    ],
    ids=["same day", "suspended game", "whole season", "stale", "label visible"],
)
def test_checks_reject_bad_functions(function, message):
    with pytest.raises(AssertionError, match=message):
        check_walk_forward(function)
