"""Load the processed tables in the form used for modeling."""

from pathlib import Path

import pandas as pd

from nrfi import config

OUTCOME_COLUMNS = (
    "away_first_inning_runs",
    "home_first_inning_runs",
    "nrfi",
    "away_score",
    "home_score",
    "away_linescore_total",
    "home_linescore_total",
    "completed_date",
    "first_inning_interrupted",
)
"""Columns of ``games`` that are not known until a game is under way or over."""


OBSERVED_PREFIX = "observed_"
"""Marks columns measured at the game, such as weather. Not usable as features."""

HALF_INNING_OUTCOMES = ("completed_date", "scoreless")
"""Columns of ``half_innings`` that are not known before first pitch."""

TOP_OF_ORDER = (1, 2, 3, 4)
"""Lineup slots kept by ``half_innings``. Three are certain to bat in the first."""


def _require(path: Path) -> Path:
    """Return ``path``, or say how to create it."""
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run: python -m nrfi.pipeline")
    return path


def load_games(path: Path | None = None) -> pd.DataFrame:
    """Return the games used for modeling, in date order.

    Two kinds of game are dropped: those with no label, and those whose first
    inning was suspended partway, because it was not played under the conditions
    known before first pitch.

    Observed weather is left out, so that no feature can be built from it. It
    remains in the file on disk.
    """
    path = _require(path or config.PROCESSED_DIR / "games.csv.gz")
    games = pd.read_csv(path, parse_dates=["date", "completed_date"])
    usable = games["nrfi"].notna() & ~games["first_inning_interrupted"]
    games = games.loc[usable, ~games.columns.str.startswith(OBSERVED_PREFIX)]
    games = games.sort_values(["date", "game_pk"], ignore_index=True)
    integers = ["nrfi", "away_first_inning_runs", "home_first_inning_runs"]
    return games.astype({column: int for column in integers})


def load_lineups(path: Path | None = None) -> pd.DataFrame:
    """Return the starting lineups, one row per batter."""
    path = _require(path or config.PROCESSED_DIR / "lineups.csv.gz")
    return pd.read_csv(path, parse_dates=["date"])


def starter_first_innings(games: pd.DataFrame) -> pd.DataFrame:
    """Return one row per start: the runs scored against that starter's team.

    The home starter pitches the top of the first, so the runs charged to him
    here are the AWAY team's, and the reverse. In the rare start that ends during
    the first inning, a reliever's runs are included.
    """
    shared = ["game_pk", "season", "date", "completed_date"]
    parts = []
    for side, opponent in (("home", "away"), ("away", "home")):
        part = games[shared].copy()
        part["side"] = side
        part["pitcher_id"] = games[f"{side}_starter_id"]
        part["runs_allowed"] = games[f"{opponent}_first_inning_runs"]
        parts.append(part)
    starts = pd.concat(parts, ignore_index=True)
    starts["scoreless"] = (starts["runs_allowed"] == 0).astype(int)
    return starts.sort_values(["date", "game_pk", "side"], ignore_index=True)


def half_innings(games: pd.DataFrame, lineups: pd.DataFrame) -> pd.DataFrame:
    """Return two rows per game: each team's turn to bat in the first inning.

    The away team bats against the home starter, then the home team bats against
    the away starter. A game is NRFI exactly when both rows are scoreless.

    Args:
        games: output of ``load_games``, or the ``upcoming`` games given to a
            predictor. The latter have no outcomes, so ``HALF_INNING_OUTCOMES``
            are left out of the result.
        lineups: output of ``load_lineups``. Only rows for these games are used.

    Returns:
        Columns ``game_pk``, ``date``, ``completed_date``, ``batting_side``,
        ``pitcher_id``, ``venue_id``, ``scoreless`` and ``batter_1`` to
        ``batter_4``. A batter is missing if the lineup is not known.

    This table describes each game. It holds no statistics about the past, and
    ``scoreless`` is the answer: as history, use a row only for games on a date
    after its ``completed_date``.
    """
    sources = ["completed_date", "away_first_inning_runs", "home_first_inning_runs"]
    present = [column for column in sources if column in games]
    if present and len(present) < len(sources):
        raise ValueError(f"games has only some outcome columns: {present}")
    if games["game_pk"].duplicated().any():
        raise ValueError("games contains a game more than once")

    top = lineups[
        lineups["game_pk"].isin(games["game_pk"]) & lineups["slot"].isin(TOP_OF_ORDER)
    ]
    if top.duplicated(["game_pk", "side", "slot"]).any():
        raise ValueError("lineups has two batters in one slot")
    batters = (
        top.pivot(index=["game_pk", "side"], columns="slot", values="player_id")
        .reindex(columns=TOP_OF_ORDER)
        .astype("Int64")
        .rename(columns="batter_{}".format)
        .rename_axis(index=["game_pk", "batting_side"], columns=None)
        .reset_index()
    )

    parts = []
    for batting, pitching in (("away", "home"), ("home", "away")):
        part = games[["game_pk", "date"]].copy()
        if present:
            part["completed_date"] = games["completed_date"]
        part["batting_side"] = batting
        part["pitcher_id"] = games[f"{pitching}_starter_id"].astype("Int64")
        part["venue_id"] = games["venue_id"]
        if present:
            part["scoreless"] = (games[f"{batting}_first_inning_runs"] == 0).astype(int)
        parts.append(part)
    halves = pd.concat(parts, ignore_index=True).merge(
        batters, on=["game_pk", "batting_side"], how="left", validate="one_to_one"
    )
    # "away" sorts before "home", which is also the order they bat in.
    return halves.sort_values(["date", "game_pk", "batting_side"], ignore_index=True)
