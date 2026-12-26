"""Reusable checks on a walk-forward function, and the games they run on."""

import numpy as np
import pandas as pd

from nrfi import config, dataset


def synthetic_games() -> pd.DataFrame:
    """Return two short seasons with a doubleheader and a suspended game.

    Pitcher 1 is always scoreless and pitcher 2 never is.
    """
    rng = np.random.default_rng(config.RANDOM_SEED)
    rows = []
    for season in (2022, 2023):
        for day in pd.date_range(f"{season}-04-01", periods=20):
            for _ in range(3):
                home, away = rng.choice(np.arange(1, 9), size=2, replace=False)
                runs = {
                    "home": {1: 0, 2: 2}.get(int(home), int(rng.random() < 0.3)),
                    "away": {1: 0, 2: 2}.get(int(away), int(rng.random() < 0.3)),
                }
                rows.append(
                    {
                        "game_pk": len(rows) + 1,
                        "season": season,
                        "date": day,
                        "completed_date": day,
                        "home_starter_id": int(home),
                        "away_starter_id": int(away),
                        "away_first_inning_runs": runs["home"],
                        "home_first_inning_runs": runs["away"],
                        "nrfi": int(runs["home"] == runs["away"] == 0),
                    }
                )
    games = pd.DataFrame(rows)
    for column in dataset.OUTCOME_COLUMNS:
        if column not in games:
            games[column] = 0
    # Suspended on 5 April 2023 and finished ten days later.
    suspended = games.index[games["date"] == "2023-04-05"][0]
    games.loc[suspended, "completed_date"] = pd.Timestamp("2023-04-15")
    return games


def check_walk_forward(walk_forward) -> None:
    """Raise AssertionError if ``walk_forward`` leaks or drops information.

    A spy stands in for the predictor and inspects everything it is given.
    """
    games = synthetic_games()
    season = 2023
    forecast: list[int] = []

    def spy(history, upcoming):
        exposed = set(dataset.OUTCOME_COLUMNS) & set(upcoming.columns)
        assert not exposed, f"upcoming games expose outcomes: {sorted(exposed)}"
        first_day = upcoming["date"].min()
        late = history[history["completed_date"] >= first_day]
        assert late.empty, (
            f"forecasting {first_day.date()} with games completed on or after it: "
            f"{late['game_pk'].tolist()[:5]}"
        )
        for day in upcoming["date"].unique():
            available = games.loc[games["completed_date"] < day, "game_pk"]
            assert set(history["game_pk"]) == set(available), (
                f"history for {day.date()} is missing completed games"
            )
        forecast.extend(upcoming["game_pk"])
        return pd.Series(upcoming["game_pk"] / 1000, index=upcoming.index)

    result = walk_forward(games, spy, [season])
    expected = games[games["season"] == season].set_index("game_pk")
    assert sorted(forecast) == sorted(expected.index), "each game forecast once"
    assert sorted(result["game_pk"]) == sorted(expected.index)
    assert {"game_pk", "season", "date", "nrfi", "probability"} <= set(result.columns)
    by_game = result.set_index("game_pk")
    assert (by_game["nrfi"] == expected["nrfi"].reindex(by_game.index)).all(), (
        "outcomes attached to the wrong games"
    )
    assert np.allclose(by_game["probability"], by_game.index / 1000), (
        "probabilities attached to the wrong games"
    )
