"""Tests for the modeling view of the data."""

import pandas as pd
import pytest

from nrfi import dataset, tables


@pytest.fixture
def games(make_game, tmp_path):
    """Three saved games: one normal, one unlabeled, one interrupted."""
    pairs = [
        make_game(game_pk=1, innings=((2, 0), (0, 1))),
        make_game(game_pk=2, linescore={}),
        make_game(game_pk=3),
    ]
    boxes = {entry["gamePk"]: box for entry, box in pairs}
    table = tables.build_tables([entry for entry, _ in pairs], boxes)["games"]
    table.loc[table["game_pk"] == 3, "first_inning_interrupted"] = True
    path = tmp_path / "games.csv.gz"
    table.to_csv(path, index=False)
    return dataset.load_games(path)


def test_unusable_games_are_dropped(games):
    assert games["game_pk"].tolist() == [1]
    assert games["date"].iloc[0] == pd.Timestamp("2024-06-01")


def test_runs_are_charged_to_the_opposing_starter(games):
    # The away team scored twice, so the HOME starter allowed two runs.
    starts = dataset.starter_first_innings(games).set_index("side")
    assert starts.loc["home", ["pitcher_id", "runs_allowed", "scoreless"]].tolist() == [
        200, 2, 0,
    ]
    assert starts.loc["away", ["pitcher_id", "runs_allowed", "scoreless"]].tolist() == [
        100, 0, 1,
    ]


def test_every_outcome_column_exists(games):
    assert set(dataset.OUTCOME_COLUMNS) <= set(games.columns)


def test_missing_file_says_what_to_run(tmp_path):
    with pytest.raises(FileNotFoundError, match="nrfi.pipeline"):
        dataset.load_games(tmp_path / "absent.csv.gz")
