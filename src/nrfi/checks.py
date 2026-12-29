"""Rebuild the README's supporting figures and save them to ``reports/claims.md``.

Usage:
    python -m nrfi.checks

Needs the dataset (``python -m nrfi.pipeline``). The first run also downloads
play-by-play for the label audit; later runs read the cache. The output depends
only on the data and the seed, so running it twice gives the same file.

No forecast is made or scored here. The lockbox seasons are included only where a
claim is about the whole dataset: the season rates, which the data report already
shows, the label audit, and the list of unusual games.
"""

import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import pairwise

import pandas as pd

from nrfi import config, dataset, mlb_api, tables

CLAIMS_PATH = config.PROJECT_ROOT / "reports" / "claims.md"
AUDIT_SIZE = 300
FEW_STARTS = 10
EXAMPLE_RATE = 0.70
EXAMPLE_STARTS = 30


# --- Does the NRFI rate differ between seasons? ---


def chi_square_tail(statistic: float, degrees: int) -> float:
    """Return P(X >= statistic) for a chi-square variable.

    With h = statistic / 2, whole-number degrees of freedom have an exact finite
    formula:

        even: exp(-h) * sum of h^k / k!                    for k = 0 .. degrees/2 - 1
        odd:  erfc(sqrt(h)) + exp(-h) * sum of h^(k-1/2) / Gamma(k+1/2)
                                                       for k = 1 .. (degrees-1)/2
    """
    if degrees < 1 or statistic < 0:
        raise ValueError("need degrees >= 1 and statistic >= 0")
    half = statistic / 2
    if degrees % 2 == 0:
        terms = (half**k / math.factorial(k) for k in range(degrees // 2))
        return math.exp(-half) * math.fsum(terms)
    terms = (
        half ** (k - 0.5) / math.gamma(k + 0.5) for k in range(1, (degrees + 1) // 2)
    )
    return math.erfc(math.sqrt(half)) + math.exp(-half) * math.fsum(terms)


def season_rate_test(games: pd.DataFrame) -> dict:
    """Test whether every season shares one NRFI rate (Pearson chi-square).

    For each season, the counts of NRFI and other games are compared with what the
    overall rate would give: the statistic is the sum of (observed - expected)^2 /
    expected. Games are treated as independent.
    """
    labelled = games.dropna(subset=["nrfi"])
    counts = labelled.groupby("season")["nrfi"].agg(["sum", "count"]).astype(float)
    overall = counts["sum"].sum() / counts["count"].sum()
    if len(counts) < 2 or not 0 < overall < 1:
        raise ValueError("need two seasons and both outcomes")
    statistic = 0.0
    for rate, observed in (
        (overall, counts["sum"]),
        (1 - overall, counts["count"] - counts["sum"]),
    ):
        expected = counts["count"] * rate
        statistic += float(((observed - expected) ** 2 / expected).sum())
    degrees = len(counts) - 1
    rates = counts["sum"] / counts["count"]
    return {
        "games": len(labelled),
        "overall": overall,
        "statistic": statistic,
        "degrees": degrees,
        "p_value": chi_square_tail(statistic, degrees),
        "lowest": (int(rates.idxmin()), float(rates.min())),
        "highest": (int(rates.idxmax()), float(rates.max())),
    }


# --- Are the labels right? ---


def label_from_plays(plays: dict) -> int | None:
    """Derive the NRFI label from the running score after each play.

    Returns None if nobody is seen to score but either half-inning is absent,
    because that is a gap in the record and not proof of a scoreless inning.
    """
    first = [p for p in plays["allPlays"] if p["about"]["inning"] == 1]
    if any(
        p["result"].get("awayScore", 0) or p["result"].get("homeScore", 0)
        for p in first
    ):
        return 0
    halves = {p["about"]["halfInning"] for p in first}
    return 1 if halves == {"top", "bottom"} else None


def audit_sample(games: pd.DataFrame, size: int = AUDIT_SIZE) -> pd.DataFrame:
    """Return ``size`` random labelled games, the same ones every time."""
    labelled = games.dropna(subset=["nrfi"]).sort_values("game_pk")
    return labelled.sample(n=size, random_state=config.RANDOM_SEED)


def audit_labels(sample: pd.DataFrame, plays: dict[int, dict]) -> pd.DataFrame:
    """Return each sampled game's stored label beside the re-derived one."""
    result = sample[["game_pk", "date", "nrfi"]].rename(columns={"nrfi": "stored"})
    result["derived"] = [label_from_plays(plays[pk]) for pk in sample["game_pk"]]
    result["derived"] = result["derived"].astype("Int64")
    result["matches"] = (result["stored"] == result["derived"]).fillna(False)
    return result.reset_index(drop=True)


def fetch_plays(sample: pd.DataFrame) -> dict[int, dict]:
    """Return play-by-play for the sampled games, downloading what is not cached."""
    with ThreadPoolExecutor(mlb_api.MAX_WORKERS) as pool:
        plays = pool.map(mlb_api.fetch_play_scores, sample["season"], sample["game_pk"])
        return dict(zip(sample["game_pk"], plays, strict=True))


# --- How much data is there per pitcher? ---


def few_starts_share(games: pd.DataFrame, fewer_than: int = FEW_STARTS) -> pd.DataFrame:
    """Return, by season, the share of starters with fewer than so many starts."""
    starts = dataset.starter_first_innings(games)
    counts = starts.groupby(["season", "pitcher_id"]).size()
    by_season = counts.groupby("season")
    return pd.DataFrame(
        {
            "starters": by_season.size(),
            "few": (counts < fewer_than).groupby("season").sum(),
            "share": (counts < fewer_than).groupby("season").mean(),
        }
    )


def rate_standard_error(rate: float, trials: int) -> float:
    """Return sqrt(rate * (1 - rate) / trials), assuming independent trials."""
    if not 0 <= rate <= 1 or trials < 1:
        raise ValueError("need a rate from 0 to 1 and at least one trial")
    return math.sqrt(rate * (1 - rate) / trials)


# --- Which games are unusual? ---


def longest_first_inning_pause(play_times: dict) -> float:
    """Return the longest stretch between recorded first-inning times, in hours.

    Play starts and ends are treated alike, because a game can be suspended in the
    middle of a plate appearance as well as between two of them.
    """
    times = sorted(
        datetime.fromisoformat(play["about"][key])
        for play in play_times["allPlays"]
        if play["about"]["inning"] == 1
        for key in ("startTime", "endTime")
    )
    pauses = (later - earlier for earlier, later in pairwise(times))
    return max((pause.total_seconds() / 3600 for pause in pauses), default=0.0)


def zero_temperature_games(entries: list[dict]) -> list[tuple[str, int, str]]:
    """Return (date, game id, condition) of completed games reported at 0 degrees."""
    return [
        (game["officialDate"], game["gamePk"], game["weather"].get("condition", ""))
        for game in tables.select_completed_games(entries)
        if game.get("weather", {}).get("temp") == "0"
    ]


# --- Report ---


def render_claims(
    rate_test: dict,
    audit: pd.DataFrame,
    few_starts: pd.DataFrame,
    counts: dict,
    unlabelled: pd.DataFrame,
    interrupted: pd.DataFrame,
    zero_degrees: list[tuple[str, int, str]],
) -> str:
    """Return the claims report as Markdown."""
    low_season, low = rate_test["lowest"]
    high_season, high = rate_test["highest"]
    unmatched = audit[~audit["matches"]]
    mismatch_lines = "\n".join(
        f"- {row.date}, game {row.game_pk}: stored {row.stored}, derived "
        f"{'unknown' if pd.isna(row.derived) else row.derived}"
        for row in unmatched.itertuples()
    )
    starts_rows = "\n".join(
        f"| {season} | {int(row.starters)} | {int(row.few)} | {row.share:.1%} |"
        for season, row in few_starts.iterrows()
    )
    unlabelled_rows = "\n".join(
        f"- {row.date}, game {row.game_pk}" for row in unlabelled.itertuples()
    )
    interrupted_rows = "\n".join(
        f"- {row.date}, game {row.game_pk}: {row.hours:,.1f} hours "
        f"({row.hours / 24:.1f} days)"
        for row in interrupted.itertuples()
    )
    zero_rows = "\n".join(f"- {d}, game {pk}: {c}" for d, pk, c in zero_degrees)
    error = rate_standard_error(EXAMPLE_RATE, EXAMPLE_STARTS)
    return f"""# Claims

The code behind figures quoted in the README. Generated by `python -m nrfi.checks`.
Do not edit by hand.

## Season rates

Does the NRFI rate differ between seasons by more than chance? A Pearson chi-square
test of one shared rate, on {rate_test["games"]:,} labelled games:

- Overall rate: {rate_test["overall"]:.1%}
- Lowest season: {low_season}, {low:.1%}
- Highest season: {high_season}, {high:.1%}
- Statistic: {rate_test["statistic"]:.2f}
- Degrees of freedom: {rate_test["degrees"]}
- p-value: {rate_test["p_value"]:.4f}

The test treats games as independent.

## Label audit

The label was derived again from play-by-play for {len(audit)} random labelled games
(seed {config.RANDOM_SEED}), using the running score after each first-inning play.

- Matched: {int(audit["matches"].sum())} of {len(audit)}
- Not matched: {len(unmatched)}
{mismatch_lines}
Both versions come from MLB, so this can catch mistakes in our parsing but not errors
in MLB's own records.

## Starts per pitcher

Starters with fewer than {FEW_STARTS} starts in a season. Lockbox seasons are left out.

| season | starters | fewer than {FEW_STARTS} starts | share |
| ---: | ---: | ---: | ---: |
{starts_rows}

2020 was a shortened season.

## Standard error of a pitcher's scoreless rate

The formula is sqrt(p x (1 - p) / n), for a true rate p and n independent starts.
With p = {EXAMPLE_RATE:.2f} and n = {EXAMPLE_STARTS}:

sqrt({EXAMPLE_RATE:.2f} x {1 - EXAMPLE_RATE:.2f} / {EXAMPLE_STARTS}) = {error:.4f}, or \
{100 * error:.1f} percentage points.

## Games left out

{counts["all"]:,} games are in the dataset and {counts["kept"]:,} are used for modeling.
The other {counts["all"] - counts["kept"]} are listed here.

No inning-by-inning record, so no label:

{unlabelled_rows}

First inning interrupted, with the longest pause in play:

{interrupted_rows}

## Temperatures of zero

Completed games the API reports at 0 degrees, treated as missing:

{zero_rows}
"""


def main() -> int:
    """Rebuild every claim and save the report."""
    games = pd.read_csv(config.PROCESSED_DIR / "games.csv.gz")
    modeling = dataset.load_games()

    sample = audit_sample(games)
    audit = audit_labels(sample, fetch_plays(sample))

    paused = games["first_inning_interrupted"]
    interrupted = games.loc[paused, ["date", "game_pk", "season"]].copy()
    interrupted["hours"] = [
        longest_first_inning_pause(mlb_api.fetch_play_times(row.season, row.game_pk))
        for row in interrupted.itertuples()
    ]
    zero_degrees = [
        game
        for season in config.SEASONS
        for game in zero_temperature_games(mlb_api.fetch_schedule(season))
    ]
    report = render_claims(
        rate_test=season_rate_test(games),
        audit=audit,
        few_starts=few_starts_share(
            modeling[~modeling["season"].isin(config.LOCKBOX_SEASONS)]
        ),
        counts={"all": len(games), "kept": len(modeling)},
        unlabelled=games[games["nrfi"].isna()],
        interrupted=interrupted,
        zero_degrees=zero_degrees,
    )
    CLAIMS_PATH.write_text(report)
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
