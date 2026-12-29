"""Tests that the chart shows the same numbers as the data report."""

import pandas as pd
import pytest

from nrfi import config, plots, validate


@pytest.fixture
def games():
    """Two seasons of different length: 30 of 100 NRFI, then 30 of 50."""
    labels = [1] * 30 + [0] * 70 + [1] * 30 + [0] * 20
    return pd.DataFrame(
        {
            "season": [2021] * 100 + [2022] * 50,
            "nrfi": labels,
            "away_first_inning_runs": [1 - label for label in labels],
            "home_first_inning_runs": 0,
        }
    )


def test_points_and_intervals_match_the_data_report(games):
    rates = validate.nrfi_rate_by_season(games)
    (axes,) = plots.nrfi_rate_figure(games).axes
    (container,) = axes.containers
    points, _, (bars,) = container
    assert list(points.get_xdata()) == [2021, 2022]
    assert list(points.get_ydata()) == pytest.approx(rates["nrfi_rate"].tolist())
    segments = bars.get_segments()
    assert [s[0][1] for s in segments] == pytest.approx(rates["ci_low"].tolist())
    assert [s[1][1] for s in segments] == pytest.approx(rates["ci_high"].tolist())


def test_overall_line_pools_games_not_seasons(games):
    (axes,) = plots.nrfi_rate_figure(games).axes
    (line,) = [entry for entry in axes.lines if entry.get_linestyle() == "--"]
    assert line.get_ydata()[0] == pytest.approx(60 / 150)  # Not (0.3 + 0.6) / 2.


def test_unlabelled_games_are_ignored(games):
    extra = games.head(1).assign(nrfi=None)
    (axes,) = plots.nrfi_rate_figure(pd.concat([games, extra])).axes
    assert axes.containers[0][0].get_ydata()[0] == pytest.approx(0.3)


def test_text_states_the_takeaway_and_units(games):
    figure = plots.nrfi_rate_figure(games)
    assert any("30.0% to 60.0%" in text.get_text() for text in figure.texts)
    assert figure.axes[0].get_xlabel() == "Season"
    assert "%" in figure.axes[0].get_ylabel()


def test_main_saves_the_chart(games, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(config, "FIGURES_DIR", tmp_path / "figures")
    games.to_csv(tmp_path / "games.csv.gz", index=False)
    assert plots.main() == 0
    saved = tmp_path / "figures" / plots.RATE_CHART
    assert saved.read_bytes().startswith(b"\x89PNG")
