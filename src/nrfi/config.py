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
