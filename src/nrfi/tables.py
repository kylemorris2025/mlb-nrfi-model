"""Turn raw API responses into tidy tables.

Four tables come out, linked by ``game_pk``:

* ``games``: one row per completed game, with the label.
* ``lineups``: one row per starting batter (nine per team per game).
* ``pitcher_lines`` / ``batter_lines``: what each player did in each game.

The last two are raw material for features. They describe the game itself, so a
row may only be used for games on a date AFTER its ``completed_date``. For a
suspended game that is the day it finished, not the day it began.

Nothing is imputed. A value the API does not supply stays missing.
"""

from datetime import datetime, timedelta

import pandas as pd

SIDES = ("away", "home")

PITCHING_COLUMNS = {
    "gamesStarted": "started",
    "battersFaced": "batters_faced",
    "outs": "outs",
    "hits": "hits",
    "homeRuns": "home_runs",
    "baseOnBalls": "walks",
    "intentionalWalks": "intentional_walks",
    "hitByPitch": "hit_by_pitch",
    "strikeOuts": "strikeouts",
    "runs": "runs",
    "earnedRuns": "earned_runs",
    "numberOfPitches": "pitches",
}

BATTING_COLUMNS = {
    "plateAppearances": "plate_appearances",
    "atBats": "at_bats",
    "hits": "hits",
    "doubles": "doubles",
    "triples": "triples",
    "homeRuns": "home_runs",
    "baseOnBalls": "walks",
    "intentionalWalks": "intentional_walks",
    "hitByPitch": "hit_by_pitch",
    "strikeOuts": "strikeouts",
    "sacFlies": "sac_flies",
}


def is_completed(entry: dict) -> bool:
    """Return True for a game that was played to an official result.

    ``abstractGameState`` is not enough: it is also "Final" for postponements.
    """
    return entry["status"]["codedGameState"] == "F"


def select_completed_games(entries: list[dict]) -> list[dict]:
    """Return one schedule entry per completed game, in the order first played.

    A suspended game is listed on both its original and its resumed date. The
    original entry is kept because it holds the original start time, and the
    resumed date is stored as ``completedDate``.
    """
    games: dict[int, dict] = {}
    for entry in entries:
        if not is_completed(entry):
            continue
        known = games.get(entry["gamePk"])
        is_original = entry["scheduleDate"] == entry["officialDate"]
        if known is None or is_original:
            chosen = entry
        else:
            chosen = known
        dates = [entry["scheduleDate"], entry.get("resumeGameDate")]
        dates.append(known["completedDate"] if known else None)
        games[entry["gamePk"]] = {
            **chosen,
            "completedDate": max(d for d in dates if d is not None),
        }
    return sorted(games.values(), key=lambda g: (g["gameDate"], g["gamePk"]))


def is_suspended(game: dict) -> bool:
    """Return True if the game finished on a later date than it began."""
    return game["completedDate"] > game["officialDate"]


def first_inning_interrupted(play_times: dict) -> bool:
    """Return True if play stopped for over three hours during the first inning.

    Elapsed time is used, not dates: times are in UTC, so a night game that
    resumes the next afternoon can fall on a single UTC date.
    """
    plays = [p["about"] for p in play_times["allPlays"] if p["about"]["inning"] == 1]
    starts = [datetime.fromisoformat(p["startTime"]) for p in plays]
    ends = [datetime.fromisoformat(p["endTime"]) for p in plays]
    return max(ends) - min(starts) > timedelta(hours=3)


def nrfi_label(away_runs: int | None, home_runs: int | None) -> int | None:
    """Return 1 if neither team scored in the first inning, 0 if either did.

    A missing count is never read as zero. If the other team is known to have
    scored, the label is still 0; otherwise it is missing.
    """
    if (away_runs or 0) > 0 or (home_runs or 0) > 0:
        return 0
    if away_runs is None or home_runs is None:
        return None
    return 1


def actual_starter(team_box: dict) -> int | None:
    """Return the id of the pitcher credited with the start, else None."""
    starters = [
        player["person"]["id"]
        for player in team_box["players"].values()
        if player["stats"].get("pitching", {}).get("gamesStarted") == 1
    ]
    return starters[0] if len(starters) == 1 else None


