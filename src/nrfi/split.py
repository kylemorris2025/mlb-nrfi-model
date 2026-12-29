"""Walk-forward evaluation: decide what each forecast is allowed to see."""

from collections.abc import Callable, Iterable

import pandas as pd

from nrfi import config, dataset

Predictor = Callable[[pd.DataFrame, pd.DataFrame], pd.Series]
"""``predict(history, upcoming)`` returns one probability per row of
``upcoming``, with the same index."""

TEST_SEASONS = config.DEVELOPMENT_SEASONS
"""Seasons scored during development. The lockbox seasons are never among them."""


def walk_forward(
    games: pd.DataFrame, predict: Predictor, test_seasons: Iterable[int]
) -> pd.DataFrame:
    """Forecast every game in ``test_seasons`` using only earlier information.

    Args:
        games: output of ``dataset.load_games``.
        predict: called with the past and the games to forecast.
        test_seasons: seasons to forecast.

    Returns:
        One row per test game with columns ``game_pk``, ``season``, ``date``,
        ``nrfi`` and ``probability``.

    Rules checked by ``tests/test_split.py``:
        * ``history`` holds only games COMPLETED before the date being forecast.
          Compare ``completed_date``, not ``date``, and use < rather than <=.
        * ``history`` holds all such games, including the current season's.
        * ``upcoming`` has none of ``dataset.OUTCOME_COLUMNS``.
        * Every test game is forecast exactly once.
    """
    test_games = games[games["season"].isin(list(test_seasons))]
    if test_games.empty:
        raise ValueError("no games in the test seasons")

    forecasts = []
    for day, today in test_games.groupby("date"):
        # A game suspended before today but finished later is not history yet, so
        # the cutoff is the date it was completed, not the date it began.
        history = games[games["completed_date"] < day]
        upcoming = today.drop(columns=list(dataset.OUTCOME_COLUMNS))
        forecasts.append(predict(history, upcoming))

    # Outcomes are joined only here, after every forecast has been made. pandas
    # matches them by index, so the order a predictor returns does not matter.
    result = test_games[["game_pk", "season", "date", "nrfi"]].copy()
    result["probability"] = pd.concat(forecasts)
    return result
