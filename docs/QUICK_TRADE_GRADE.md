# The quick-trade score (rebuilt 22 December 2026)

*One score (0-100, higher is better) and one label for every stock and ETF on the site. Statistical estimates to help you
decide, not advice and not a promise. You make the decision and place any trade yourself.*

## What a professional quick trade is

Not "a price that is low now and must rise a lot this week". Nobody can know that, and on our own data the big fallers of the
week did no better than other equally jumpy stocks. What professionals look for in a trade of a few days:

1. **a strong stock at a good moment**: a short dip in a rising price, a breakout from a quiet spell on heavy volume, or good
   results that the market is still digesting;
2. **a reason** (news, results, the season), and no bad news behind the fall;
3. **a planned way out before buying**: a stop-loss, a target and a time limit;
4. **a limited loss**: about 1% of the account when the stop is hit, so the size of the trade follows from the stop;
5. **easy to sell**: enough turnover, small costs;
6. **odds only a little better than a coin flip, after costs**, used many times with small sizes. One single trade proves nothing.

The score measures exactly these points for the next 5 trading days.

## Five parts, 100 points

Every part only adds points. The most possible is 30 + 20 + 25 + 10 + 15 = **100**.

| Part | Points | What goes in |
|---|---|---|
| Is now a good moment? | 0 to 30 | 10 is an ordinary day. **Dip:** up to +20 for a very low RSI(2) (none at 20, all at 5) times strength (none when the stock is stronger than 50% of its market, all at 90%), only in an uptrend. **Low price:** up to +5 for how low it is; the larger of the two counts. **Just ran up:** up to -10 for a 5-day rise above 5% (all at 15%) or an RSI(14) above 70 (all at 85). **Breakout:** at least 15 to 20. **Good results in Hong Kong:** at least 28. **The year's losers in the US** with 4 or fewer trading days left in the year: 30 |
| Is it one of the strong ones? | 0 to 20 | 14 x the share of its market's stocks with a lower 12-month return (the last month left out), +3 above its 200-day average, +3 when the 50-day average is above the 200-day average |
| How likely and how big is a gain? | 0 to 25 | chance that the trade ends with a gain after costs (10: none at 44%, all at 56%), average result after costs (10: none at -0.3%, all at +0.4%), chance of touching +8% within 5 days (5: none at 3%, all at 25%) |
| News | 0 to 10 | 5 is neutral; see "News points" |
| How safe is it if things go wrong? | 0 to 15 | chance of touching -8% within 5 days (7: none at 30%, all at 2%), support below the price (2), no results due within the week (3), turnover (3: none at US$200,000 a day, all at US$5 million) |

`score = moment + strength + odds + news + safety`, each part with two decimals, then rounded.

**The label comes only from the score:** Buy 70-100, Watch 60-69, Avoid 0-59. A higher score can never carry a worse label
(the build stops if it would). "Avoid" means *no quick trade now*; it says nothing about keeping a stock for years. The page also
shows the place in its market (for example "US no. 1 of 584"), as most ranking sites do; the place is not part of the label.

**Limits on the score:**

