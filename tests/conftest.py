"""Small hand-made API responses, so the tests never touch the network."""

import copy

import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Fail any test that tries to open a URL without replacing this."""

    def blocked(*args, **kwargs):
        raise AssertionError("tests must not use the network")

    monkeypatch.setattr("urllib.request.urlopen", blocked)


def _player(player_id, *, pitching=None, batting=None):
    return {
        "person": {"id": player_id, "fullName": f"Player {player_id}"},
        "stats": {"pitching": pitching or {}, "batting": batting or {}},
    }


@pytest.fixture
def make_game():
    """Return a function building a (schedule entry, box score) pair.

    ``innings`` is a list of (away runs, home runs).
    """

    def build(game_pk=1, day="2024-06-01", innings=((0, 0), (1, 0)), **overrides):
        entry = {
            "gamePk": game_pk,
            "season": day[:4],
            "gameDate": f"{day}T23:05:00Z",
            "officialDate": day,
            "scheduleDate": day,
            "status": {"codedGameState": "F", "abstractGameState": "Final"},
            "doubleHeader": "N",
            "gameNumber": 1,
            "dayNight": "night",
            "venue": {"id": 14, "name": "Test Park"},
            "weather": {"temp": "70", "condition": "Clear", "wind": "5 mph, Out"},
            "linescore": {
                "innings": [
                    {"num": n, "away": {"runs": away}, "home": {"runs": home}}
                    for n, (away, home) in enumerate(innings, start=1)
                ]
            },
            "teams": {},
            "lineups": {},
        }
        box = {"teams": {}}
        for index, side in enumerate(("away", "home")):
            base = 100 * (index + 1)
            entry["teams"][side] = {
                "team": {"id": index + 1, "name": f"Team {index + 1}"},
                "score": sum(inning[index] for inning in innings),
                "probablePitcher": {"id": base},
            }
            entry["lineups"][f"{side}Players"] = [
                {"id": base + slot, "fullName": f"Player {base + slot}"}
                for slot in range(1, 10)
            ]
            box["teams"][side] = {
                "players": {
                    f"ID{base}": _player(
                        base, pitching={"gamesStarted": 1, "outs": 15}
                    ),
                    f"ID{base + 50}": _player(
                        base + 50, pitching={"gamesStarted": 0, "outs": 12}
                    ),
                    f"ID{base + 1}": _player(
                        base + 1, batting={"atBats": 4, "hits": 2}
                    ),
                }
            }
        entry.update(copy.deepcopy(overrides))
        return entry, box

    return build
