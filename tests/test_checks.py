"""Tests for the figures behind the README, on small made-up data."""

import math

import pandas as pd
import pytest

from nrfi import checks


def _games(counts):
    """Build labelled games from {season: (NRFI games, other games)}."""
    rows = [
        {"season": season, "nrfi": label}
        for season, (yes, no) in counts.items()
        for label in [1] * yes + [0] * no
    ]
    games = pd.DataFrame(rows)
    games["game_pk"] = range(1, len(games) + 1)
    games["date"] = games["season"].astype(str) + "-06-01"
    return games


@pytest.mark.parametrize(
    "statistic, degrees, expected",
    [
        # Critical values from standard printed chi-square tables.
        (3.841, 1, 0.05),
        (5.991, 2, 0.05),
        (7.815, 3, 0.05),
        (11.070, 5, 0.05),
        (15.507, 8, 0.05),
        (20.090, 8, 0.01),
        (0, 4, 1.0),
        (0, 3, 1.0),
    ],
)
def test_chi_square_tail_matches_printed_tables(statistic, degrees, expected):
    assert checks.chi_square_tail(statistic, degrees) == pytest.approx(
        expected, abs=5e-5
    )


def test_season_rate_test_by_hand():
    # 60 of 100 and 40 of 100, so 50 expected in each of four cells:
    # statistic = 4 * 10^2 / 50 = 8 with one degree of freedom.
    result = checks.season_rate_test(_games({2021: (60, 40), 2022: (40, 60)}))
    assert result["statistic"] == pytest.approx(8)
    assert result["degrees"] == 1
    assert result["p_value"] == pytest.approx(math.erfc(2))
    assert result["lowest"] == (2022, 0.4)
    assert result["highest"] == (2021, 0.6)


def test_equal_rates_show_no_difference():
    result = checks.season_rate_test(_games({2021: (5, 5), 2022: (20, 20)}))
    assert result["statistic"] == pytest.approx(0)
    assert result["p_value"] == pytest.approx(1)


def test_unlabelled_games_are_not_counted():
    games = _games({2021: (6, 4), 2022: (4, 6)})
    games.loc[0, "nrfi"] = None
    assert checks.season_rate_test(games)["games"] == 19


def _play(inning, half, away=0, home=0):
    return {
        "about": {"inning": inning, "halfInning": half},
        "result": {"awayScore": away, "homeScore": home},
    }


@pytest.mark.parametrize(
    "plays, expected",
    [
        ([_play(1, "top"), _play(1, "bottom"), _play(2, "top", away=3)], 1),
        ([_play(1, "top", away=1), _play(1, "bottom", away=1)], 0),
        ([_play(1, "top"), _play(1, "bottom", home=2)], 0),
        ([_play(1, "top", away=1)], 0),  # Scored, whatever happened next.
        ([_play(1, "top")], None),  # The bottom half is absent.
        ([], None),
    ],
)
def test_label_from_plays(plays, expected):
    assert checks.label_from_plays({"allPlays": plays}) == expected


def test_audit_reports_wrong_and_unknown_labels():
    sample = _games({2021: (2, 1)})
    scoreless = {"allPlays": [_play(1, "top"), _play(1, "bottom")]}
    plays = {1: scoreless, 2: {"allPlays": []}, 3: scoreless}  # Game 3 is stored 0.
    audit = checks.audit_labels(sample, plays).set_index("game_pk")
    assert audit["matches"].to_dict() == {1: True, 2: False, 3: False}
    assert pd.isna(audit.loc[2, "derived"])


def test_audit_sample_is_repeatable_and_ignores_row_order():
    games = _games({2021: (30, 30)})
    games.loc[0, "nrfi"] = None
    first = checks.audit_sample(games, size=20)
    second = checks.audit_sample(games[::-1], size=20)
    assert first["game_pk"].tolist() == second["game_pk"].tolist()
    assert first["game_pk"].is_unique
    assert 1 not in checks.audit_sample(games, size=59)["game_pk"].tolist()


def test_few_starts_share():
    # Pitcher 1 starts three times; pitchers 2, 3 and 4 start once each.
    games = pd.DataFrame(
        {
            "game_pk": [1, 2, 3],
            "season": 2021,
            "date": "2021-06-01",
            "completed_date": "2021-06-01",
            "home_starter_id": [1, 1, 1],
            "away_starter_id": [2, 3, 4],
            "home_first_inning_runs": 0,
            "away_first_inning_runs": 0,
        }
    )
    row = checks.few_starts_share(games, fewer_than=3).loc[2021]
    assert (row["starters"], row["few"], row["share"]) == (4, 3, 0.75)
    assert checks.few_starts_share(games, fewer_than=4).loc[2021, "share"] == 1


def test_rate_standard_error():
    assert checks.rate_standard_error(0.5, 100) == pytest.approx(0.05)
    with pytest.raises(ValueError):
        checks.rate_standard_error(0.5, 0)


def _times(*pairs):
    return {
        "allPlays": [
            {"about": {"inning": inning, "startTime": start, "endTime": end}}
            for inning, start, end in pairs
        ]
    }


@pytest.mark.parametrize(
    "plays",
    [
        # Suspended between two plays, then in the middle of one.
        _times(
            (1, "2024-06-01T00:00:00Z", "2024-06-01T00:05:00Z"),
            (1, "2024-06-01T10:05:00Z", "2024-06-01T10:06:00Z"),
            (2, "2024-06-09T00:00:00Z", "2024-06-09T00:01:00Z"),
        ),
        _times((1, "2024-06-01T00:00:00Z", "2024-06-01T10:00:00Z")),
    ],
    ids=["between plays", "during a play"],
)
def test_longest_pause_is_found_wherever_it_falls(plays):
    assert checks.longest_first_inning_pause(plays) == pytest.approx(10)


def test_zero_temperature_games(make_game):
    zero, _ = make_game(game_pk=1, weather={"temp": "0", "condition": "Dome"})
    warm, _ = make_game(game_pk=2)
    unknown, _ = make_game(game_pk=3, weather={})
    assert checks.zero_temperature_games([zero, warm, unknown]) == [
        ("2024-06-01", 1, "Dome")
    ]


def test_report_lists_every_mismatch():
    sample = _games({2021: (1, 1), 2022: (1, 0)})
    scoreless = {"allPlays": [_play(1, "top"), _play(1, "bottom")]}
    audit = checks.audit_labels(
        sample, {1: scoreless, 2: scoreless, 3: {"allPlays": []}}
    )
    report = checks.render_claims(
        rate_test=checks.season_rate_test(sample),
        audit=audit,
        few_starts=pd.DataFrame(
            {"starters": [4], "few": [3], "share": [0.75]}, index=[2021]
        ),
        counts={"all": 10, "kept": 8},
        unlabelled=sample.head(1),
        interrupted=sample.head(1).assign(hours=48.0),
        zero_degrees=[("2024-06-01", 1, "Dome")],
    )
    assert "- Matched: 1 of 3" in report
    assert "- 2021-06-01, game 2: stored 0, derived 1" in report
    assert "- 2022-06-01, game 3: stored 1, derived unknown" in report
    assert "| 2021 | 4 | 3 | 75.0% |" in report
    assert "48.0 hours (2.0 days)" in report
