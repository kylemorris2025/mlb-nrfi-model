"""Validate the live prediction log, ``predictions/live_log.csv``.

Usage:
    python -m nrfi.live_log

``predictions/SCHEMA.md`` explains every column and rule. This module only checks
the log. It never writes to it.

The log is append-only. The file must begin, byte for byte, with every version of
it ever committed on this branch. Comparing with HEAD alone would miss an edit
that had already been committed.
"""

import csv
import io
import re
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from nrfi import config

LOG_NAME = "live_log.csv"

COLUMNS = (
    "game_pk",
    "game_date",
    "prediction_timestamp_utc",
    "scheduled_start_utc",
    "model_version",
    "git_commit",
    "probability",
    "probable_away_starter_id",
    "probable_home_starter_id",
    "lineup_posted",
    "market_name",
    "market_price",
    "market_fee_multiplier",
    "market_timestamp_utc",
)
MARKET_COLUMNS = (
    "market_name",
    "market_price",
    "market_fee_multiplier",
    "market_timestamp_utc",
)


def _parse_id(text: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", text):
        raise ValueError("must be a positive whole number")
    return int(text)


def _parse_date(text: str) -> date:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError("must look like 2027-04-01")
    return date.fromisoformat(text)


def _parse_time(text: str) -> datetime:
    if not re.fullmatch(r"[0-9-]{10}T[0-9:]{8}Z", text):
        raise ValueError("must be UTC and look like 2027-04-01T17:05:00Z")
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _parse_fraction(text: str) -> float:
    if not re.fullmatch(r"[0-9]*\.?[0-9]+", text) or not 0 < float(text) < 1:
        raise ValueError("must be a plain decimal strictly between 0 and 1")
    return float(text)


def _parse_multiplier(text: str) -> float:
    # Zero is allowed: it means trading was free.
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", text):
        raise ValueError("must be a plain decimal, zero or more")
    return float(text)


def _parse_bool(text: str) -> bool:
    if text not in ("true", "false"):
        raise ValueError("must be true or false")
    return text == "true"


def _parse_commit(text: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", text):
        raise ValueError("must be a full 40-character commit hash")
    return text


def _parse_name(text: str) -> str:
    if not text or text != text.strip():
        raise ValueError("must not be blank or have spaces at either end")
    return text


PARSERS = {
    "game_pk": _parse_id,
    "game_date": _parse_date,
    "prediction_timestamp_utc": _parse_time,
    "scheduled_start_utc": _parse_time,
    "model_version": _parse_name,
    "git_commit": _parse_commit,
    "probability": _parse_fraction,
    "probable_away_starter_id": _parse_id,
    "probable_home_starter_id": _parse_id,
    "lineup_posted": _parse_bool,
    "market_name": _parse_name,
    "market_price": _parse_fraction,
    "market_fee_multiplier": _parse_multiplier,
    "market_timestamp_utc": _parse_time,
}


def _row_problems(row: dict[str, str], now: datetime) -> tuple[dict, list[str]]:
    """Return the values that could be parsed, and what is wrong with the row."""
    values, problems = {}, []
    empty_market = [column for column in MARKET_COLUMNS if not row[column]]
    if 0 < len(empty_market) < len(MARKET_COLUMNS):
        problems.append("market fields must be all filled or all empty")
    for column, text in row.items():
        if column in empty_market:
            continue
        try:
            values[column] = PARSERS[column](text)
        except ValueError as error:
            problems.append(f"{column} {text!r}: {error}")

    start = values.get("scheduled_start_utc")
    for column in ("prediction_timestamp_utc", "market_timestamp_utc"):
        moment = values.get(column)
        if moment and start and moment >= start:
            problems.append(f"{column} is not before the scheduled start")
        if moment and moment > now:
            problems.append(f"{column} is in the future")
    day = values.get("game_date")
    # An evening game in North America starts on the next date in UTC.
    if day and start and start.date() - day not in (timedelta(0), timedelta(days=1)):
        problems.append("scheduled_start_utc does not fall on game_date")
    if (
        "probable_away_starter_id" in values
        and values["probable_away_starter_id"] == values.get("probable_home_starter_id")
    ):
        problems.append("both starters are the same player")
    return values, problems


def content_problems(content: bytes, now: datetime | None = None) -> list[str]:
    """Return every broken rule within one version of the log."""
    now = now or datetime.now(timezone.utc)
    try:
        text = content.decode("utf-8")
        lines = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    except (UnicodeDecodeError, csv.Error) as error:
        return [f"cannot read the log: {error}"]
    if not lines or tuple(lines[0]) != COLUMNS:
        return [f"the header must be exactly: {','.join(COLUMNS)}"]
    problems = []
    if "\r" in text or not text.endswith("\n"):
        problems.append("every line, including the last, must end with a plain newline")

    seen, latest = set(), None
    for number, cells in enumerate(lines[1:], start=1):
        if len(cells) != len(COLUMNS):
            problems.append(f"row {number}: {len(cells)} fields, not {len(COLUMNS)}")
            continue
        row = dict(zip(COLUMNS, cells, strict=False))  # Lengths checked above.
        values, found = _row_problems(row, now)
        problems += [f"row {number}: {problem}" for problem in found]

        made = values.get("prediction_timestamp_utc")
        key = (values.get("game_pk"), values.get("model_version"), made)
        if None not in key:
            if key in seen:
                problems.append(f"row {number}: repeats an earlier prediction")
            seen.add(key)
        if made:
            if latest and made < latest:
                problems.append(f"row {number}: older than the row above it")
            latest = max(made, latest or made)
    return problems


def _git(root: Path, *arguments: str) -> bytes:
    return subprocess.run(
        ["git", *arguments], cwd=root, check=True, capture_output=True
    ).stdout


def append_only_problems(root: Path, relative_path: str) -> list[str]:
    """Compare the log on disk with every version committed on this branch.

    Versions with no rows are skipped, so the columns are fixed from the first
    committed prediction onward.

    A shallow clone holds only recent versions, so automated checks need the full
    history.
    """
    path = root / relative_path
    current = path.read_bytes() if path.exists() else None
    commits = _git(
        root, "log", "--first-parent", "--format=%H", "--", relative_path
    ).split()
    problems = []
    for commit in (raw.decode() for raw in commits):
        if not _git(root, "ls-tree", commit, "--", relative_path):
            problems.append(f"the log was deleted in commit {commit[:10]}")
            continue
        committed = _git(root, "show", f"{commit}:{relative_path}")
        if current is None:
            return [f"the log is missing but was committed in {commit[:10]}"]
        if committed.count(b"\n") <= 1:
            continue  # Header only: columns may change until a row exists.
        if not current.startswith(committed):
            problems.append(
                f"rows committed in {commit[:10]} have been edited or deleted"
            )
    return problems


def find_problems(
    root: Path | None = None, now: datetime | None = None
) -> list[str]:
    """Return every problem with the live log. An empty list means it is valid."""
    root = root or config.PROJECT_ROOT
    relative_path = f"{config.PREDICTIONS_DIR.name}/{LOG_NAME}"
    problems = append_only_problems(root, relative_path)
    path = root / relative_path
    if path.exists():
        problems += content_problems(path.read_bytes(), now)
    elif not problems:
        problems.append(f"{relative_path} does not exist")
    return problems


def main() -> int:
    """Validate the log. Returns 1 if anything is wrong."""
    problems = find_problems()
    if problems:
        print("The live log is not valid:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("The live log is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
