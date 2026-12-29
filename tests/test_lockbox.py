"""Tests that the lockbox seasons stay apart and are scored only once."""

import json
import math
import subprocess

import pandas as pd
import pytest

from nrfi import baselines, config, dataset, lockbox, score_baselines, split

PREDICTOR = "nrfi.baselines:league_average"
BASELINE = "nrfi.baselines:starting_pitchers"


@pytest.fixture
def games(monkeypatch):
    """Two games in every season, served in place of the real data."""
    seasons = [season for season in config.SEASONS for _ in range(2)]
    table = pd.DataFrame(
        {"game_pk": range(len(seasons)), "season": seasons, "nrfi": [0, 1] * 9}
    )
    table["date"] = pd.to_datetime(table["season"].astype(str) + "-06-01")
    monkeypatch.setattr(dataset, "load_games", lambda: table)
    return table


@pytest.fixture
def calls(monkeypatch):
    """Replace ``walk_forward`` with a constant forecast and record its inputs."""
    recorded = []

    def fake(games, predict, test_seasons):
        recorded.append((games, tuple(test_seasons)))
        return games[games["season"].isin(test_seasons)].assign(probability=0.5)

    monkeypatch.setattr(split, "walk_forward", fake)
    return recorded


@pytest.fixture
def log(monkeypatch, tmp_path, games, calls):
    """Point the lockbox at a temporary log and a clean fake commit."""
    path = tmp_path / "reports" / "lockbox_log.json"
    monkeypatch.setattr(config, "LOCKBOX_LOG", path)
    monkeypatch.setattr(lockbox, "clean_commit", lambda root: "abc123")
    return path


def test_test_seasons_never_overlap_the_lockbox():
    overlap = set(split.TEST_SEASONS) & set(config.LOCKBOX_SEASONS)
    assert not overlap, f"split.TEST_SEASONS includes lockbox seasons {overlap}"


def test_development_and_lockbox_seasons_are_separate_and_available():
    development, held_back = config.DEVELOPMENT_SEASONS, config.LOCKBOX_SEASONS
    assert max(development) < min(held_back)
    assert {*development, *held_back} <= set(config.SEASONS)


def test_score_baselines_never_sees_lockbox_games(games, calls, capsys):
    assert score_baselines.main() == 0
    assert len(calls) == 2
    for seen, test_seasons in calls:
        assert test_seasons == config.DEVELOPMENT_SEASONS
        assert not set(seen["season"]) & set(config.LOCKBOX_SEASONS)
        assert seen["season"].min() == min(config.SEASONS)  # History is kept.


def test_first_run_is_logged(log, calls):
    assert lockbox.main([PREDICTOR]) == 0
    (run,) = json.loads(log.read_text())
    assert run["run"] == 1
    assert run["forced"] is False
    assert run["predictor"] == PREDICTOR
    assert run["git_commit"] == "abc123"
    assert pd.Timestamp(run["timestamp_utc"]).utcoffset() == pd.Timedelta(0)
    assert run["seasons"] == list(config.LOCKBOX_SEASONS)
    assert run["scores"]["All"]["games"] == 4
    assert run["scores"]["All"]["brier"] == 0.25
    assert calls[0][1] == config.LOCKBOX_SEASONS


def test_run_without_a_baseline_says_so_in_the_log(log):
    run = lockbox.open_lockbox(PREDICTOR)
    assert run["baseline"] is None
    assert "log_loss_minus_baseline" not in run


def test_baseline_is_scored_on_the_same_games_in_one_run(log, monkeypatch, capsys):
    # The predictor leans the right way on every game; the baseline sits at 50%.
    def fake(games, predict, seasons):
        chosen = games[games["season"].isin(seasons)]
        if predict is baselines.league_average:
            return chosen.assign(probability=chosen["nrfi"].map({1: 0.6, 0: 0.4}))
        return chosen.assign(probability=0.5)[::-1]  # Row order must not matter.

    monkeypatch.setattr(split, "walk_forward", fake)
    assert lockbox.main([PREDICTOR, "--baseline", BASELINE]) == 0
    (run,) = json.loads(log.read_text())
    assert (run["predictor"], run["baseline"]) == (PREDICTOR, BASELINE)
    assert run["scores"]["All"]["log_loss"] == pytest.approx(-math.log(0.6), abs=1e-6)
    assert run["baseline_scores"]["All"]["brier"] == 0.25
    difference = run["log_loss_minus_baseline"]
    assert difference["mean"] == pytest.approx(math.log(0.5 / 0.6), abs=1e-6)
    assert difference["standard_error"] == 0  # Every game improves equally.
    assert "Negative favors the predictor" in capsys.readouterr().out


