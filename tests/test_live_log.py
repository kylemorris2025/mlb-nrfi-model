"""Tests for the live log's row rules and its append-only guarantee."""

import subprocess
from datetime import datetime, timezone

import pytest

from nrfi import live_log

NOW = datetime(2027, 4, 2, tzinfo=timezone.utc)
VALID = {
    "game_pk": "900001",
    "game_date": "2027-04-01",
    "prediction_timestamp_utc": "2027-04-01T16:00:00Z",
    "scheduled_start_utc": "2027-04-01T17:05:00Z",
    "model_version": "test-1",
    "git_commit": "a" * 40,
    "probability": "0.512",
    "probable_away_starter_id": "100",
    "probable_home_starter_id": "200",
    "lineup_posted": "true",
    "market_name": "",
    "market_price": "",
    "market_fee_multiplier": "",
    "market_timestamp_utc": "",
}
MARKET = {
    "market_name": "Test market",
    "market_price": "0.52",
    "market_fee_multiplier": "1",
    "market_timestamp_utc": "2027-04-01T15:59:00Z",
}


def _log(*rows):
    """Return log content made of ``VALID`` with each row's changes applied."""
    lines = [",".join(live_log.COLUMNS)]
    lines += [",".join({**VALID, **row}.values()) for row in rows]
    return ("\n".join(lines) + "\n").encode()


def test_schema_columns_match_the_fixture():
    assert tuple(VALID) == live_log.COLUMNS


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [{}],
        [MARKET],
        [{"scheduled_start_utc": "2027-04-02T02:10:00Z"}],  # Evening, next UTC day.
        [{}, {"prediction_timestamp_utc": "2027-04-01T16:30:00Z"}],  # Updated.
        [{}, {"game_pk": "900002"}],
        [{}, {"model_version": "test-2"}],
    ],
)
def test_valid_logs_pass(rows):
    assert live_log.content_problems(_log(*rows), NOW) == []


@pytest.mark.parametrize("column", [c for c in VALID if not c.startswith("market")])
def test_required_fields_cannot_be_empty(column):
    assert live_log.content_problems(_log({column: ""}), NOW)


@pytest.mark.parametrize("missing", list(MARKET))
def test_market_fields_are_all_or_nothing(missing):
    problems = live_log.content_problems(_log({**MARKET, missing: ""}), NOW)
    assert any("all filled or all empty" in problem for problem in problems)


@pytest.mark.parametrize("value", ["0", "1", "0.0", "1.0", "1.2", "-0.1", "nan", "50%"])
@pytest.mark.parametrize("column", ["probability", "market_price"])
def test_probability_and_price_are_strictly_inside_0_and_1(column, value):
    problems = live_log.content_problems(_log({**MARKET, column: value}), NOW)
    assert any("strictly between 0 and 1" in problem for problem in problems)


@pytest.mark.parametrize("column", ["prediction_timestamp_utc", "market_timestamp_utc"])
@pytest.mark.parametrize("time", ["2027-04-01T17:05:00Z", "2027-04-01T17:05:01Z"])
def test_nothing_is_logged_at_or_after_the_start(column, time):
    problems = live_log.content_problems(_log({**MARKET, column: time}), NOW)
    assert f"row 1: {column} is not before the scheduled start" in problems


@pytest.mark.parametrize(
    "change, message",
    [
        ({"prediction_timestamp_utc": "2027-04-01T16:00:00"}, "must be UTC"),
        ({"prediction_timestamp_utc": "2027-04-01T12:00:00-04:00"}, "must be UTC"),
        ({"scheduled_start_utc": "2027-04-05T17:05:00Z"}, "does not fall on"),
        ({"git_commit": "abc123"}, "40-character"),
        ({"lineup_posted": "True"}, "true or false"),
        ({"game_pk": "12.0"}, "whole number"),
        ({"probable_home_starter_id": "100"}, "same player"),
    ],
)
def test_malformed_values_are_rejected(change, message):
    problems = live_log.content_problems(_log(change), NOW)
    assert any(message in problem for problem in problems)


@pytest.mark.parametrize("value", ["0", "0.5", "1", "1.0", "2"])
def test_fee_multiplier_accepts_plain_decimals(value):
    row = {**MARKET, "market_fee_multiplier": value}
    assert live_log.content_problems(_log(row), NOW) == []


