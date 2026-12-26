"""Score one predictor on the lockbox seasons, once.

Usage:
    python -m nrfi.lockbox nrfi.baselines:starting_pitchers
    python -m nrfi.lockbox my_module:my_predictor --force

The predictor is named ``module:function`` and follows ``split.Predictor``.

The first run is the honest one. Any later run needs ``--force``, and the log
records that it was used. Scores are written to the log before they are printed,
so nobody can see a result that was not recorded. A run that fails before
producing scores is not logged and does not use up the attempt.
"""

import argparse
import importlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from nrfi import config, dataset, metrics, split


class LockboxError(Exception):
    """The lockbox must not be opened, for the reason given."""


def load_predictor(name: str) -> split.Predictor:
    """Return the function called ``module:function``."""
    module_name, _, function_name = name.partition(":")
    try:
        predictor = getattr(importlib.import_module(module_name), function_name)
    except (ImportError, AttributeError, ValueError) as error:
        raise LockboxError(f"cannot load predictor {name!r}: {error}") from error
    if not callable(predictor):
        raise LockboxError(f"{name!r} is not a function")
    return predictor


def clean_commit(root: Path) -> str:
    """Return the current commit hash, refusing if any change is uncommitted."""

    def git(*arguments: str) -> str:
        try:
            result = subprocess.run(
                ["git", *arguments],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            )
        except (OSError, subprocess.CalledProcessError) as error:
            raise LockboxError(f"git {arguments[0]} failed: {error}") from error
        return result.stdout.strip()

    if git("status", "--porcelain"):
        raise LockboxError(
            "there are uncommitted changes, so the logged commit would not be the "
            "code that was scored. Commit first"
        )
    return git("rev-parse", "HEAD")


def read_log(path: Path) -> list[dict]:
    """Return past runs. An unreadable log is an error, not an empty one."""
    if not path.exists():
        return []
    try:
        runs = json.loads(path.read_text())
    except ValueError as error:
        raise LockboxError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(runs, list):
        raise LockboxError(f"{path} should contain a list of runs")
    return runs


def _score(predictor: split.Predictor) -> pd.DataFrame:
    """Return lockbox scores by season, after checking every game was forecast."""
    games = dataset.load_games()
    predictions = split.walk_forward(games, predictor, config.LOCKBOX_SEASONS)
    expected = games.loc[games["season"].isin(config.LOCKBOX_SEASONS), "game_pk"]
    if sorted(predictions["game_pk"]) != sorted(expected):
        raise LockboxError("the forecasts do not cover each lockbox game exactly once")
    return metrics.score_by_season(predictions)


def open_lockbox(name: str, force: bool = False) -> pd.DataFrame:
    """Score predictor ``name``, append the run to the log, and return the scores.

    Raises:
        LockboxError: if the lockbox was opened before and ``force`` is False, if
            there are uncommitted changes, or if the run cannot be trusted.
    """
    runs = read_log(config.LOCKBOX_LOG)
    if runs and not force:
        raise LockboxError(
            f"already opened on {runs[0]['timestamp_utc']} for "
            f"{runs[0]['predictor']}. Use --force to run again; it will be logged"
        )
    commit = clean_commit(config.PROJECT_ROOT)
    scores = _score(load_predictor(name))
    runs.append(
        {
            "run": len(runs) + 1,
            "forced": force,
            "predictor": name,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "git_commit": commit,
            "seasons": list(config.LOCKBOX_SEASONS),
            "scores": json.loads(scores.to_json(orient="index", double_precision=6)),
        }
    )
    # Write beside the log and rename, so a crash cannot destroy earlier runs.
    config.LOCKBOX_LOG.parent.mkdir(parents=True, exist_ok=True)
    temporary = config.LOCKBOX_LOG.with_suffix(".tmp")
    temporary.write_text(json.dumps(runs, indent=2) + "\n")
    os.replace(temporary, config.LOCKBOX_LOG)
    return scores


def main(argv: list[str] | None = None) -> int:
    """Run from the command line. Returns 1 if the lockbox stays closed."""
    parser = argparse.ArgumentParser(description="Score the lockbox seasons once.")
    parser.add_argument("predictor", help="module:function")
    parser.add_argument(
        "--force", action="store_true", help="run again; recorded in the log"
    )
    arguments = parser.parse_args(argv)
    try:
        scores = open_lockbox(arguments.predictor, arguments.force)
    except (LockboxError, NotImplementedError) as error:
        print(f"Lockbox not opened: {error}")
        return 1
    print(scores.round(4).to_string())
    print(f"\nLogged to {config.LOCKBOX_LOG}. Commit that file now.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
