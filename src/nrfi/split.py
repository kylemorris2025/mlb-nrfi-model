"""Walk-forward evaluation: decide what each forecast is allowed to see.

STATUS: stub, to be written by hand.
"""

from collections.abc import Callable, Iterable

import pandas as pd

Predictor = Callable[[pd.DataFrame, pd.DataFrame], pd.Series]
"""``predict(history, upcoming)`` returns one probability per row of
``upcoming``, with the same index."""

# TODO(you): choose the seasons to test on, e.g. (2021, 2022, 2023, 2024, 2025).
TEST_SEASONS: tuple[int, ...] = ()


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
    # TODO(you): loop over the dates in each test season, call ``predict`` once
    # per date, and attach the true ``nrfi`` only afterward.
    raise NotImplementedError("TODO: walk_forward")