- **69 at most (so no Buy)** when one of these is true: the average result after costs is zero or less; less than 95% confidence
  that it is above zero (at the turn of the year it is enough to be sure with an ordinary week's odds); the whole market is falling
  (index down 3% or more in 5 days); results are due within the week; the fall came with results; official bad news, new shares or a
  takeover offer; checked news says the cause is lasting or that a decision is due that can move the price sharply; the official
  news could not be read; the share goes ex-dividend on the next trading day and the amount is not announced yet; **the market's
  own test of scores of 70 or more did not clearly make money** (true for Hong Kong at the moment, so Hong Kong has no Buy label).
- **49 at most (so Avoid)** when it can't be traded sensibly: old price, turnover under US$200,000 a day, a typical day's move
  above 10% or below 0.1% of the price, a leveraged or inverse fund, or a price pinned to a takeover offer (typical day under 1%).

### Why the older version was replaced

The version of the morning of 22 December gave 30 points for a low price, 50 for the expected rise, 20 for news, and took off up
to 30 for risk (also 100 at most, but the table on the page looked like 130). It put 1,134 of 1,144 names under "Avoid", and most
of its points went to falls. Our own history shows that a fall alone is not an advantage (see "Which signals worked"). The new
version gives most points to what did better in that history: a short dip in a strong stock (both markets), a breakout, good results
(Hong Kong) and the year's losers around New Year (US).

## The trade behind the numbers

A *typical day's move* is ATR(14), the average true range of the last 14 days. *Support* is the nearest of the 10-, 20-, 60-
and 250-day lows that is at least a quarter of a typical day below the price.

- **Buy** at the next day's open.
- **Stop-loss** just under the support: distance to the support plus a quarter of a typical day, at least 1 and at most 2
  typical days; 1.5 when no support is near.
- **Target range:** 1 typical day up (first target) to 2 typical days up (second target).
- **Time limit:** the close of the 5th trading day.
- Prices are rounded to the steps the exchange accepts. A gap through a level fills at the open. A day that touches both
  levels counts as the stop. No trade if the open is already beyond a level.

**Reward-to-risk** = (second target - price) / (price - stop).

## Where the chances come from

`scripts/research/quick_stats.py` replayed this exact trade on every stock and fund since 2015 (US: 805 stocks, 63 funds,
2.38 million stock-days; Hong Kong: 751 stocks, 109 funds, 1.41 million) and counted, for each kind of moment, how often each
ending came first. The kinds, first match wins: results due, a market-wide fall, a fall on results, a fall with new shares or bad
official news, good results, a breakout, a dip in a strong stock, a fall of 10% or 5% in 5 days on its own, a slower slide, and none
of these; funds have their own. The website reads the finished tables from `scripts/quick_stats.json`.

**The average result** is built in steps, each shown on the card:

1. *The market's usual next 5 days*, by the index's own last 5 days and the time of the year (S&P 500 since 1970, Hang Seng
   since 1986). In % (standard error in points):

   | | normal | after -3% | after -5% | last 10 trading days of the year |
   |---|---|---|---|---|
   | US | +0.13% (0.03) | +0.36% (0.12) | +0.59% (0.33) | +0.27% (0.13) |
   | Hong Kong | +0.12% (0.07) | +0.07% (0.09) | +0.59% (0.29) | +0.83% (0.28) |

2. *What each sign added or took away*, measured against equally jumpy stocks on the same day (in %, already shrunk; t of the
   measured effect in brackets).
   US: the year's losers at the year's end +0.85 (4.5); fall with new shares or bad official news -0.26 (-2.7); short dip in a strong stock +0.11 (2.3); breakout +0.11 (1.6); just ran up -0.08 (-2.1); weak short-term model rank -0.08 (-1.9); fall on results -0.06 (-1.4); near its 250-day high in an uptrend -0.04 (-2.4).
   Hong Kong: fall with new shares or bad official news -0.59 (-2.5); good results +0.36 (5.2); slow slide +0.16 (2.7); short dip in a strong stock +0.12 (2.2); strongest 10% +0.12 (2.6); high short-term model rank +0.09 (3.4); near its 250-day high in an uptrend +0.09 (2.3); just ran up -0.09 (-2.2); weakest 10% -0.06 (-2.0); fall on results -0.03 (-0.8); breakout +0.03 (0.7).
3. *What using a stop costs on average*: US -0.05%, Hong Kong -0.10% (and -0.05% because the average Hong Kong stock lags its index).
4. *A limit for calm stocks*: the average is never taken to be more than 0.6 of a typical day's move. Without it, very calm
   shares and funds were credited with the whole market's year-end gain, which they never made.
5. *Your costs*: spread, fees and stamp duty. You can change them on the page and the score follows.

Every measured effect is shrunk by its own uncertainty (`effect x t^2 / (1 + t^2)`), so a shaky effect counts for little.
The chances of the endings are then tilted so that their average equals the average result. *Confidence* is the chance that the
true average is above zero, given the standard error.

## News points

Official news is read every night and three times a day from the SEC (8-K, 6-K, offerings, late-filing notices) and HKEXnews
(all announcements) for every company. 5 points are neutral:

- +1 the fall is market-wide (index down 3% or more in 5 days)
- -2 the fall came with results
- -4 the fall came with bad official news (insolvency, restated accounts, delisting, default, impairment, cyber attack, late accounts,
  an investigation of a director) or new shares

News a person checked is kept in `scripts/news_checks.json` with source, date and link. It counts for 7 days, with fixed points:
downgrade -3; price target cut -2; weak sales update -2; sector or market news that explains the fall and is still open -2;
news that directly hurts the company's own business (for example a law aimed at it) -4; results or guidance worse than expected,
if not already counted, -4; new good company news +3; buybacks, events that can go either way, or nothing found 0. All items
together count for -5 to +5. Names that are not in the file were not checked by a person; the card says so.

## Dividends

Prices are compared with past dividends added back, so an ex-dividend day does not look like a fall. For Hong Kong the site
reads the exchange's dividend forms: when a share goes ex-dividend on the next trading day, a buyer at the open does not get the
dividend and the price should open lower by about that much, so the target range and the stop are measured from the price
without it. Upcoming US ex-dividend dates are not read (the site has no official source for them); most US companies that pay do so every quarter, in smaller amounts.
The market calendar here knows weekends, Christmas and New Year, but not every other holiday.

## Does it work? The test

Finished score, on every past stock-day, after costs, up to 5 trading days. "Extra" is the result above the average stock on
the same days. t-values (in brackets) treat the stock-days of one day as one observation and allow for overlapping weeks; from about
2 on, luck is an unlikely explanation. The last column: how often +8% / -8% was touched.

**United States**

| | trades | days | average after costs | extra | ended with a gain | touched +8% / -8% |
|---|---|---|---|---|---|---|
| *Learned from data up to 2019, tested on 2020-2026* | | | | | | |
| Buy (70-100) | 6,081 | 1,007 | +1.09% (4.5) | +0.77% (5.9) | 57% | 20% / 9% |
| Watch (60-69) | 92,510 | 1,748 | +0.21% (1.6) | +0.02% (0.5) | 49% | 13% / 12% |
| Avoid (0-59) | 1,325,507 | 1,751 | +0.15% (2.1) | -0.01% (-3.2) | 49% | 10% / 9% |
| Each day's 10 highest scores | 17,510 | 1,751 | +0.31% (3.0) | +0.14% (1.9) | 49% | 15% / 12% |
| Every stock, every day | 1,424,098 | 1,751 | +0.16% (2.2) | -0.01% (-3.5) | 49% | 10% / 9% |
| *All years 2015-2026* | | | | | | |
| Buy (70-100) | 18,396 | 2,268 | +0.59% (3.2) | +0.40% (4.8) | 52% | 12% / 8% |
| Watch (60-69) | 136,663 | 3,006 | +0.22% (2.1) | +0.03% (0.9) | 49% | 11% / 10% |
| Avoid (0-59) | 2,190,285 | 3,009 | +0.13% (2.6) | -0.01% (-4.6) | 49% | 8% / 7% |
| Each day's 10 highest scores | 30,090 | 3,009 | +0.23% (3.3) | +0.07% (1.6) | 49% | 11% / 10% |
| Every stock, every day | 2,345,344 | 3,009 | +0.14% (2.8) | -0.01% (-4.6) | 49% | 8% / 7% |

**Hong Kong**

| | trades | days | average after costs | extra | ended with a gain | touched +8% / -8% |
|---|---|---|---|---|---|---|
| *Learned from data up to 2019, tested on 2020-2026* | | | | | | |
| Buy (70-100) | 43 | 24 | +0.10% (0.1) | -1.02% (-0.8) | 51% | 40% / 19% |
| Watch (60-69) | 26,675 | 1,684 | -0.28% (-1.9) | +0.19% (2.6) | 44% | 24% / 19% |
| Avoid (0-59) | 901,545 | 1,713 | -0.54% (-5.4) | -0.00% (-0.8) | 41% | 18% / 16% |
| Each day's 10 highest scores | 17,072 | 1,713 | -0.43% (-3.7) | +0.09% (1.1) | 43% | 24% / 21% |
| Every stock, every day | 928,263 | 1,713 | -0.53% (-5.4) | +0.00% (1.0) | 41% | 18% / 16% |
| *All years 2015-2026* | | | | | | |
| Buy (70-100) | 496 | 166 | +0.50% (1.2) | +0.20% (0.7) | 51% | 26% / 13% |
| Watch (60-69) | 45,999 | 2,859 | -0.10% (-0.8) | +0.22% (4.4) | 46% | 22% / 17% |
| Avoid (0-59) | 1,351,765 | 2,943 | -0.53% (-7.1) | -0.01% (-2.0) | 41% | 16% / 14% |
| Each day's 10 highest scores | 29,372 | 2,943 | -0.38% (-4.4) | +0.12% (2.3) | 44% | 21% / 18% |
| Every stock, every day | 1,398,260 | 2,943 | -0.51% (-6.9) | +0.00% (1.2) | 42% | 17% / 14% |

**By range of the score, all years**

| US score | trades | average after costs | extra |
|---|---|---|---|
| 70-100 | 18,396 | +0.59% (3.2) | +0.40% (4.8) |
| 60-69 | 136,663 | +0.22% (2.1) | +0.03% (0.9) |
| 50-59 | 1,041,143 | +0.09% (2.0) | -0.04% (-2.7) |
| 40-49 | 946,213 | +0.16% (3.0) | +0.00% (0.4) |
| 30-39 | 194,104 | +0.21% (2.2) | +0.06% (1.3) |
| 0-29 | 8,825 | -0.22% (-0.5) | -0.21% (-0.7) |

| Hong Kong score | trades | average after costs | extra |
|---|---|---|---|
| 70-100 | 496 | +0.50% (1.2) | +0.20% (0.7) |
| 60-69 | 45,999 | -0.10% (-0.8) | +0.22% (4.4) |
| 50-59 | 131,462 | -0.32% (-3.1) | +0.02% (0.6) |
| 40-49 | 561,201 | -0.49% (-7.1) | +0.03% (2.1) |
| 30-39 | 582,978 | -0.58% (-7.0) | -0.01% (-0.9) |
| 0-29 | 76,124 | -0.73% (-4.8) | -0.25% (-4.0) |

**US Buys by year** (average after costs, number of trades): 2015: -0.89% (1,563), 2016: +0.44% (1,362), 2017: +0.53% (1,536), 2018: +1.14% (1,811), 2019: +0.68% (1,184), 2020: +1.22% (1,132), 2021: +0.75% (1,769), 2022: +1.23% (1,681), 2023: +0.58% (1,588), 2024: +0.72% (1,860), 2025: +0.45% (1,524), 2026: +0.18% (1,386).

**How to read it**

- **A US Buy was a little better than a coin flip:** 52% ended with a gain over all years, 57% in the unseen years. So even a Buy fails in
  almost half of the cases. The advantage is in the average over many trades, not in any single one.
- **Below 70 the US score hardly sorts.** Watch did about as well as the average stock. Only 70 or more stood out.
- **In Hong Kong the higher the score the better the result, but from a low level:** a week's trade lost about 0.5% on average after
  costs, mostly because of stamp duty, fees and spreads. Scores of 70 or more were rare (496 trades) and their gain can be luck, so
  Hong Kong gets no Buy label until its own test is convincing (average above zero, t of 2 or more over all years, and above zero in the unseen years).
- **A large part comes from the turn of the year.** Without the last 9 trading days of the year the US Buys of 2020-2026 made +0.77% (t 3.4)
  instead of +1.09%, and over all years +0.34% (t 3.0) instead of +0.59%. (Measured before the limit for calm stocks was added, on the same trades.)
- **Costs matter:** with 0.30% costs a round trip instead of 0.05%, the US Buys of all years made +0.32% (t 1.8).
- **A few big winners carry the average:** without the best 5% of the trades, the US Buys of all years made +0.08%.

## Which signals worked, and which did not

The same trade after 14 well-known signals, all years, after costs (cases with results due within the week are left out, except in the line about them). "Extra": against the average stock of the same day. "Alike":
against equally jumpy stocks on the same day.

| United States | cases | average after costs | extra | alike |
|---|---|---|---|---|
| Every stock, every day | 2,168,408 | +0.15% (2.8) | -0.00% (-0.8) |  |
| **Short dip in a strong, rising stock** (RSI(2) under 5, uptrend, stronger than 70% of its market) | 23,994 | +0.31% (2.9) | +0.16% (2.6) | +0.13% (2.3) |
| The same dip without an uptrend | 77,167 | +0.18% (1.3) | +0.01% (0.2) | -0.01% (-0.2) |
| Fell 5% or more in 5 days | 195,332 | +0.31% (2.2) | +0.07% (1.6) | -0.01% (-0.3) |
| RSI(14) under 30 | 69,233 | +0.24% (1.2) | +0.04% (0.8) | +0.01% (0.2) |
| Below the lower Bollinger band | 109,350 | +0.14% (1.0) | +0.00% (0.1) | -0.02% (-0.7) |
| **Breakout** from a quiet spell to a new 50-day high, on at least 1.5 times the usual volume | 2,013 | +0.21% (2.0) | +0.18% (1.9) | +0.16% (1.8) |
| The same on at least 3 times the usual volume | 434 | +0.56% (2.7) | +0.46% (2.3) | +0.38% (2.0) |
| New 52-week high | 61,280 | -0.10% (-2.1) | -0.10% (-2.6) | -0.10% (-3.2) |
| Strongest 10% of the last 12 months | 203,403 | +0.18% (2.3) | +0.04% (0.8) | -0.01% (-0.1) |
| Up 8% or more in 5 days | 96,340 | +0.10% (0.8) | -0.05% (-0.8) | -0.09% (-2.0) |
| **Good results** (up 5% or more in 5 days, results in those days) | 27,872 | +0.21% (1.8) | +0.02% (0.4) | +0.01% (0.3) |
| Bad results (down 5% or more in 5 days, results in those days) | 21,105 | +0.26% (1.8) | -0.00% (-0.0) | -0.07% (-1.1) |
| Results due within 5 days | 108,950 | +0.33% (4.1) | +0.11% (3.3) | +0.11% (3.4) |
| **The year's losers** (down 20% or more), bought in the last 5 trading days of the year | 5,000 | +1.72% (2.5) | +1.06% (5.0) | +0.84% (5.3) |

| Hong Kong | cases | average after costs | extra | alike |
|---|---|---|---|---|
| Every stock, every day | 1,350,269 | -0.52% (-7.0) | -0.00% (-0.6) |  |
| **Short dip in a strong, rising stock** (RSI(2) under 5, uptrend, stronger than 70% of its market) | 14,152 | -0.43% (-3.0) | +0.17% (2.4) | +0.19% (3.2) |
| The same dip without an uptrend | 76,549 | -0.68% (-5.1) | -0.11% (-3.4) | -0.09% (-3.3) |
| Fell 5% or more in 5 days | 199,545 | -0.57% (-4.2) | -0.09% (-2.6) | -0.04% (-2.0) |
| RSI(14) under 30 | 61,931 | -0.44% (-2.5) | +0.00% (0.1) | +0.03% (0.8) |
| Below the lower Bollinger band | 72,150 | -0.70% (-4.5) | -0.12% (-4.0) | -0.11% (-4.2) |
| **Breakout** from a quiet spell to a new 50-day high, on at least 1.5 times the usual volume | 1,418 | -0.26% (-1.4) | +0.12% (0.9) | +0.12% (0.9) |
| The same on at least 3 times the usual volume | 562 | -0.01% (-0.0) | +0.35% (1.7) | +0.30% (1.5) |
| New 52-week high | 17,924 | -0.45% (-3.6) | +0.06% (0.8) | +0.07% (1.0) |
| Strongest 10% of the last 12 months | 124,344 | -0.46% (-4.9) | +0.06% (1.1) | +0.12% (2.9) |
| Up 8% or more in 5 days | 109,040 | -0.56% (-3.9) | -0.12% (-2.6) | -0.07% (-2.0) |
| **Good results** (up 5% or more in 5 days, results in those days) | 12,541 | -0.14% (-0.6) | +0.28% (3.5) | +0.30% (4.1) |
| Bad results (down 5% or more in 5 days, results in those days) | 10,560 | -0.62% (-2.1) | -0.21% (-2.6) | -0.25% (-3.4) |
| Results due within 5 days | 55,979 | -0.25% (-1.6) | +0.32% (7.8) | +0.31% (7.8) |
| **The year's losers** (down 20% or more), bought in the last 5 trading days of the year | not there in this market | | | |

- **"It fell a lot, so it must bounce" did not work** in either market: against equally jumpy stocks the big fallers were level (US) or
  worse (Hong Kong). The famous "oversold" readings (RSI under 30, the lower Bollinger band) did nothing in the US.
- **The dip in a strong stock worked in both markets**, a small edge. The same dip without an uptrend did not.
- **The year's losers around New Year** are the strongest pattern, in the US only: in 10 of 13 years they beat similar shares. The likely reason is
  tax: people sell losers in December to pay less tax, and that pressure ends with the year. Hong Kong has no capital-gains tax, and the effect is not there.

## Second check: the test repeated by a separate program

A helper that had only the written rules, not our program, wrote its own program and ran the same history again (22 December 2026).
On the last day of the data, 1,395 of 1,438 securities got exactly the same score in both programs, 42 differed by one point and one by
13 (its price series has a missing day, which the two programs treat differently). The history gave nearly the same trades and results.
Only the Hong Kong Buys of 2020-2026 differ visibly; they are so few that a handful of trades changes the average, one more reason not to trust them.

| | trades, ours | trades, second program | average after costs, ours | second program | extra, ours | second program |
|---|---|---|---|---|---|---|
| United States, 2020-2026, unseen: Buy (70-100) | 6,081 | 6,070 | +1.09% | +1.09% | +0.77% | +0.77% |
| United States, 2020-2026, unseen: Watch (60-69) | 92,510 | 92,107 | +0.21% | +0.20% | +0.02% | +0.02% |
| United States, 2020-2026, unseen: 10 highest of each day | 17,510 | 17,245 | +0.31% | +0.32% | +0.14% | +0.15% |
| United States, all years: Buy (70-100) | 18,396 | 18,360 | +0.59% | +0.59% | +0.40% | +0.40% |
| United States, all years: Watch (60-69) | 136,663 | 136,071 | +0.22% | +0.22% | +0.03% | +0.03% |
| United States, all years: 10 highest of each day | 30,090 | 29,644 | +0.23% | +0.24% | +0.07% | +0.09% |
| Hong Kong, 2020-2026, unseen: Buy (70-100) | 43 | 48 | +0.10% | +0.46% | -1.02% | -0.77% |
| Hong Kong, 2020-2026, unseen: Watch (60-69) | 26,675 | 26,856 | -0.28% | -0.27% | +0.19% | +0.19% |
| Hong Kong, 2020-2026, unseen: 10 highest of each day | 17,072 | 16,911 | -0.43% | -0.44% | +0.09% | +0.08% |
| Hong Kong, all years: Buy (70-100) | 496 | 496 | +0.50% | +0.55% | +0.20% | +0.23% |
| Hong Kong, all years: Watch (60-69) | 45,999 | 46,163 | -0.10% | -0.09% | +0.22% | +0.23% |
| Hong Kong, all years: 10 highest of each day | 29,372 | 29,120 | -0.38% | -0.38% | +0.12% | +0.12% |

## Limits you should know

1. 24 kinds of moments were tried and the points were set after looking at all years. The 2020-2026 test uses only averages, effects and
   chances measured up to 2019, but the rules themselves were chosen with everything in view, so expect less than the tables show.
2. Only securities listed today are in the data. Companies that failed or were taken over are missing, which makes the results look a
   little better than they were.
3. The history tables use closing prices without dividends added back (a small error, mostly for funds and high payers).
4. News can move a price past the stop overnight: the loss can be larger than planned.
5. The year-end averages in Hong Kong come from the index (39 years, a gain in 28).
6. The site's prices are end-of-day closes; between two closes the score does not change.
7. The score was written and tested by the site's own program. A second program, written only from the rules, repeated the test (see "Second check").

## What the well-known signal sites do, and what the evidence says

Read through a search tool's extracts in December 2026, not on the pages themselves.

| Site | Signals | Target price | Published evidence |
|---|---|---|---|
| [TradingView](https://www.tradingview.com/support/solutions/43000614331-technical-ratings/) technical ratings | votes of moving averages and oscillators, averaged from -1 to +1 | none | no hit rate found |
| [Barchart](https://www.barchart.com/cheatsheet.php?sym=GE) | 13 studies; about 50 trigger prices for the next day | pivot levels and standard deviations | no accuracy record found |
| [StockInvest.us](https://stockinvest.us/digest/price-target) | daily signals for 45,000+ companies | several methods, "no one formula" | no hit rate found |
| [TipRanks](https://www.tipranks.com/glossary/h/how-analysts-are-ranked) | analysts' ratings and their records | average of 12-month analyst targets | its own count of 180,421 ratings: right 51.01% of the time |
| [Danelfin](https://danelfin.com/how-it-works) | AI score: chance to beat the market over 3 months | none for a week | its own backtest |
| [Tickeron](https://tickeron.com/trading-investing-101/) | chart patterns, AI robots | breakout level plus the pattern's height | win rates reported by itself, no independent check found |
| [Autochartist](https://tradersupport.autochartist.com/), Trading Central | chart patterns, pivots | forecast zone; two targets and a pivot | share of patterns that reached the price; not a profit figure |
| moomoo / Futu "Bottom Signal" | MACD, RSI, KDJ, Bollinger bands | none | no win rate published |

Independent studies:

- Falls **without company news** bounce more than falls with news: Da, Liu & Schaumburg (2014, *Management Science*), Savor
  (2012, *Journal of Financial Economics*), Chan (2003, *Journal of Financial Economics*). After bad news prices tend to drift on.
- Reversals pay more when **fear is high** (a high VIX): Nagel (2012, *Review of Financial Studies*).
- **Costs eat most of it:** Avramov, Chordia & Goyal (2006, *Journal of Finance*); for large, liquid shares something can be left:
  de Groot, Huij & Zhou (2012, *Journal of Banking & Finance*).
- **Chart rules:** 56 of 95 modern studies found profits, 20 losses, 19 mixed (Park & Irwin 2007, *Journal of Economic Surveys*);
  the best rules could not have been picked in advance (Bajgrowicz & Scaillet 2012, *Journal of Financial Economics*).
- **Stops** limit a loss but lower the average result unless prices trend: Kaminski & Lo (2014, *Journal of Financial Markets*).
- **Year-end tax selling:** Poterba & Weisbenner (2001, *Journal of Finance*); Haug & Hirschey (2006, *Financial Analysts Journal*)
  found the January effect mainly in small companies and doubt the tax explanation.

Our own history agrees with the careful ones: a fall, an RSI under 30 or a price below the lower Bollinger band alone gave no
advantage over equally jumpy stocks. A short dip in a strong, rising stock did, but only a small one (see "Which signals worked").

## How ranking sites build their scores

What 116 websites and services rank, how, on what scale and who gets the top grade is in `docs/RANKING_100_SITES.md`. What this site took
from them: parts with visible weights, a strength measured against all other stocks of the market, a place in the market next to
the score, and few names at the top. What it does differently: it says how past top scores really did, including where they failed.

## Files

- `site/quickgrade.js`: every formula (runs in the browser and in the nightly build)
- `site/quicktrade.js`, `site/quick.js`: the card and the list, in both wordings
- `scripts/quick_grades.js`: scores all securities at every deploy and writes `data/quick_grades.json`
- `scripts/quick_stats.json`: the history tables; made by `scripts/research/quick_stats.py`
- `scripts/research/export_prices.py`, `export_filings.py`, `export_hk_news.py`: the research data
- `scripts/news_checks.json`: news checked by a person
- `engine/data/filings.py`: official news and Hong Kong dividend forms
- `engine/data/prices.py` (`keep_known_days`): Yahoo's daily history loses Hong Kong fund days it already had; the nightly update
  keeps them from the previous download. `engine/data/hk_quotes.json`: HKEX's official fund prices of 18 and 21 December 2026, when
  Yahoo's were wrong or missing. HKEX's own daily file is also asked for every night (`engine/data/hkex.py`), but its site refuses
  GitHub's computers (every request on 22 December 2026), so this check only works where the site answers
- `tests/test_quick_grade.py`: the tests
- `docs/RANKING_100_SITES.md`: how other websites rank stocks and funds