def test_failing_baseline_logs_and_shows_nothing(log, monkeypatch, capsys):
    def fake(games, predict, seasons):
        if predict is baselines.starting_pitchers:
            raise NotImplementedError("TODO")
        return games[games["season"].isin(seasons)].assign(probability=0.5)

    monkeypatch.setattr(split, "walk_forward", fake)
    assert lockbox.main([PREDICTOR, "--baseline", BASELINE]) == 1
    assert not log.exists()
    assert "log_loss" not in capsys.readouterr().out


def test_predictor_cannot_be_its_own_baseline(log):
    with pytest.raises(lockbox.LockboxError, match="same function"):
        lockbox.open_lockbox(PREDICTOR, baseline=PREDICTOR)
    assert not log.exists()


def test_second_run_is_refused_even_for_another_predictor(log, calls, capsys):
    lockbox.main([PREDICTOR])
    before = log.read_text()
    assert lockbox.main([BASELINE]) == 1
    assert "already opened" in capsys.readouterr().out
    assert log.read_text() == before
    assert len(calls) == 1  # Refused before any forecast was made.


def test_force_reruns_and_is_recorded(log):
    lockbox.main([PREDICTOR])
    (first,) = json.loads(log.read_text())
    assert lockbox.main([PREDICTOR, "--force"]) == 0
    runs = json.loads(log.read_text())
    assert runs[0] == first
    assert [run["forced"] for run in runs] == [False, True]
    assert runs[1]["run"] == 2


def test_unwritten_code_does_not_use_up_the_attempt(log, monkeypatch, capsys):
    def unwritten(*args):
        raise NotImplementedError("TODO")

    monkeypatch.setattr(split, "walk_forward", unwritten)
    assert lockbox.main([PREDICTOR]) == 1
    assert not log.exists()


def test_incomplete_forecasts_are_not_logged(log, monkeypatch):
    monkeypatch.setattr(
        split,
        "walk_forward",
        lambda games, predict, seasons: games[
            games["season"] == seasons[0]
        ].assign(probability=0.5),
    )
    with pytest.raises(lockbox.LockboxError, match="exactly once"):
        lockbox.open_lockbox(PREDICTOR)
    assert not log.exists()


@pytest.mark.parametrize("content", ["not json", "{}"])
def test_damaged_log_is_not_treated_as_empty(log, content):
    log.parent.mkdir()
    log.write_text(content)
    with pytest.raises(lockbox.LockboxError):
        lockbox.open_lockbox(PREDICTOR, force=True)
    assert log.read_text() == content


@pytest.mark.parametrize(
    "name",
    [
        "",
        "nrfi.baselines",
        "nrfi.baselines:absent",
        "absent:f",
        "nrfi.config:SEASONS",
    ],
)
def test_bad_predictor_name_is_refused(name):
    with pytest.raises(lockbox.LockboxError):
        lockbox.load_predictor(name)


def test_predictor_is_found_by_name():
    assert lockbox.load_predictor(PREDICTOR) is baselines.league_average


def test_uncommitted_changes_are_refused(tmp_path):
    def git(*arguments):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(
            ["git", *identity, "-c", "commit.gpgsign=false", *arguments],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git("init")
    (tmp_path / "model.py").write_text("a = 1\n")
    git("add", ".")
    git("commit", "-m", "first")
    assert len(lockbox.clean_commit(tmp_path)) == 40

    (tmp_path / "model.py").write_text("a = 2\n")
    with pytest.raises(lockbox.LockboxError, match="uncommitted"):
        lockbox.clean_commit(tmp_path)
    git("commit", "-am", "second")
    (tmp_path / "new_model.py").write_text("")  # Untracked code counts too.
    with pytest.raises(lockbox.LockboxError, match="uncommitted"):
        lockbox.clean_commit(tmp_path)
