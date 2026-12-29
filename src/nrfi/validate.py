"""Checks on the processed tables, and the data report built from them.

``find_problems`` returns contradictions that should stop the pipeline.
Missing values are not contradictions: they are counted in the report so that
any decision to drop or fill them is made in the open.
"""

import numpy as np
import pandas as pd

# Games actually completed each season. 162 games x 30 teams / 2 = 2430, less
# games cancelled and never made up, plus tiebreakers (two in 2018). Checking
# these catches a silently incomplete pull.
EXPECTED_GAMES = {
    2018: 2431,
    2019: 2429,
    2020: 898,
    2021: 2429,
    2022: 2430,
    2023: 2430,
    2024: 2429,
    2025: 2430,
    2026: 2429,
}


def find_problems(tables: dict[str, pd.DataFrame]) -> list[str]:
    """Return a description of each failed check. An empty list means clean."""
    games = tables["games"]
    lineups = tables["lineups"]
    problems = []

    def check(bad: pd.Series, message: str) -> None:
        if bad.any():
            examples = games.loc[bad, "game_pk"].head(5).tolist()
            problems.append(f"{int(bad.sum())} games: {message} (e.g. {examples})")

    check(games["game_pk"].duplicated(), "duplicate game_pk")
    check(games["completed_date"] < games["date"], "completed before it was played")
    check(games["date"].str[:4].astype(int) != games["season"], "date outside season")
    check(games["home_team_id"] == games["away_team_id"], "team plays itself")

    for side in ("away", "home"):
        runs = games[f"{side}_first_inning_runs"]
        check((runs < 0).fillna(False), f"negative {side} first-inning runs")
        check(
            (games[f"{side}_linescore_total"] != games[f"{side}_score"]).fillna(False),
            f"{side} innings do not add up to the final score",
        )

    away, home = games["away_first_inning_runs"], games["home_first_inning_runs"]
    recomputed = ((away + home) == 0).astype("Int64")
    check((recomputed != games["nrfi"]).fillna(False), "label contradicts runs")

    for season, count in games.groupby("season").size().items():
        expected = EXPECTED_GAMES.get(season)
        if expected is not None and count != expected:
            problems.append(f"{season}: {count} games, expected {expected}")

    keys = ["game_pk", "side"]
    if lineups.duplicated([*keys, "slot"]).any():
        problems.append("lineups: a batting slot appears twice")
    if lineups.duplicated([*keys, "player_id"]).any():
        problems.append("lineups: a player appears twice")
    return problems


def missing_values(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Count, by season, the games missing each input we intend to use."""
    games = tables["games"]
    batters = tables["lineups"].groupby("game_pk").size()
    lineup_size = games["game_pk"].map(batters).fillna(0)
    flags = pd.DataFrame(
        {
            "season": games["season"],
            "label": games["nrfi"].isna(),
            "starter": games[["away_starter_id", "home_starter_id"]].isna().any(axis=1),
            "lineup": lineup_size != 18,
            "temperature": games["observed_temp_f"].isna(),
            "wind": games["observed_wind"].isna(),
        }
    )
    return flags.groupby("season").sum()


def nrfi_rate_by_season(games: pd.DataFrame) -> pd.DataFrame:
    """Return the NRFI rate per season with a 95% interval.

    The interval is the normal approximation p +/- 1.96 * sqrt(p(1-p)/n), which
    is accurate here because n is large and p is near one half. It treats games
    as independent.
    """
    labelled = games.dropna(subset=["nrfi"])
    grouped = labelled.groupby("season")
    table = pd.DataFrame(
        {
            "games": grouped.size(),
            "nrfi_rate": grouped["nrfi"].mean().astype(float),
            "away_scoreless": grouped["away_first_inning_runs"].agg(
                lambda runs: (runs == 0).mean()
            ),
            "home_scoreless": grouped["home_first_inning_runs"].agg(
                lambda runs: (runs == 0).mean()
            ),
        }
    )
    margin = 1.96 * np.sqrt(
        table["nrfi_rate"] * (1 - table["nrfi_rate"]) / table["games"]
    )
    table["ci_low"] = table["nrfi_rate"] - margin
    table["ci_high"] = table["nrfi_rate"] + margin
    return table


def _markdown(table: pd.DataFrame) -> str:
    """Render a table indexed by season as Markdown."""
    header = [table.index.name, *table.columns]
    lines = ["| " + " | ".join(header) + " |", "|" + " ---: |" * len(header)]
    lines += [
        "| " + " | ".join([str(index), *map(str, row)]) + " |"
        for index, row in zip(table.index, table.itertuples(index=False), strict=False)
    ]
    return "\n".join(lines)


def render_report(tables: dict[str, pd.DataFrame]) -> str:
    """Return the data report as Markdown."""
    games = tables["games"]
    rates = nrfi_rate_by_season(games)
    shown = pd.DataFrame({"games": rates["games"].astype(str)})
    shown["NRFI rate"] = rates["nrfi_rate"].map("{:.1%}".format)
    shown["95% interval"] = [
        f"{low:.1%} to {high:.1%}"
        for low, high in zip(rates["ci_low"], rates["ci_high"], strict=False)
    ]
    shown["away scoreless"] = rates["away_scoreless"].map("{:.1%}".format)
    shown["home scoreless"] = rates["home_scoreless"].map("{:.1%}".format)

    suspended = int((games["completed_date"] > games["date"]).sum())
    interrupted = games.loc[games["first_inning_interrupted"], ["date", "game_pk"]]
    listed = ", ".join(f"{d} (game {pk})" for d, pk in interrupted.values) or "none"
    comparable = games.dropna(subset=["away_starter_id", "home_starter_id"])
    differing = 0
    for side in ("away", "home"):
        actual = comparable[f"{side}_starter_id"]
        listed_starter = comparable[f"{side}_listed_starter_id"]
        differing += int((actual != listed_starter).fillna(True).sum())
    first_day, last_day = games["date"].min(), games["date"].max()
    return f"""# Data report

Generated by `python -m nrfi.pipeline`. Do not edit by hand.

{len(games):,} completed regular-season games, {first_day} to {last_day}.

## NRFI rate by season

{_markdown(shown)}

"Scoreless" is the share of games in which that team did not score in the first.

## Games with missing values

Counts of games missing each input. "Lineup" means other than 18 starting batters.

{_markdown(missing_values(tables))}

## Notes

- Suspended games finished on a later date: {suspended}.
- Of those, interrupted during the first inning: {len(interrupted)} ({listed}).
- Team-games where the API's listed probable pitcher is not the actual starter:
  {differing} of {2 * len(comparable):,}.
"""
