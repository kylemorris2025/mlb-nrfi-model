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


def load_games(path: Path | None = None) -> pd.DataFrame:
    """Return the games used for modeling, in date order.

    Two kinds of game are dropped: those with no label, and those whose first
    inning was suspended partway, because it was not played under the conditions
    known before first pitch.
    """
    path = path or config.PROCESSED_DIR / "games.csv.gz"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run: python -m nrfi.pipeline")
    games = pd.read_csv(path, parse_dates=["date", "completed_date"])
    usable = games["nrfi"].notna() & ~games["first_inning_interrupted"]
    games = games[usable].sort_values(["date", "game_pk"], ignore_index=True)
    integers = ["nrfi", "away_first_inning_runs", "home_first_inning_runs"]
    return games.astype({column: int for column in integers})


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
