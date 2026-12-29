"""Baselines that any model must beat.

Both follow the ``split.Predictor`` interface. ``walk_forward`` guarantees that
``history`` contains only the past, so no date filtering is needed for safety.
"""

import pandas as pd

from nrfi import dataset

LEAGUE_WINDOW = pd.Timedelta(days=365)
"""How far back the league rate looks.

The rate drifts between seasons, so old games mislead. A year always holds about
one full season, which keeps the standard error of the rate near 1 point.
"""

PRIOR_STARTS = 438
"""Weight of the league rate in a pitcher's estimate, counted in starts.

A pitcher with 30 past starts is judged 6% on his own record and 94% on the
league's. That is heavy, but the data ask for it: first-inning records from 2018 to
2020 vary little more than luck alone would explain. ``python -m nrfi.shrinkage``
makes the estimate. Those seasons are never scored.
"""


def _recent(rows: pd.DataFrame, upcoming: pd.DataFrame) -> pd.DataFrame:
    """Return the rows within ``LEAGUE_WINDOW``, or all rows if there are none."""
    recent = rows[rows["date"] >= upcoming["date"].min() - LEAGUE_WINDOW]
    return rows if recent.empty else recent


def league_average(history: pd.DataFrame, upcoming: pd.DataFrame) -> pd.Series:
    """Forecast the same league-wide NRFI rate for every upcoming game.

    The rate is the share of NRFI games over the past year.

    Returns:
        Probabilities strictly between 0 and 1, indexed like ``upcoming``.
    """
    rate = _recent(history, upcoming)["nrfi"].mean()
    return pd.Series(rate, index=upcoming.index, dtype=float)


def starting_pitchers(history: pd.DataFrame, upcoming: pd.DataFrame) -> pd.Series:
    """Forecast from both starters' past first innings.

    Each starter's scoreless rate is pulled toward the league's, because a few
    starts say little. The two rates are then multiplied, which assumes the two
    halves of the inning are independent.

    Returns:
        Probabilities strictly between 0 and 1, indexed like ``upcoming``. A
        pitcher with no past starts gets the league rate.
    """
    starts = dataset.starter_first_innings(history)
    league = _recent(starts, upcoming)["scoreless"].mean()
    record = starts.groupby("pitcher_id")["scoreless"].agg(["sum", "count"])
    shrunk = (record["sum"] + PRIOR_STARTS * league) / (record["count"] + PRIOR_STARTS)

    home = upcoming["home_starter_id"].map(shrunk).fillna(league)
    away = upcoming["away_starter_id"].map(shrunk).fillna(league)
    return (home * away).astype(float)