@pytest.mark.parametrize("value", ["-1", "nan", "50%", "1e0", ".5"])
def test_bad_fee_multiplier_is_rejected(value):
    problems = live_log.content_problems(
        _log({**MARKET, "market_fee_multiplier": value}), NOW
    )
    assert any("zero or more" in problem for problem in problems)


def test_future_prediction_is_rejected():
    early = datetime(2027, 4, 1, 12, tzinfo=timezone.utc)
    problems = live_log.content_problems(_log({}), early)
    assert any("in the future" in problem for problem in problems)


def test_repeated_and_out_of_order_rows_are_rejected():
    earlier = {"prediction_timestamp_utc": "2027-04-01T15:00:00Z"}
    assert "row 2: repeats an earlier prediction" in live_log.content_problems(
        _log({}, {}), NOW
    )
    assert "row 2: older than the row above it" in live_log.content_problems(
        _log({}, earlier), NOW
    )


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"game_pk,probability\n",
        _log({}).replace(b"\n", b"\r\n"),
        _log({}).rstrip(b"\n"),
        _log({}) + b"1,2,3\n",
        b"\xff\xfe",
    ],
)
def test_broken_files_are_rejected(content):
    assert live_log.content_problems(content, NOW)


# --- Append-only, against a real temporary git repository ---


@pytest.fixture
def repo(tmp_path):
    """A repository whose HEAD holds a log with two rows."""

    class Repo:
        log = tmp_path / "predictions" / live_log.LOG_NAME
        original = _log({}, {"game_pk": "900002"})

        def git(self, *arguments):
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
            subprocess.run(
                ["git", *identity, "-c", "commit.gpgsign=false", *arguments],
                cwd=tmp_path,
                check=True,
                capture_output=True,
            )

        def commit(self):
            self.git("add", "-A")
            self.git("commit", "-m", "update")

        def problems(self):
            return live_log.find_problems(tmp_path, NOW)

    result = Repo()
    result.git("init")
    result.log.parent.mkdir()
    result.log.write_bytes(result.original)
    result.commit()
    return result


def test_unchanged_and_appended_logs_pass(repo):
    assert repo.problems() == []
    repo.log.write_bytes(_log({}, {"game_pk": "900002"}, {"game_pk": "900003"}))
    assert repo.problems() == []
    repo.commit()
    assert repo.problems() == []


@pytest.mark.parametrize(
    "tampered",
    [
        _log({"probability": "0.6"}, {"game_pk": "900002"}),
        _log({"probability": "0.5120"}, {"game_pk": "900002"}),  # Same number.
        _log({}),
        _log({"game_pk": "900002"}),
        _log({"game_pk": "900002"}, {}),
        _log({}, {"game_pk": "900003"}, {"game_pk": "900002"}),
    ],
    ids=[
        "edited",
        "reformatted",
        "last deleted",
        "first deleted",
        "reordered",
        "inserted",
    ],
)
@pytest.mark.parametrize("committed", [False, True])
def test_changing_existing_rows_is_rejected(repo, tampered, committed):
    # Each tampered log is well formed, so only the history can expose it.
    assert live_log.content_problems(tampered, NOW) == []
    repo.log.write_bytes(tampered)
    if committed:
        repo.commit()
    assert any("edited or deleted" in problem for problem in repo.problems())


@pytest.mark.parametrize("has_row", [False, True])
def test_header_is_fixed_once_a_row_is_committed(repo, has_row):
    repo.git("checkout", "--orphan", "fresh")
    repo.log.write_bytes(_log({}) if has_row else _log())
    repo.commit()
    renamed = repo.log.read_bytes().replace(b"market_name", b"market_label", 1)
    repo.log.write_bytes(renamed)
    problems = live_log.append_only_problems(
        repo.log.parents[1], f"predictions/{live_log.LOG_NAME}"
    )
    assert bool(problems) is has_row


def test_deleting_the_log_is_rejected(repo):
    repo.log.unlink()
    assert any("missing but was committed" in p for p in repo.problems())
    repo.git("commit", "-am", "remove")
    repo.log.write_bytes(repo.original)
    repo.commit()
    assert any("deleted in commit" in problem for problem in repo.problems())


def test_the_real_log_is_valid():
    if not (live_log.config.PROJECT_ROOT / ".git").exists():
        pytest.skip("requires a git checkout")
    assert live_log.find_problems() == []
