"""Tests that validation passes clean data and catches corrupted data."""

import pytest

from nrfi import tables, validate


@pytest.fixture
def built(make_game, monkeypatch):
    """Four clean 2024 games, two of them NRFI."""
    monkeypatch.setattr(validate, "EXPECTED_GAMES", {2024: 4})
    firsts = [(0, 0), (0, 0), (1, 0), (0, 2)]
    pairs = [
        make_game(game_pk=pk, innings=(first, (1, 1)))
        for pk, first in enumerate(firsts, start=1)
    ]
    return tables.build_tables(
        [entry for entry, _ in pairs], {e["gamePk"]: box for e, box in pairs}
    )


def test_clean_data_passes(built):
    assert validate.find_problems(built) == []


@pytest.mark.parametrize(
    "column, value, message",
    [
        ("game_pk", 2, "duplicate"),
        ("completed_date", "2024-05-31", "completed before"),
        ("date", "2023-06-01", "outside season"),
        ("home_score", 9, "do not add up"),
        ("nrfi", 0, "label contradicts"),
        ("home_team_id", 1, "plays itself"),
    ],
)
def test_corruption_is_caught(built, column, value, message):
    built["games"].loc[0, column] = value
    assert any(message in problem for problem in validate.find_problems(built))


def test_incomplete_season_is_caught(built):
    built["games"] = built["games"].iloc[:3]
    assert "2024: 3 games, expected 4" in validate.find_problems(built)


def test_missing_values_are_counted(built):
    built["games"].loc[0, "home_starter_id"] = None
    built["lineups"] = built["lineups"].iloc[1:]
    row = validate.missing_values(built).loc[2024]
    assert row.to_dict() == {
        "label": 0, "starter": 1, "lineup": 1, "temperature": 0, "wind": 0,
    }


def test_absent_linescore_is_missing_not_a_contradiction(make_game, monkeypatch):
    # Seen in real data: games 746402 and 745873 have a score but no innings.
    monkeypatch.setattr(validate, "EXPECTED_GAMES", {})
    entry, box = make_game(linescore={"innings": []})
    built = tables.build_tables([entry], {1: box})
    assert validate.find_problems(built) == []
    assert validate.missing_values(built).loc[2024, "label"] == 1


def test_rate_and_interval(built):
    row = validate.nrfi_rate_by_season(built["games"]).loc[2024]
    assert row["nrfi_rate"] == 0.5
    assert row["away_scoreless"] == 0.75
    assert row["ci_high"] - row["nrfi_rate"] == pytest.approx(1.96 * 0.25)


def test_report_renders(built):
    assert "| 2024 | 4 | 50.0% |" in validate.render_report(built)
