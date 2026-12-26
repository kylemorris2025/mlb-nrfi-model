"""Tests for the half-inning table: its shape, its pairings and leakage.

Leakage is tested by changing something a forecaster could not know and requiring
every pre-game column to stay the same.
"""

import pandas as pd
import pytest

from nrfi import dataset, tables

COLUMNS = [
    "game_pk", "date", "completed_date", "batting_side", "pitcher_id", "venue_id",
    "scoreless", "batter_1", "batter_2", "batter_3", "batter_4",
]


@pytest.fixture
def built(make_game, tmp_path):
    """Games 1 and 2 are a doubleheader and game 3 is the next day."""
    pairs = [
        make_game(game_pk=1, innings=((2, 0), (0, 1))),
        make_game(game_pk=2, innings=((0, 0), (1, 0)), gameNumber=2),
        make_game(game_pk=3, day="2024-06-02", innings=((0, 3), (0, 0))),
    ]
    result = tables.build_tables(
        [entry for entry, _ in pairs], {e["gamePk"]: box for e, box in pairs}
    )
    for name in ("games", "lineups"):
        result[name].to_csv(tmp_path / f"{name}.csv.gz", index=False)
    return (
        dataset.load_games(tmp_path / "games.csv.gz"),
        dataset.load_lineups(tmp_path / "lineups.csv.gz"),
    )


def _known_before_first_pitch(halves):
    return halves.drop(columns=list(dataset.HALF_INNING_OUTCOMES), errors="ignore")


def test_exactly_two_rows_per_game(built):
    games, _ = built
    halves = dataset.half_innings(*built)
    assert halves.columns.tolist() == COLUMNS
    assert len(halves) == 2 * len(games)
    sides = halves.groupby("game_pk")["batting_side"].agg(list)
    assert sides.to_dict() == {pk: ["away", "home"] for pk in games["game_pk"]}


def test_each_side_faces_the_other_teams_starter(built):
    halves = dataset.half_innings(*built).set_index(["game_pk", "batting_side"])
    batters = [f"batter_{slot}" for slot in range(1, 5)]
    away, home = halves.loc[(1, "away")], halves.loc[(1, "home")]
    # The fixture numbers away players from 100 and home players from 200.
    assert away["pitcher_id"] == 200
    assert away[batters].tolist() == [101, 102, 103, 104]
    assert away["scoreless"] == 0  # The away team scored twice.
    assert home["pitcher_id"] == 100
    assert home[batters].tolist() == [201, 202, 203, 204]
    assert home["scoreless"] == 1


def test_game_is_nrfi_exactly_when_both_halves_are_scoreless(built):
    games, _ = built
    both = dataset.half_innings(*built).groupby("game_pk")["scoreless"].min()
    assert both.to_dict() == games.set_index("game_pk")["nrfi"].to_dict()


def test_no_pregame_column_uses_an_outcome(built):
    """Build the table with every outcome deleted. Only the label may go."""
    games, lineups = built
    full = dataset.half_innings(games, lineups)
    upcoming = games.drop(columns=list(dataset.OUTCOME_COLUMNS))
    blind = dataset.half_innings(upcoming, lineups)
    assert not set(dataset.HALF_INNING_OUTCOMES) & set(blind.columns)
    pd.testing.assert_frame_equal(blind, _known_before_first_pitch(full))


def test_other_games_never_affect_a_row(built):
    """A game's rows are the same alone, or beside same-day and later games."""
    games, lineups = built
    everything = dataset.half_innings(games, lineups)
    for game_pk in games["game_pk"]:
        alone = dataset.half_innings(games[games["game_pk"] == game_pk], lineups)
        beside = everything[everything["game_pk"] == game_pk].reset_index(drop=True)
        pd.testing.assert_frame_equal(alone, beside)


def test_completed_date_is_kept_for_suspended_games(built):
    games, lineups = built
    games.loc[games["game_pk"] == 1, "completed_date"] = pd.Timestamp("2024-08-01")
    halves = dataset.half_innings(games, lineups).query("game_pk == 1")
    assert set(halves["date"]) == {pd.Timestamp("2024-06-01")}
    assert set(halves["completed_date"]) == {pd.Timestamp("2024-08-01")}


def test_unknown_lineup_is_missing_not_dropped(built):
    games, lineups = built
    halves = dataset.half_innings(games, lineups[lineups["game_pk"] != 1])
    assert len(halves) == 2 * len(games)
    assert halves.query("game_pk == 1")["batter_1"].isna().all()
    assert dataset.half_innings(games, lineups.iloc[:0])["batter_4"].isna().all()


def test_ambiguous_input_is_rejected(built):
    games, lineups = built
    with pytest.raises(ValueError, match="more than once"):
        dataset.half_innings(pd.concat([games, games]), lineups)
    with pytest.raises(ValueError, match="one slot"):
        dataset.half_innings(games, pd.concat([lineups, lineups]))
    with pytest.raises(ValueError, match="only some outcome"):
        dataset.half_innings(games.drop(columns="completed_date"), lineups)