def parse_game(entry: dict, box: dict, play_times: dict | None = None) -> dict:
    """Return the ``games`` row for one completed game.

    ``play_times`` is needed only for suspended games.
    """
    interrupted = is_suspended(entry) and first_inning_interrupted(play_times)
    innings = entry.get("linescore", {}).get("innings", [])
    first = next((inning for inning in innings if inning["num"] == 1), {})
    weather = entry.get("weather", {})
    row = {
        "game_pk": entry["gamePk"],
        "season": int(entry["season"]),
        "date": entry["officialDate"],
        "completed_date": entry["completedDate"],
        "first_inning_interrupted": interrupted,
        "scheduled_start_utc": entry["gameDate"],
        "doubleheader": entry["doubleHeader"],
        "game_number": entry["gameNumber"],
        "day_night": entry.get("dayNight"),
        "venue_id": entry["venue"]["id"],
        "venue_name": entry["venue"]["name"],
        # Measured at the ballpark, not forecast. See the README.
        "observed_temp_f": weather.get("temp"),
        "observed_condition": weather.get("condition"),
        "observed_wind": weather.get("wind"),
    }
    for side in SIDES:
        team = entry["teams"][side]
        starter = actual_starter(box["teams"][side])
        players = box["teams"][side]["players"]
        row[f"{side}_team_id"] = team["team"]["id"]
        row[f"{side}_team"] = team["team"]["name"]
        row[f"{side}_starter_id"] = starter
        row[f"{side}_starter"] = (
            players[f"ID{starter}"]["person"]["fullName"] if starter else None
        )
        row[f"{side}_listed_starter_id"] = team.get("probablePitcher", {}).get("id")
        row[f"{side}_score"] = team.get("score")
        # An absent linescore is missing data, not a total of zero.
        row[f"{side}_linescore_total"] = (
            sum(inning[side].get("runs", 0) for inning in innings) if innings else None
        )
        row[f"{side}_first_inning_runs"] = first.get(side, {}).get("runs")
    row["nrfi"] = nrfi_label(
        row["away_first_inning_runs"], row["home_first_inning_runs"]
    )
    return row


def parse_lineups(entry: dict) -> list[dict]:
    """Return one ``lineups`` row per starting batter.

    Uses the schedule's lineups. The box score's ``battingOrder`` list includes
    substitutes, so using it would leak in-game decisions.
    """
    return [
        {
            "game_pk": entry["gamePk"],
            "date": entry["officialDate"],
            "side": side,
            "team_id": entry["teams"][side]["team"]["id"],
            "slot": slot,
            "player_id": player["id"],
            "player": player["fullName"],
            "primary_position": player.get("primaryPosition", {}).get("abbreviation"),
        }
        for side in SIDES
        for slot, player in enumerate(
            entry.get("lineups", {}).get(f"{side}Players", []), start=1
        )
    ]


def parse_player_lines(entry: dict, box: dict, kind: str) -> list[dict]:
    """Return each player's line for one game. ``kind`` is pitching or batting."""
    columns = {"pitching": PITCHING_COLUMNS, "batting": BATTING_COLUMNS}[kind]
    rows = []
    for side in SIDES:
        for player in box["teams"][side]["players"].values():
            stats = player["stats"].get(kind)
            if not stats:
                continue  # On the roster but did not play in this role.
            rows.append(
                {
                    "game_pk": entry["gamePk"],
                    "date": entry["officialDate"],
                    "completed_date": entry["completedDate"],
                    "side": side,
                    "team_id": entry["teams"][side]["team"]["id"],
                    "player_id": player["person"]["id"],
                    "player": player["person"]["fullName"],
                    **{new: stats.get(old) for old, new in columns.items()},
                }
            )
    return rows


def build_tables(
    entries: list[dict],
    boxes: dict[int, dict],
    play_times: dict[int, dict] | None = None,
) -> dict[str, pd.DataFrame]:
    """Build all four tables.

    ``boxes`` needs every completed game; ``play_times`` only suspended ones.
    """
    play_times = play_times or {}
    rows = {"games": [], "lineups": [], "pitcher_lines": [], "batter_lines": []}
    for entry in select_completed_games(entries):
        box = boxes[entry["gamePk"]]
        rows["games"].append(parse_game(entry, box, play_times.get(entry["gamePk"])))
        rows["lineups"].extend(parse_lineups(entry))
        rows["pitcher_lines"].extend(parse_player_lines(entry, box, "pitching"))
        rows["batter_lines"].extend(parse_player_lines(entry, box, "batting"))
    tables = {name: pd.DataFrame(data) for name, data in rows.items()}
    games = tables["games"]
    temperature = pd.to_numeric(games["observed_temp_f"], errors="coerce")
    # Zero is a placeholder: it appears only for indoor games.
    games["observed_temp_f"] = temperature.where(temperature != 0)
    for column in games.columns:
        if column.endswith(("starter_id", "_runs", "_total")) or column == "nrfi":
            games[column] = games[column].astype("Int64")  # Integers with gaps.
    return tables
