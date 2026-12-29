# NRFI: forecasting scoreless first innings in MLB

This project forecasts how likely it is that neither team scores in the first inning of a baseball game.
The goal is to find out whether such forecasts can beat simple guesses and real market prices, and to say so plainly if they cannot.

[![tests](https://github.com/kylemorris2025/mlb-nrfi-model/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/kylemorris2025/mlb-nrfi-model/actions/workflows/tests.yml)

A game with no run in the first inning is called NRFI. Forecasts use only information
available before first pitch.

**Status: in progress.** The data, the walk-forward evaluation and two baselines are
done and scored. The model itself is not written yet. Sections marked _TODO_ are
unwritten.

| Step | State |
| --- | --- |
| 1. Repository setup | Done |
| 2. Data pipeline and validation | Done |
| 3. Baselines | Done: league average and starting pitchers, scored on 2021 to 2024 |
| 4. Features | Feature policy and half-inning table done; no features written |
| 5. Model | Not started |
| 6. Walk-forward backtest | Evaluation loop done and used for the baselines; model not run |
| 7. Market comparison after fees | Market research done; comparison not started |
| 8. Live tracking | Log format and validator done; no predictions made |

## Results

**So far, knowing the starting pitchers barely helps.** Two baselines were scored on
the 9,714 games of 2021 to 2024, each forecast using only earlier games. Log loss,
where lower is better:

| Season | Games | NRFI rate | League average | Starting pitchers |
| --- | ---: | ---: | ---: | ---: |
| 2021 | 2,428 | 49.6% | 0.6934 | 0.6932 |
| 2022 | 2,430 | 51.8% | 0.6932 | 0.6919 |
| 2023 | 2,430 | 49.8% | 0.6937 | 0.6939 |
| 2024 | 2,426 | 53.3% | 0.6918 | 0.6920 |
| **All** | **9,714** | **51.1%** | **0.6931** | **0.6928** |

- **The gain is not established.** The pitchers baseline is better by 0.00030 per game,
  with a standard error of 0.00018. That is 1.7 standard errors, short of the
  [two this project asks for](#scoring), and it was worse in two of the four seasons.
- **Both are close to a coin flip.** Always forecasting 50% scores 0.6931. Brier scores
  are 0.2500 for the league average and 0.2498 for the pitchers.
- **The lockbox seasons, 2025 and 2026, have not been scored.**

After the data is built, this prints the scores:

```bash
python -m nrfi.score_baselines
```

_TODO after step 6: the model's scores against both baselines, plus a calibration
plot. If there is no edge after fees, this section will say so and explain why._

## Problem definition

- **Label:** 1 if neither team scored in the first inning, else 0.
- **Output:** a probability, not a pick. It is scored with log loss and Brier
  score, because accuracy ignores how confident a forecast was.

## No-leakage rule

Every feature must be knowable before first pitch. Statistics may use only games
from **earlier calendar dates**. This is stricter than necessary for the second
game of a doubleheader, but simple to state and to test.

Two automated tests guard this rule. `tests/test_split.py` checks what the forecaster
is allowed to see ([details](#no-leakage-in-evaluation)). `tests/test_feature_policy.py`
checks that observed weather and outcome columns are rejected as features
([details](#feature-policy)). Neither can tell whether a feature was calculated from
the wrong dates, so each feature will need its own check when it is written.

## Data

The dataset covers every completed regular-season game from 2018 to 2026.
[The data report](reports/data_report.md) has game counts, missing values and the
NRFI rate by season. The pipeline regenerates it.

```bash
python -m nrfi.pipeline
```

The first run downloads about 20,000 small files. Each response is cached and
never requested again, so later runs work offline.

[The claims report](reports/claims.md) holds the calculations behind other figures
quoted in this README. After the pipeline has run, this rebuilds it:

```bash
python -m nrfi.checks
```

![Dot chart of the share of games with no first-inning run in each season from 2018 to 2026, with 95% intervals and a dashed line at the overall rate. The lowest season is 2019 and the highest is 2024.](reports/figures/nrfi_rate_by_season.png)

The vertical axis does not start at zero, so the differences look larger than they
are. The numbers are in the data report. To redraw the chart:

```bash
python -m nrfi.plots
```

### Source: MLB Stats API

Everything comes from `statsapi.mlb.com`, which is free and needs no key. It is
not officially documented for public use, so it could change without notice. Raw
data is not redistributed here.

| Endpoint | Used for |
| --- | --- |
| `schedule` | dates, parks, runs by inning, starting lineups, weather |
| `game/{id}/boxscore` | actual starting pitchers, and each player's line per game |
| `game/{id}/playByPlay` | play times for suspended games, and the label audit |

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
  missing ([list](reports/claims.md#temperatures-of-zero)).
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

### Games used

Five of the 20,335 games are dropped, leaving 20,330: two with no label, and three
whose first inning was suspended partway. Those three resumed 15 hours to 142 days
later, so they were not played under the conditions known before first pitch. All
five are listed in [the claims report](reports/claims.md#games-left-out).

### Half-inning table

`dataset.half_innings` splits each game into its two first-inning turns at bat: the
away team against the home starter, and the home team against the away starter. Each
row has the starter, the park, the first four batters and whether the team was held
scoreless. A game is NRFI exactly when both rows are scoreless.

The table describes games and contains no features. Tests rebuild it with every
outcome deleted, and with every other game deleted, and require the pre-game columns
to stay the same.

### Feature policy

- **Observed weather is excluded from the first model.** The historical data holds
  what was measured at the park, which nobody knew before the game. Using it would
  make the backtest look better than a live forecast could be.
- **Any weather feature must come from a logged forecast**, saved with a timestamp
  before first pitch. No such log exists yet, so weather cannot be backtested until
  one has been collected.
- **How it is enforced:** `dataset.load_games` leaves out every `observed_*` column.
  `feature_policy.assert_allowed` also rejects those names, and outcome columns, in
  a model's feature list.

### Scoring

- **Log loss** is the main score. It punishes confident mistakes heavily.
- **Brier score** is the mean squared error. It is bounded, so a few games cannot
  dominate it.
- **Reference point:** always forecasting 50% scores 0.6931 and 0.25.
- **Comparisons are paired by game** and reported with a standard error. A
  difference within about two standard errors of zero is not treated as an
  improvement.

A forecast of exactly 0 or 1 raises an error instead of being clipped.

### Development and lockbox seasons

| Seasons | Use |
| --- | --- |
| 2018 to 2020 | History only, never scored |
| 2021 to 2024 | Development: scored as often as needed |
| 2025 and 2026 | Lockbox: scored once, at the very end |

Choosing between models by their development scores makes those scores flattering,
so the final estimate comes from seasons that influenced no choice.

```bash
python -m nrfi.lockbox my_module:my_model --baseline nrfi.baselines:starting_pitchers
```

`--baseline` scores a second forecaster on the same games in the same run and
reports the paired difference in log loss, so a claim to beat the baseline does not
need a second look.

The run records the scores, commit and time in `reports/lockbox_log.json`, then
refuses to run again. `--force` overrides that, and the log shows it was used. The
script also refuses to run with uncommitted changes, so the logged commit is the
code that was scored. Deleting the log would defeat this, but the deletion would
show in the git history.

The lockbox has not been opened. Its seasons are not perfectly unseen: their
overall NRFI rates are in the data report, which was made before this rule.

### No leakage in evaluation

Forecasts are made one date at a time. The forecaster receives only games
completed before that date, and the upcoming games arrive without outcome
columns. `tests/test_split.py` checks this with a stand-in forecaster that inspects
everything it is given. It also confirms that the checks reject functions that
leak same-day games, suspended games, the rest of the season, or the label.

### Baselines

- **League average:** the NRFI rate over the past 365 days, the same for every game.
  The rate drifts between seasons, so older games mislead. A year always holds about
  one full season, enough to keep the rate's standard error near 1 point.
- **Starting pitchers:** each starter's past rate of scoreless first innings, pulled
  toward the league's, then the two starters' rates multiplied. This assumes the two
  halves of the inning are independent.

How hard to pull is estimated, not guessed. A beta-binomial fit to 2018 to 2020, which
are never scored, gives the league rate the weight of 438 starts, with a 95% interval
from 134 to at least 5,000, the largest value tried. A pitcher with 30 starts is
therefore judged 6% on his own record: first-inning results differ between pitchers
little more than luck alone would produce.

```bash
python -m nrfi.shrinkage
```

The 365-day window was chosen by that reasoning, not by comparing scores.

_TODO in steps 4 to 6: features, model choice, and walk-forward validation by
season (never random splits)._

## Market comparison

Kalshi lists a first-inning market for MLB games, and its public API has price
history from October 2025. That covers none of the development seasons, so any
comparison is limited to 2026, a lockbox season, and to live predictions. Details,
fees and sources are in [the market research note](reports/market_research.md).

_TODO in step 7: performance after fees. No historical odds will be simulated or
invented._

## Live predictions

No live predictions have been made yet. The log's format and rules are fixed in
advance in [predictions/SCHEMA.md](predictions/SCHEMA.md). The log is append-only,
and this command checks it against every version ever committed:

```bash
python -m nrfi.live_log
```

_TODO in step 8: the daily script that makes the predictions, and results._

## Setup

Requires Python 3.12 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
pytest
```

The tests use small made-up games, so they need neither the dataset nor the network.
To check the code style as well:

```bash
pip install -r requirements-dev.txt
ruff check .
```

GitHub runs both on Python 3.12 and 3.13 for every push and pull request.

## Layout

```
src/nrfi/
  pipeline.py         pulls, checks and saves the data (uses mlb_api, tables, validate)
  dataset.py          loads the data for modeling, including the half-inning table
  checks.py           rebuilds the figures quoted in this README
  plots.py            draws the charts in this README
  metrics.py          log loss, Brier score and paired comparisons
  split.py            walk-forward evaluation
  baselines.py        league average and starting pitchers
  shrinkage.py        estimates how far to pull pitchers toward the league
  score_baselines.py  scores the baselines on the development seasons
  lockbox.py          scores the lockbox seasons once
  feature_policy.py   rejects forbidden feature columns
  live_log.py         validates the live prediction log
  config.py           random seed, file paths and season lists
tests/                pytest tests
data/                 cached responses and rebuilt tables, not in git
predictions/          live prediction log and its rules
reports/              data report, claims, market research and figures
```

## Limitations

- **The backtest knows slightly more than a live forecast would.** Historical
  starters and lineups are the ones who played, not the ones announced beforehand.
  Late scratches cannot be seen, so their effect can only be measured live.
- **2020 was a short season**, with 898 games instead of about 2,430. It is used only
  as history, and early forecasts for 2021 have less recent data behind them.
- **The NRFI rate drifts.** By season it ranged from 47.3% in 2019 to 53.3% in 2024,
  more than chance alone would explain (chi-square test, p = 0.007;
  [details](reports/claims.md#season-rates)). A forecast based on past seasons can be
  off by a few points before any modeling error.
- **There is little data per pitcher.** In each full season from 2018 to 2024,
  about half of all starters made fewer than 10 starts
  ([by season](reports/claims.md#starts-per-pitcher)). Even after 30 starts, a
  scoreless-inning rate near 70% has a standard error of about 8 points
  ([formula](reports/claims.md#standard-error-of-a-pitchers-scoreless-rate)).
- **There are no historical odds for the development seasons.** Free prices were
  found only from October 2025 onward, which means a single regular season, 2026,
  and it is in the lockbox. No free archive of sportsbook odds was found.
- **The lockbox is not perfectly unseen.** The overall NRFI rates of 2025 and 2026
  were published in the data report before those seasons were set aside.
- **Weather is not used**, because only observed weather is available for past games.
- **Standard errors treat games as independent**, which is an approximation.
- **The data comes from one source.** Labels were checked against that source's own
  play-by-play for 300 random games and all matched
  ([audit](reports/claims.md#label-audit)), but not against another provider.

## Data and license

- **Code:** released under the [MIT License](LICENSE). The license covers this
  repository's code, not MLB's data.
- **Data:** comes from MLB's Stats API. Raw data is not redistributed here; the
  pipeline downloads it from MLB.
- **MLB's terms:** check the current terms before relying on this data or sharing
  anything derived from it. Every API response points to
  [this copyright notice](http://gdx.mlb.com/components/copyright.txt), and MLB also
  has a general [Terms of Use](https://www.mlb.com/tou) page. Neither has been
  reviewed for this project, so nothing here says what they allow.
- **Purpose:** this is a research project, not betting advice.
