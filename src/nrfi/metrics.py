"""Scores for probability forecasts. Lower is better for all of them.

Both scores are proper: a forecaster minimizes the expected score only by
reporting the probability they believe. Accuracy lacks this property.
"""

import numpy as np
import pandas as pd


def _validated(outcomes, probabilities) -> tuple[np.ndarray, np.ndarray]:
    """Return both inputs as arrays, rejecting anything that would mislead."""
    y = np.asarray(outcomes, dtype=float)
    p = np.asarray(probabilities, dtype=float)
    if y.ndim != 1 or y.shape != p.shape or y.size == 0:
        raise ValueError("outcomes and probabilities must be equal-length and 1-D")
    if not np.isin(y, (0, 1)).all():
        raise ValueError("outcomes must be 0 or 1, with none missing")
    if not ((p > 0) & (p < 1)).all():
        # Library versions often clip 0 and 1. A forecast of certainty here is a
        # bug, so it is reported instead of hidden.
        raise ValueError("probabilities must lie strictly between 0 and 1")
    return y, p


def log_losses(outcomes, probabilities) -> np.ndarray:
    """Return each game's log loss: -ln(probability given to what happened)."""
    y, p = _validated(outcomes, probabilities)
    return -np.where(y == 1, np.log(p), np.log1p(-p))


def log_loss(outcomes, probabilities) -> float:
    """Return the mean log loss. Always forecasting 50% scores ln 2 = 0.6931."""
    return float(log_losses(outcomes, probabilities).mean())


def brier_score(outcomes, probabilities) -> float:
    """Return the mean squared error. Always forecasting 50% scores 0.25."""
    y, p = _validated(outcomes, probabilities)
    return float(((y - p) ** 2).mean())


def score_by_season(predictions: pd.DataFrame) -> pd.DataFrame:
    """Score a table with columns ``season``, ``nrfi`` and ``probability``.

    The last row, "All", pools every game, so longer seasons weigh more.
    """
    groups = [(str(s), g) for s, g in predictions.groupby("season")]
    rows = {
        name: {
            "games": len(group),
            "nrfi_rate": group["nrfi"].mean(),
            "mean_forecast": group["probability"].mean(),
            "log_loss": log_loss(group["nrfi"], group["probability"]),
            "brier": brier_score(group["nrfi"], group["probability"]),
        }
        for name, group in [*groups, ("All", predictions)]
    }
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis("season")


def paired_log_loss_difference(
    outcomes, probabilities, reference_probabilities
) -> tuple[float, float]:
    """Return (mean difference, standard error) in log loss against a reference.

    Negative means better than the reference. Pairing by game removes the noise
    both forecasts share. A difference within about two standard errors of zero
    is not evidence of improvement. The standard error treats games as
    independent.
    """
    difference = log_losses(outcomes, probabilities) - log_losses(
        outcomes, reference_probabilities
    )
    if difference.size < 2:
        raise ValueError("need at least two games")
    return (
        float(difference.mean()),
        float(difference.std(ddof=1) / np.sqrt(difference.size)),
    )
