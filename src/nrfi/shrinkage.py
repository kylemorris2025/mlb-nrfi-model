"""Estimate how strongly to pull a pitcher's record toward the league's.

Suppose each pitcher has his own true scoreless rate, and these rates follow a beta
distribution. The best estimate of one pitcher's rate is then

    (scoreless starts + K * league rate) / (starts + K)

where K measures how alike pitchers are. This finds the K that makes the records
actually seen most likely.

Only seasons that are never scored are used, so the choice cannot flatter any score
in the README.

Usage:
    python -m nrfi.shrinkage
"""

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import betaln

from nrfi import config, dataset

CANDIDATES = (5.0, 5000.0)
"""Smallest and largest K considered. At the largest, pitchers barely differ."""


def log_likelihood(record: pd.DataFrame, prior_starts: float) -> float:
    """Return the beta-binomial log likelihood of the records, up to a constant."""
    league = record["sum"].sum() / record["count"].sum()
    a, b = prior_starts * league, prior_starts * (1 - league)
    good, bad = record["sum"], record["count"] - record["sum"]
    return float((betaln(a + good, b + bad) - betaln(a, b)).sum())


def estimate(record: pd.DataFrame) -> tuple[float, float, float]:
    """Return the most likely K and a 95% likelihood interval for it.

    The interval holds every K whose log likelihood is within 1.92 of the best. An
    end equal to a ``CANDIDATES`` limit means the data do not bound K on that side.
    """
    low, high = np.log(CANDIDATES)
    best = minimize_scalar(
        lambda k: -log_likelihood(record, np.exp(k)),
        bounds=(low, high),
        method="bounded",
    )
    grid = np.exp(np.linspace(low, high, 400))
    likely = [k for k in grid if log_likelihood(record, k) >= -best.fun - 1.92]
    return float(np.exp(best.x)), float(min(likely)), float(max(likely))


def main() -> int:
    """Print the estimate from the seasons before the development seasons."""
    games = dataset.load_games()
    games = games[games["season"] < min(config.DEVELOPMENT_SEASONS)]
    starts = dataset.starter_first_innings(games)
    record = starts.groupby("pitcher_id")["scoreless"].agg(["sum", "count"])
    best, low, high = estimate(record)
    seasons = f"{games['season'].min()} to {games['season'].max()}"
    print(f"{len(starts):,} starts by {len(record)} pitchers, {seasons}")
    print(f"Prior starts: {best:.0f} (95% interval {low:.0f} to {high:.0f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
