"""Cached access to the free MLB Stats API (https://statsapi.mlb.com).

Every response is written to ``data/raw`` once and read from disk afterwards.
Only closed date ranges may be cached: a response saved while games are still
being played would be frozen in an unfinished state.

Nothing here interprets the data. Parsing lives in ``nrfi.tables``.
"""

import gzip
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from nrfi import config

BASE_URL = "https://statsapi.mlb.com/api/v1"
MAX_WORKERS = 6
RETRY_WAITS = (1, 3, 9)
SEASON_MONTHS = range(3, 11)  # Regular seasons fall between March and October.

SCHEDULE_HYDRATE = "linescore,probablePitcher,lineups,weather,venue"

# The API returns only these keys, which cuts each box score by about two thirds.
# Changing this list does not refresh files that are already cached.
BOXSCORE_FIELDS = (
    "teams,away,home,team,id,players,person,fullName,battingOrder,pitchers,"
    "batters,position,abbreviation,stats,batting,pitching,plateAppearances,"
    "atBats,hits,doubles,triples,homeRuns,baseOnBalls,intentionalWalks,"
    "strikeOuts,hitByPitch,sacFlies,sacBunts,runs,earnedRuns,outs,battersFaced,"
    "gamesStarted,numberOfPitches,strikes,groundOuts,airOuts,inningsPitched,"
    "info,label,value"
)


def _download(url: str) -> bytes:
    """GET ``url``, retrying dropped connections, rate limits and server errors."""
    for wait in (*RETRY_WAITS, None):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if wait is None or not (error.code == 429 or error.code >= 500):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if wait is None:
                raise
        time.sleep(wait)
    raise AssertionError("unreachable")


def fetch_json(endpoint: str, params: dict, cache_path: Path) -> dict:
    """Return a response from ``cache_path``, downloading it only if absent.

    The file is written under a temporary name and then renamed, so an
    interrupted run cannot leave a truncated file that looks complete. The
    temporary name is unique, so two runs at once cannot clash.
    """
    if cache_path.exists():
        with gzip.open(cache_path, "rb") as file:
            return json.load(file)

    body = _download(f"{BASE_URL}/{endpoint}?{urllib.parse.urlencode(params)}")
    data = json.loads(body)  # Parse before saving, so bad JSON is never cached.
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = cache_path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    temporary.write_bytes(gzip.compress(body, mtime=0))
    os.replace(temporary, cache_path)
    return data


def month_window(season: int, month: int) -> tuple[date, date]:
    """Return the first and last day of a month."""
    next_month = date(season + month // 12, month % 12 + 1, 1)
    return date(season, month, 1), next_month - timedelta(days=1)


def fetch_schedule_month(
    season: int, month: int, today: date | None = None
) -> list[dict]:
    """Return every regular-season schedule entry for one closed month.

    Raises:
        ValueError: if the month ended less than two days ago (UTC).
    """
    today = today or datetime.now(timezone.utc).date()
    start, end = month_window(season, month)
    if end >= today - timedelta(days=1):
        raise ValueError(f"{season}-{month:02d} is not finished; refusing to cache it")
    data = fetch_json(
        "schedule",
        {
            "sportId": 1,
            "gameType": "R",
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "hydrate": SCHEDULE_HYDRATE,
        },
        config.RAW_DIR / "schedule" / f"{season}-{month:02d}.json.gz",
    )
    return [
        {**game, "scheduleDate": day["date"]}
        for day in data["dates"]
        for game in day["games"]
    ]


def fetch_schedule(season: int) -> list[dict]:
    """Return every schedule entry for a finished season, in date order.

    One game can appear more than once if it was postponed or suspended.
    """
    with ThreadPoolExecutor(MAX_WORKERS) as pool:
        months = pool.map(lambda m: fetch_schedule_month(season, m), SEASON_MONTHS)
        return [game for month in months for game in month]


def fetch_boxscore(season: int, game_pk: int) -> dict:
    """Return the trimmed box score of a completed game."""
    return fetch_json(
        f"game/{game_pk}/boxscore",
        {"fields": BOXSCORE_FIELDS},
        config.RAW_DIR / "boxscore" / str(season) / f"{game_pk}.json.gz",
    )


def fetch_play_times(season: int, game_pk: int) -> dict:
    """Return the inning, start and end time of every play in a game."""
    return fetch_json(
        f"game/{game_pk}/playByPlay",
        {"fields": "allPlays,about,inning,startTime,endTime"},
        config.RAW_DIR / "play_times" / str(season) / f"{game_pk}.json.gz",
    )


def fetch_play_scores(season: int, game_pk: int) -> dict:
    """Return the inning, half and running score after every play in a game."""
    return fetch_json(
        f"game/{game_pk}/playByPlay",
        {"fields": "allPlays,about,inning,halfInning,result,awayScore,homeScore"},
        config.RAW_DIR / "play_scores" / str(season) / f"{game_pk}.json.gz",
    )


def fetch_boxscores(season: int, game_pks: list[int]) -> dict[int, dict]:
    """Return box scores keyed by game id, downloading missing ones in parallel."""
    with ThreadPoolExecutor(MAX_WORKERS) as pool:
        boxes = pool.map(lambda pk: fetch_boxscore(season, pk), game_pks)
        return dict(zip(game_pks, boxes, strict=False))
