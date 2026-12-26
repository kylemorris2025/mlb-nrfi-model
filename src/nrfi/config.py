"""Project-wide constants: the random seed and where files live.

Paths are derived from this file's location, so code works from any working
directory as long as the package is installed in editable mode
(``pip install -e .``).
"""

from pathlib import Path

RANDOM_SEED = 42
"""Seed for every stochastic step. Pass it explicitly (e.g. ``random_state=``)."""

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = PROJECT_ROOT / "data" / "raw"
"""Untouched API responses. Written once, then only read. Not in git."""

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
"""Tables derived from ``RAW_DIR``. Safe to delete and rebuild. Not in git."""

PREDICTIONS_DIR = PROJECT_ROOT / "predictions"
"""Live forecasts. Append-only and committed to git."""

FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"
"""Plots used in the README. Committed to git."""

SEASONS = range(2018, 2027)
"""Seasons in the dataset. Only finished seasons belong here."""

DEVELOPMENT_SEASONS = (2021, 2022, 2023, 2024)
"""Seasons forecast while building and comparing models, as often as needed.

2018-2020 are not scored. They give the first forecasts three seasons of history.
"""

LOCKBOX_SEASONS = (2025, 2026)
"""Seasons scored once, at the very end, by ``nrfi.lockbox``.

Every choice made by looking at development scores fits those seasons a little,
so their scores end up flattering. Only seasons that influenced no choice give an
honest estimate. The two most recent are held back because they are closest to the
games a live forecast would face.

They are not perfectly unseen: their NRFI rates are in ``reports/data_report.md``,
which was made before this rule. No forecast has been scored on them.
"""

LOCKBOX_LOG = PROJECT_ROOT / "reports" / "lockbox_log.json"
"""Record of every lockbox run. Committed to git, never edited by hand."""
