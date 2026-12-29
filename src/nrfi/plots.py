"""Draw the README's charts and save them to ``reports/figures``.

Usage:
    python -m nrfi.plots

Needs the dataset (``python -m nrfi.pipeline``). The charts describe the data. They
show no forecasts, because there are none yet.
"""

from pathlib import Path

import matplotlib
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.ticker import PercentFormatter

from nrfi import config, validate

RATE_CHART = "nrfi_rate_by_season.png"

SURFACE = "#ffffff"
INK = "#191919"
MUTED_INK = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
DATA = "#257de0"

STYLE = {
    "font.family": "DejaVu Sans",  # Ships with matplotlib, so always available.
    "font.size": 11,
    "text.color": INK,
    "axes.labelcolor": MUTED_INK,
    "axes.edgecolor": AXIS,
    "axes.facecolor": SURFACE,
    "axes.axisbelow": True,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "figure.facecolor": SURFACE,
    "grid.color": GRID,
    "xtick.color": MUTED_INK,
    "ytick.color": MUTED_INK,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
}


def nrfi_rate_figure(games: pd.DataFrame) -> Figure:
    """Plot each season's NRFI rate with its 95% interval and the overall rate.

    The rates and intervals come from ``validate.nrfi_rate_by_season``, so the chart
    and the data report cannot disagree. The overall rate pools every game, so the
    short 2020 season counts for less.

    The vertical axis does not start at zero. That is reasonable for points, which
    are read by position, but differences look larger than they would from zero.
    """
    rates = validate.nrfi_rate_by_season(games)
    overall = games["nrfi"].dropna().astype(float).mean()
    low, high = rates["nrfi_rate"].min(), rates["nrfi_rate"].max()

    with matplotlib.rc_context({**matplotlib.rcParamsDefault, **STYLE}):
        figure = Figure(figsize=(8, 4.8), dpi=200)
        axes = figure.add_axes((0.10, 0.13, 0.76, 0.66))
        axes.grid(axis="y", linewidth=0.8)
        axes.axhline(
            overall, color=MUTED_INK, linewidth=1.5, dashes=(6, 4), zorder=1.5
        )
        axes.annotate(
            f"Overall\n{overall:.1%}",
            xy=(1, overall),
            xycoords=("axes fraction", "data"),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            color=MUTED_INK,
        )
        axes.errorbar(
            rates.index,
            rates["nrfi_rate"],
            yerr=[
                rates["nrfi_rate"] - rates["ci_low"],
                rates["ci_high"] - rates["nrfi_rate"],
            ],
            fmt="o",
            color=DATA,
            markersize=9,
            markeredgecolor=SURFACE,
            markeredgewidth=1.5,
            elinewidth=2,
            capsize=0,
        )
        for season in (rates["nrfi_rate"].idxmin(), rates["nrfi_rate"].idxmax()):
            rate = rates.loc[season, "nrfi_rate"]
            axes.annotate(
                f"{rate:.1%}",
                xy=(season, rate),
                xytext=(9, 0),
                textcoords="offset points",
                va="center",
            )
        axes.margins(x=0.06, y=0.12)
        axes.set_xticks(list(rates.index))
        axes.yaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
        axes.set_xlabel("Season")
        axes.set_ylabel("NRFI rate (% of games)")
        figure.text(
            0.02,
            0.93,
            f"The NRFI rate is not constant: {low:.1%} to {high:.1%} by season",
            fontsize=14,
            fontweight="bold",
        )
        figure.text(
            0.02,
            0.865,
            "Share of MLB regular-season games with no run in the first inning. "
            "Bars show 95% intervals.",
            fontsize=10,
            color=MUTED_INK,
        )
    return figure


def main() -> int:
    """Draw every chart from the processed data."""
    games = pd.read_csv(config.PROCESSED_DIR / "games.csv.gz")
    path: Path = config.FIGURES_DIR / RATE_CHART
    path.parent.mkdir(parents=True, exist_ok=True)
    # Leaving out the version tag keeps the file identical from run to run.
    nrfi_rate_figure(games).savefig(path, metadata={"Software": None})
    print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
