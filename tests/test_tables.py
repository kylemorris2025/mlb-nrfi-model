"""Tests for the label, game selection and player lines."""

import pandas as pd
import pytest

from nrfi import tables


@pytest.mark.parametrize(
    "away, home, expected",
    [
        (0, 0, 1),
        (1, 0, 0),
        (0, 2, 0),
        (3, 1, 0),
        (None, 1, 0),  # Someone scored, whatever the other count was.
        (0, None, None),
        (None, None, None),
    ],
)
def test_nrfi_label(away, home, expected):
    assert tables.nrfi_label(away, home) == expected


def test_label_uses_only_the_first_inning(make_game):
    entry, box = make_game(innings=((0, 0), (5, 4)))
    games = tables.build_tables([entry], {1: box})["games"]
    assert games.loc[0, "nrfi"] == 1
    assert games.loc[0, "away_score"] == 5


def test_missing_linescore_stays_missing(make_game):
    entry, box = make_game(linescore={})
    games = tables.build_tables([entry], {1: box})["games"]
    assert pd.isna(games.loc[0, "nrfi"])
    assert pd.isna(games.loc[0, "home_first_inning_runs"])


def test_postponed_game_is_dropped(make_game):
    postponed, _ = make_game(
        status={"codedGameState": "D", "abstractGameState": "Final"}
    )
    assert tables.select_completed_games([postponed]) == []


def _play_times(start, end):
    """Two first-inning plays, then a second-inning play a month later."""
    return {
        "allPlays": [
            {"about": {"inning": 1, "startTime": start, "endTime": start}},
            {"about": {"inning": 1, "startTime": end, "endTime": end}},
            {
                "about": {
                    "inning": 2,
                    "startTime": "2021-09-30T00:00:00Z",
                    "endTime": "2021-09-30T00:01:00Z",
                }
            },
        ]
    }


@pytest.mark.parametrize(
    "start, end, expected",
    [
        # Same UTC date, but suspended overnight.
        ("2025-08-03T01:00:00.000Z", "2025-08-03T17:00:00.000Z", True),
        # Different UTC dates, but played without a break.
        ("2022-05-11T23:45:00.000Z", "2022-05-12T00:05:00.000Z", False),
    ],
)
def test_first_inning_interruption_uses_elapsed_time(start, end, expected):
    assert tables.first_inning_interrupted(_play_times(start, end)) is expected


@pytest.mark.parametrize("reverse", [False, True])
def test_suspended_game_keeps_start_date_and_records_finish(make_game, reverse):
    original, box = make_game(day="2021-04-11", resumeGameDate="2021-08-31")
    resumed, _ = make_game(
        day="2021-04-11",
        scheduleDate="2021-08-31",
        gameDate="2021-08-31T17:10:00Z",
        resumedFromDate="2021-04-11",
    )
    entries = [resumed, original] if reverse else [original, resumed]
    play_times = {1: _play_times("2021-04-11T17:10:00Z", "2021-08-31T17:20:00Z")}
    built = tables.build_tables(entries, {1: box}, play_times)
    game = built["games"].iloc[0]
    assert len(built["games"]) == 1
    assert game["date"] == "2021-04-11"
    assert game["scheduled_start_utc"].startswith("2021-04-11")
    assert game["completed_date"] == "2021-08-31"
    assert game["first_inning_interrupted"]
    assert set(built["pitcher_lines"]["completed_date"]) == {"2021-08-31"}


def test_starter_comes_from_the_box_score_not_the_listing(make_game):
    entry, box = make_game()
    entry["teams"]["home"]["probablePitcher"]["id"] = 999
    game = tables.build_tables([entry], {1: box})["games"].iloc[0]
    assert game["home_starter_id"] == 200
    assert game["home_listed_starter_id"] == 999


def test_player_lines_and_lineups(make_game):
    entry, box = make_game()
    built = tables.build_tables([entry], {1: box})
    pitchers = built["pitcher_lines"]
    assert sorted(pitchers["player_id"]) == [100, 150, 200, 250]
    assert pitchers.set_index("player_id").loc[100, "outs"] == 15
    assert sorted(built["batter_lines"]["player_id"]) == [101, 201]
    away = built["lineups"].query("side == 'away'")
    assert away["slot"].tolist() == list(range(1, 10))
    assert away["player_id"].tolist() == list(range(101, 110))


@pytest.mark.parametrize("raw, expected", [("0", None), ("27", 27)])
def test_zero_temperature_is_missing(make_game, raw, expected):
    entry, box = make_game(weather={"temp": raw, "condition": "Dome"})
    value = tables.build_tables([entry], {1: box})["games"].loc[0, "observed_temp_f"]
    assert pd.isna(value) if expected is None else value == expected
