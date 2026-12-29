"""Print walk-forward scores for the baselines on the development seasons.

The lockbox seasons are removed before anything is computed. They are scored only
by ``nrfi.lockbox``.

Usage:
    python -m nrfi.score_baselines
"""

from nrfi import baselines, config, dataset, metrics, split


def main() -> int:
    """Score both baselines on the development seasons and compare them."""
    games = dataset.load_games()
    games = games[~games["season"].isin(config.LOCKBOX_SEASONS)]
    results = {}
    try:
        for predict in (baselines.league_average, baselines.starting_pitchers):
            name = predict.__name__
            results[name] = split.walk_forward(
                games, predict, config.DEVELOPMENT_SEASONS
            )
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
    print(
        f"\nLog loss, starters minus league: {mean:+.5f} "
        f"(standard error {error:.5f})"
    )
    print("Negative favors the starters baseline.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
