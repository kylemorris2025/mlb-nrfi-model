"""Rules about which columns may be used as model features.

The reasons are in the "Feature policy" section of the README.
"""

from collections.abc import Iterable

from nrfi import dataset


class FeaturePolicyError(ValueError):
    """A forbidden column was used as a feature."""


def assert_allowed(feature_columns: Iterable[str]) -> None:
    """Raise if any feature is an observed measurement or an outcome.

    Call this on the list of columns given to the model, just before fitting:

        assert_allowed(FEATURES)

    It checks names only, so it cannot recognize a forbidden column that has been
    renamed. ``dataset.load_games`` covers that case for weather by never
    returning the observed columns at all.
    """
    if isinstance(feature_columns, str):
        raise TypeError("pass a list of column names, not a single string")
    columns = list(feature_columns)
    outcomes = {*dataset.OUTCOME_COLUMNS, *dataset.HALF_INNING_OUTCOMES}
    observed = [c for c in columns if c.startswith(dataset.OBSERVED_PREFIX)]
    leaked = [c for c in columns if c in outcomes]
    if observed:
        raise FeaturePolicyError(
            f"{observed} were measured at the game, not forecast before it"
        )
    if leaked:
        raise FeaturePolicyError(f"{leaked} are not known before first pitch")
