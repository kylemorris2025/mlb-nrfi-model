# Market research: is there an NRFI price to compare against?

Checked on 27 December 2026. This note describes markets and fees only. No price was
compared with a game result, because nearly all of these games are in the 2026
lockbox season.

## Answers

1. **Does Kalshi list MLB first-inning markets?** Yes. The series is `KXMLBRFI`,
   "Pro Baseball Run in First Inning", with one event per game.
2. **Is there a free historical price source?** Yes. Kalshi's public API serves
   minute-by-minute bid and ask history without an account. It starts in October
   2025, so it covers **none of the development seasons (2021 to 2024)**.
3. **What fee applies?** For a taker, 0.07 x P x (1 - P) dollars per contract, times
   a multiplier that is currently 1. The rounding is finer than a cent for most
   individuals. See [Fees](#fees).

The live log is therefore not the only possible market evidence. It is still the
only evidence whose predictions were provably made before the games.

## The market

- **YES pays $1 if either team scores in the first inning. NRFI is the NO side.**
  Buying NRFI costs the NO ask, which equals 1 minus the YES bid. [1]
- Runs count however they score, including on errors, and pitching changes do not
  matter. This matches our label. [1]
- **It differs from our label for disrupted games.** If the game does not begin
  within 48 hours of its scheduled start, or stops at 0-0 in the first and does not
  resume within that time, the market settles at the last fair price instead of $0
  or $1. [1] Such games must be handled separately in any comparison.

## Price history

The API lists 2,493 events dated 17 October 2025 to 28 October 2026. [2] Ten are from
2025, all postseason or later. Matching by date alone, the 2026 events cover about
2,417 of that regular season's 2,429 games. Matching game by game is still to do.

Quotes were sampled for randomly chosen 2026 regular-season games, as they stood 10
minutes before the scheduled start. The sample was planned as 20 games; 19 finished
before a time limit. [3]

| Measure | Result |
| --- | --- |
| Gap between bid and ask | 1 cent in 16 games, 2 cents in 3 |
| Contracts traded per market, all told | 24,814 to 499,557, median 126,569 |

The total includes trading after first pitch. The sample shows that usable quotes
exist. It does not show how many contracts were available at the quoted price, which
the price history does not include.

### What this means for the project

- All regular-season price history falls in 2026, a lockbox season. It cannot be
  used to develop or tune anything without spoiling the lockbox.
- A market comparison on 2026 should be planned in advance and run once, together
  with the lockbox.
- One season is a small sample for detecting an edge of a cent or two.

## Fees

- **Formula.** Kalshi's documentation works an example with a price of $0.055 and a
  model fee of $0.00363825 [4], which is exactly 0.07 x 0.055 x 0.945.
- **Multiplier.** The series is listed as fee type `quadratic` with multiplier 1. [5]
  That type refers to the general fee table without maker fees [6], so an order that
  rests on the book and is filled later should pay no trading fee.
- **It has changed.** The series multiplier was set to 0.5 on 7 August 2026 and back
  to 1 on 14 December 2026. [7] However, every first-inning event from 7 August
  onward carries its own multiplier of 1 [2], and an event's setting takes
  precedence. [8] The discount therefore does not appear to have applied to these
  games. The history does not say what the multiplier was before 7 August.
- **Rounding.** Fees are rounded so that the account balance lands on a multiple of
  $0.0001 for individuals who opened their account directly with Kalshi, and $0.01
  for others. [4] Rounding every contract up to a whole cent would overstate the
  cost for a direct account.

As plain arithmetic, a NO ask of $0.50 has a fee of $0.0175, so buying NRFI breaks
even only if the true probability is above 51.75%.

### Not verified

**Kalshi's official fee schedule could not be read.** The website refuses automated
requests, so the figures above come from its API and developer documentation
instead. Open <https://kalshi.com/docs/kalshi-fee-schedule.pdf> in a browser and
confirm the 0.07 rate and the maker fee before relying on them.

Several third-party guides give the same formula but disagree about MLB. One says
MLB game markets charge half the usual fee. These sites were seen only as search
summaries and are not used as evidence.

## Sportsbooks

No free archive of first-inning odds was found. One vendor,
<https://theoddsgap.com/data>, advertises paid closing lines and a free sample week.
Whether it includes first-inning lines was not confirmed. This was a search, not
proof that none exists.

## Sources

1. Contract terms: <https://kalshi-public-docs.s3.amazonaws.com/contract_terms/BASEBALLRFI.pdf>
2. Events: <https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXMLBRFI>
3. Price history: `/historical/markets/{ticker}/candlesticks` on the same API,
   described at <https://docs.kalshi.com/api-reference/historical/get-historical-market-candlesticks>
4. Fee rounding: <https://docs.kalshi.com/getting_started/fee_rounding>
5. Series: <https://api.elections.kalshi.com/trade-api/v2/series/KXMLBRFI>
6. Fee types: <https://docs.kalshi.com/api-reference/market/get-series>
7. Fee changes: <https://api.elections.kalshi.com/trade-api/v2/series/fee_changes?series_ticker=KXMLBRFI&show_historical=true>
8. Event overrides: <https://docs.kalshi.com/api-reference/events/get-events>
