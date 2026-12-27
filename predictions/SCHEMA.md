# Live prediction log

`live_log.csv` records each forecast as it stood before first pitch. It currently
holds only the header, because no live predictions have been made.

Check it with:

```bash
python -m nrfi.live_log
```

## Columns

One row is one forecast. Only the four market fields may be empty.

| Column | Format | Meaning |
| --- | --- | --- |
| `game_pk` | whole number | MLB's game id |
| `game_date` | `2027-04-01` | MLB's official date, in local terms |
| `prediction_timestamp_utc` | `2027-04-01T17:05:00Z` | When the forecast was made |
| `scheduled_start_utc` | same | Start time as listed when the forecast was made |
| `model_version` | text | Name of the model, changed whenever the model changes |
| `git_commit` | 40 characters | Commit of the code that made the forecast |
| `probability` | decimal | Forecast probability of NRFI |
| `probable_away_starter_id` | whole number | Away starter as announced at the time |
| `probable_home_starter_id` | whole number | Home starter as announced at the time |
| `lineup_posted` | `true` or `false` | Whether both lineups were public at the time |
| `market_name` | text or empty | Exact market the price came from |
| `market_price` | decimal or empty | Dollars to buy a contract paying $1 if NRFI |
| `market_fee_multiplier` | decimal or empty | Fee multiplier in force for that market at that time |
| `market_timestamp_utc` | time or empty | When the price and multiplier were seen |

The starters and lineup flag are what was known **then**. They are not corrected
after a late scratch, because historical data cannot show this gap and the live log
is the only place it can be measured.

`market_price` is the price before fees at which the contract could actually be
bought, not the midpoint or the last trade. On Kalshi's `KXMLBRFI` markets YES means a
run scores, so record the **NO ask**, not the YES price. If a source quotes something
else, leave the market fields empty instead of converting it.

`market_fee_multiplier` scales the exchange's standard fee, so 1 is the full fee, 0.5
is half and 0 is free. On Kalshi, use the event's `fee_multiplier_override` if it has
one, otherwise the series' `fee_multiplier`. It is recorded because Kalshi has changed
it before, and the old value may not be available later. The fee type for these
markets was `quadratic` when this was written; if that changes, say so in the commit
message. See [the market research note](../reports/market_research.md#fees).

## Rules

1. **Append-only.** Rows are never edited, reordered or deleted, even if wrong. The
   file must begin, byte for byte, with every version ever committed on the branch.
   The columns are fixed too, from the first committed prediction onward.
2. `probability` and `market_price` are strictly between 0 and 1.
3. `prediction_timestamp_utc` and `market_timestamp_utc` are before
   `scheduled_start_utc`, and not in the future.
4. The market fields are all filled or all empty.
5. Rows are in the order the predictions were made.
6. The same model cannot forecast the same game twice at the same time. It may
   forecast again later, for example once lineups are posted, as a new row.

If a row is wrong, leave it and add a new one if the game has not started. Explain
the mistake in the commit message.

## Which row counts

When a model forecasts a game more than once, **the last row before the scheduled
start is the one scored**. This is fixed in advance so that the better-looking row
cannot be chosen afterward.

Results are never added to this file. They will go in a separate one.

## What this does not prove

The timestamps are written by our own code, and so are commit times, so neither is
independent proof. The strongest outside evidence is when a commit reached GitHub.
Predictions should therefore be pushed before first pitch, not only committed.
Force-pushing would also defeat the append-only check, so it must never be used on
this branch once live predictions start.
