"""Score one predictor on the lockbox seasons, once.

Usage:
    python -m nrfi.lockbox my_module:my_predictor
    python -m nrfi.lockbox my_module:my_predictor --baseline nrfi.baselines:league_average
    python -m nrfi.lockbox my_module:my_predictor --force

Predictors are named ``module:function`` and follow ``split.Predictor``.

A claim to beat a baseline needs both scored on the same games. ``--baseline``
does that within the single run, and logs the paired difference in log loss.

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


def _forecast(games: pd.DataFrame, predictor: split.Predictor) -> pd.DataFrame:
    """Return lockbox forecasts, after checking every game has exactly one."""
    predictions = split.walk_forward(games, predictor, config.LOCKBOX_SEASONS)
    expected = games.loc[games["season"].isin(config.LOCKBOX_SEASONS), "game_pk"]
    if sorted(predictions["game_pk"]) != sorted(expected):
        raise LockboxError("the forecasts do not cover each lockbox game exactly once")
    return predictions


def _scores_for_log(predictions: pd.DataFrame) -> dict:
    """Return scores by season as plain numbers that JSON can hold."""
    scores = metrics.score_by_season(predictions)
    return json.loads(scores.to_json(orient="index", double_precision=6))


def _compare(predictions: pd.DataFrame, reference: pd.DataFrame) -> dict:
    """Return the paired log loss difference. Negative favors the predictor."""
    paired = predictions.merge(
        reference[["game_pk", "probability"]],
        on="game_pk",
        suffixes=("", "_baseline"),
        validate="one_to_one",
    )
    mean, error = metrics.paired_log_loss_difference(
        paired["nrfi"], paired["probability"], paired["probability_baseline"]
    )
    return {"mean": round(mean, 6), "standard_error": round(error, 6)}


def open_lockbox(name: str, baseline: str | None = None, force: bool = False) -> dict:
    """Score predictor ``name``, append the run to the log, and return the entry.

    If ``baseline`` is given it is scored on the same games in the same run.
    Nothing is logged unless both succeed.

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
    if name == baseline:
        raise LockboxError("the predictor and the baseline are the same function")
    commit = clean_commit(config.PROJECT_ROOT)
    predictor = load_predictor(name)
    reference = load_predictor(baseline) if baseline else None

    games = dataset.load_games()
    predictions = _forecast(games, predictor)
    run = {
        "run": len(runs) + 1,
        "forced": force,
        "predictor": name,
        "baseline": baseline,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": commit,
        "seasons": list(config.LOCKBOX_SEASONS),
        "scores": _scores_for_log(predictions),
    }
    if reference:
        reference_predictions = _forecast(games, reference)
        run["baseline_scores"] = _scores_for_log(reference_predictions)
        run["log_loss_minus_baseline"] = _compare(predictions, reference_predictions)
    runs.append(run)
    # Write beside the log and rename, so a crash cannot destroy earlier runs.
    config.LOCKBOX_LOG.parent.mkdir(parents=True, exist_ok=True)
    temporary = config.LOCKBOX_LOG.with_suffix(".tmp")
    temporary.write_text(json.dumps(runs, indent=2) + "\n")
    os.replace(temporary, config.LOCKBOX_LOG)
    return run


def _print_scores(name: str, scores: dict) -> None:
    table = pd.DataFrame.from_dict(scores, orient="index")
    print(f"\n{name}\n{table.round(4).to_string()}")


def main(argv: list[str] | None = None) -> int:
    """Run from the command line. Returns 1 if the lockbox stays closed."""
    parser = argparse.ArgumentParser(description="Score the lockbox seasons once.")
    parser.add_argument("predictor", help="module:function")
    parser.add_argument(
        "--baseline", help="module:function to score on the same games and compare"
    )
    parser.add_argument(
        "--force", action="store_true", help="run again; recorded in the log"
    )
    arguments = parser.parse_args(argv)
    try:
        run = open_lockbox(arguments.predictor, arguments.baseline, arguments.force)
    except (LockboxError, NotImplementedError) as error:
        print(f"Lockbox not opened: {error}")
        return 1
    _print_scores(run["predictor"], run["scores"])
    if run["baseline"]:
        _print_scores(run["baseline"], run["baseline_scores"])
        difference = run["log_loss_minus_baseline"]
        print(
            f"\nLog loss, predictor minus baseline: {difference['mean']:+.5f} "
            f"(standard error {difference['standard_error']:.5f})"
        )
        print("Negative favors the predictor.")
    print(f"\nLogged to {config.LOCKBOX_LOG}. Commit that file now.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
