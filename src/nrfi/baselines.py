"""Baselines that any model must beat.

STATUS: stubs, to be written by hand.

Both follow the ``split.Predictor`` interface. ``walk_forward`` guarantees that
``history`` contains only the past, so no date filtering is needed for safety.
"""

import pandas as pd


def league_average(history: pd.DataFrame, upcoming: pd.DataFrame) -> pd.Series:
    """Forecast the same league-wide NRFI rate for every upcoming game.

    Returns:
        Probabilities strictly between 0 and 1, indexed like ``upcoming``.
    """
    # TODO(you): choose which past games to average (all, last season, a recent
    # window) and be ready to defend it.
    raise NotImplementedError("TODO: league_average")


def starting_pitchers(history: pd.DataFrame, upcoming: pd.DataFrame) -> pd.Series:
    """Forecast from both starters' past first innings.

    ``dataset.starter_first_innings(history)`` gives one row per past start.

    Returns:
        Probabilities strictly between 0 and 1, indexed like ``upcoming``. A
        pitcher with no past starts must still get a sensible forecast.
    """
    # TODO(you):
    #   1. Count each pitcher's past starts and scoreless first innings.
    #   2. Shrink his scoreless rate toward the league's.
    #   3. Combine the two starters into one NRFI probability.
    raise NotImplementedError("TODO: starting_pitchers")
