# NRFI: forecasting scoreless first innings in MLB

Estimates the probability that **neither team scores in the first inning**
(NRFI) of an MLB game, using only information available before first pitch, and
tests whether those probabilities beat simple baselines and market prices.

**Status: in progress.** The dataset is built. There are no modeling results yet,
and sections marked _TODO_ are unwritten.

| Step | State |
| --- | --- |
| 1. Repository setup | Done |
| 2. Data pipeline and validation | Done |
| 3. Baselines | Not started |
| 4. Features | Not started |
| 5. Model | Not started |
| 6. Walk-forward backtest | Not started |
| 7. Market comparison after fees | Not started |
| 8. Live tracking | Not started |

## Results

_TODO after step 6: log loss and Brier score by season against both baselines,
plus a calibration plot. If there is no edge after fees, this section will say so
and explain why._

## Problem definition

- **Label:** 1 if neither team scored in the first inning, else 0.
- **Output:** a probability, not a pick. It is scored with log loss and Brier
  score, because accuracy ignores how confident a forecast was.

## No-leakage rule

Every feature must be knowable before first pitch. Statistics may use only games
from **earlier calendar dates**. This is stricter than necessary for the second
game of a doubleheader, but simple to state and to test.

_TODO in step 4: describe the automated test that enforces this._

## Data

The dataset covers every completed regular-season game from 2018 to 2026.
[The data report](reports/data_report.md) has game counts, missing values and the
NRFI rate by season. The pipeline regenerates it.

```bash
python -m nrfi.pipeline
```

The first run downloads about 20,000 small files. Each response is cached and
never requested again, so later runs work offline.

### Source: MLB Stats API

Everything comes from `statsapi.mlb.com`, which is free and needs no key. It is
not officially documented for public use, so it could change without notice. Raw
data is not redistributed here.

| Endpoint | Used for |
| --- | --- |
| `schedule` | dates, parks, runs by inning, starting lineups, weather |
| `game/{id}/boxscore` | actual starting pitchers, and each player's line per game |
| `game/{id}/playByPlay` | play times, for suspended games only |

### Tables

Written to `data/processed/` and linked by `game_pk`.

| Table | One row per |
| --- | --- |
| `games` | completed game, including the label |
| `lineups` | starting batter |
| `pitcher_lines` | pitcher appearance |
| `batter_lines` | batter appearance |

### Limits and leakage risks

- **Starters and lineups are the ones who played, not the ones announced.** The
  API's "probable pitcher" is almost always the actual starter in past games, so
  it appears to be updated afterward and cannot show late scratches. A backtest on
  this data therefore assumes slightly better information than a live forecast has.
- **Box score batting orders include substitutes.** Starting lineups are taken
  from `schedule` instead.
- **Suspended games finish later than their date.** The API files a game under
  the day it began, so its player lines can include innings played months later.
  Every table of player lines has a `completed_date`; a line may be used only for
  games after that date.
- **A few first innings were themselves interrupted.** They are flagged in
  `first_inning_interrupted`, not removed.
- **Weather was measured at the park, not forecast.** Columns are named
  `observed_*` as a reminder. Under a closed roof the temperature is sometimes the
  outdoor one, so it should not be used for games whose condition is "Roof Closed"
  or "Dome". Two indoor readings of 0°F were placeholders and are treated as
  missing.
- **`primary_position` is a player's usual position**, not where they played that
  day.
- **Season totals leak.** The API's season statistics include games played after
  the one being predicted, so they are not used. Statistics must be built from the
  dated player lines.
- **Two 2024 games have no inning-by-inning record** (746402 and 745873), so their
  label is missing.
- **2020 had about 900 games instead of 2,430**, so its rate is much noisier.

### Validation

The pipeline saves nothing if a check fails. It checks for duplicate games,
unexpected game counts per season, innings that do not add up to the final score,
labels that contradict the runs, and repeated players or slots in a lineup.
Missing values are counted in the report and never filled in.

## Method

_TODO in steps 3 to 6: baselines, features, model choice, and walk-forward
validation by season (never random splits)._

## Market comparison

_TODO in step 7: whether a relevant market exists, the source of any prices, and
performance after fees. No historical odds will be simulated or invented._

## Live predictions

_TODO in step 8. Forecasts will be timestamped, committed before first pitch, and
never edited afterward._

## Setup

Requires Python 3.12 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
pytest
```

## Layout

```
src/nrfi/         package code (config.py holds the seed and paths)
tests/            pytest tests
data/raw/         cached API responses, not in git
data/processed/   tables rebuilt from raw data, not in git
predictions/      live forecasts, committed and append-only
reports/figures/  plots
```

## Limitations

_TODO: fill in as they are found._
