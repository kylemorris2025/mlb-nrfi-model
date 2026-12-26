"""Checks on the project layout and on what git will and will not track."""

import shutil
import subprocess

import pytest

from nrfi import config


def _is_ignored(relative_path: str) -> bool:
    """Return True if git would ignore ``relative_path`` (it need not exist)."""
    if shutil.which("git") is None or not (config.PROJECT_ROOT / ".git").exists():
        pytest.skip("requires a git checkout")
    result = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", relative_path],
        cwd=config.PROJECT_ROOT,
    )
    # 0 = ignored, 1 = not ignored, anything else is a git error.
    assert result.returncode in (0, 1)
    return result.returncode == 0


@pytest.mark.parametrize(
    "directory",
    [
        config.RAW_DIR,
        config.PROCESSED_DIR,
        config.PREDICTIONS_DIR,
        config.FIGURES_DIR,
    ],
)
def test_configured_directories_exist(directory):
    assert directory.is_dir()


@pytest.mark.parametrize(
    "path", ["data/raw/2024/game.json", "data/processed/games.csv", ".env"]
)
def test_data_and_secrets_are_ignored(path):
    assert _is_ignored(path)


@pytest.mark.parametrize(
    "path", ["predictions/2027.csv", "reports/figures/calibration.png"]
)
def test_predictions_and_figures_are_tracked(path):
    assert not _is_ignored(path)
