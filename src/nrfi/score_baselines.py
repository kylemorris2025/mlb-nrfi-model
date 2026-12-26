"""Print walk-forward scores for the baselines.

Usage:
    python -m nrfi.score_baselines
"""

from nrfi import baselines, dataset, metrics, split


def main() -> int:
    """Score both baselines on ``split.TEST_SEASONS`` and compare them."""
    if not split.TEST_SEASONS:
        print("Set TEST_SEASONS in src/nrfi/split.py first.")
        return 1
    games = dataset.load_games()
    results = {}
    try:
        for predict in (baselines.league_average, baselines.starting_pitchers):
            name = predict.__name__
            results[name] = split.walk_forward(games, predict, split.TEST_SEASONS)
            table = metrics.score_by_season(results[name])
            print(f"\n{name}\n{table.round(4).to_string()}")
    except NotImplementedError as error:
        print(f"Not written yet: {error}")
        return 1

    paired = results["league_average"].merge(
        results["starting_pitchers"][["game_pk", "probability"]],
        on="game_pk",
        suffixes=("_league", "_starters"),
        validate="one_to_one",
    )
    mean, error = metrics.paired_log_loss_difference(
        paired["nrfi"], paired["probability_starters"], paired["probability_league"]
    )
    print(f"\nLog loss, starters minus league: {mean:+.5f} (standard error {error:.5f})")
    print("Negative favors the starters baseline.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
