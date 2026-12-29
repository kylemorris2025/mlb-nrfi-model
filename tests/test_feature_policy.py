"""Tests that observed weather and outcomes cannot become features."""

import pytest

from nrfi import dataset, tables
from nrfi.feature_policy import FeaturePolicyError, assert_allowed


@pytest.fixture
def table(make_game):
    entry, box = make_game()
    return tables.build_tables([entry], {1: box})["games"]


def test_ordinary_features_are_allowed():
    assert_allowed(["venue_id", "pitcher_id", "batter_1"])
    assert_allowed([])


@pytest.mark.parametrize(
    "column", ["observed_temp_f", "observed_wind", "observed_anything_new"]
)
def test_observed_columns_are_rejected(column):
    with pytest.raises(FeaturePolicyError, match="measured at the game"):
        assert_allowed(["venue_id", column])


@pytest.mark.parametrize("column", ["nrfi", "scoreless", "home_first_inning_runs"])
def test_outcomes_are_rejected(column):
    with pytest.raises(FeaturePolicyError, match="not known before"):
        assert_allowed(["venue_id", column])


def test_single_string_is_not_read_as_letters():
    with pytest.raises(TypeError):
        assert_allowed("observed_temp_f")


def test_all_weather_columns_carry_the_prefix(make_game):
    """The policy works by name, so every weather value must be named this way."""
    entry, box = make_game(
        weather={"temp": "61", "condition": "Drizzle-X", "wind": "9 mph, X"}
    )
    row = tables.build_tables([entry], {1: box})["games"].iloc[0]
    weather = (61, "Drizzle-X", "9 mph, X")
    holding = {name for name, value in row.items() if value in weather}
    assert len(holding) == 3
    assert all(name.startswith(dataset.OBSERVED_PREFIX) for name in holding)


def test_load_games_never_returns_observed_columns(table, tmp_path):
    path = tmp_path / "games.csv.gz"
    table.to_csv(path, index=False)
    assert any(c.startswith(dataset.OBSERVED_PREFIX) for c in table.columns)
    games = dataset.load_games(path)
    assert not [c for c in games.columns if c.startswith(dataset.OBSERVED_PREFIX)]
    assert set(table.columns) - set(games.columns) == {
        "observed_temp_f", "observed_condition", "observed_wind",
    }
