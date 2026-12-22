# The quick-trade score (rebuilt 22 December 2026)

*One score (0-100, higher is better) and one label for every stock and ETF on the site. Statistical estimates to help you
decide, not advice and not a promise. You make the decision and place any trade yourself.*

## What it answers

The owner's definition of a quick trade: **the price is very low right now, and there is good reason to believe it will rise
soon, ideally sharply.** Holding period: up to one week (5 trading days). Sharp: 8% or more.

So the score asks four questions and shows the points for each:

| Part | Points | What goes in |
|---|---|---|
| Low now | 0 to 30 | 5-day change (10 points, all of them at -10%), 20-day change (5, at -20%), distance to the 20-day average (5, at -10%), RSI(14) (5, from 50 down to 25), distance to the nearest support (5, all within 1 typical day, none beyond 3) |
| Likely and big rise | 0 to 50 | chance that the trade ends with a gain after costs (20: none at 44%, all at 58%), chance of touching +8% within 5 days (15: from 3% to 25%), average result after costs (15: from 0 to +0.60%) |
| News and reasons to rise | 0 to 20 | starts at 10 (neutral); see "News points" |
| What could go wrong | minus 0 to 30 | chance of touching -8% within 5 days (15: from 8% to 40%), no support below (3), results due within the week (8), thin trading (up to 4) |

`score = low now + rise + news - risk`, each part with two decimals, then rounded and held between 0 and 100.

**The label comes only from the score:** Buy 70-100, Watch 50-69, Avoid 0-49. A higher score can never carry a worse label
(the build stops if it would).

**Limits on the score:**

- **69 at most (so no Buy)** when one of these is true: less than 95% confidence that the average result after costs is above
  zero; fewer than 12 of the 30 "low now" points; the whole market is falling (index down 3% or more in 5 days); results are
  due within the week; the fall came with results; official bad news, new shares or a takeover offer; checked news says the
  cause is lasting; the official news could not be read; the share goes ex-dividend on the next trading day and the amount
  is not announced yet.
- **49 at most (so Avoid)** when the average result after costs is zero or less, or for a hard flag: old price, turnover under
  US$200,000 a day, a typical day's move above 10% or below 0.1% of the price, or a leveraged or inverse fund.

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
2.38 million stock-days; Hong Kong: 751 stocks, 109 funds, 1.41 million) and counted, for each kind of situation, how often
each ending came first. The situations: results due, a market-wide fall, a fall on results, a fall with new shares, a fall of
10% or 5% in 5 days on its own, a slower slide (RSI under 30, or -15% in 20 days), and none of these; funds have their own.
The website reads the finished tables from `scripts/quick_stats.json`.

**The average result** is built in steps, each shown on the card:

1. *The market's usual next 5 days*, by the index's own last 5 days and the time of the year (S&P 500 since 1970, Hang Seng
   since 1986). In % (standard error):

   | | normal | after -3% | after -5% | last 10 trading days of the year |
   |---|---|---|---|---|
   | US | +0.13 (0.03) | +0.36 (0.12) | +0.59 (0.33) | +0.27 (0.13) |
   | Hong Kong | +0.12 (0.07) | +0.07 (0.09) | +0.59 (0.29) | +0.83 (0.28) |

2. *What each sign added or took away*, measured against equally jumpy stocks on the same day (% ; t in brackets):
   US: fall of 5% on its own +0.02 (0.9), slide +0.02 (0.8), fall on results -0.04 (-1.2), new shares -0.21 (-2.1), weak
   short-term model rank -0.08 (-2.0), **the year's losers in the last 5 trading days of the year +0.85 (4.5)**. Hong Kong:
   fall of 5% -0.01 (-0.6), slide +0.13 (2.2), results -0.08 (-1.3), new shares -1.11 (-3.7), last year's winners +0.06
   (1.6), high model rank +0.11 (3.9).
3. *What using a stop costs on average*: US -0.05%, Hong Kong -0.10% (and -0.05% because the average Hong Kong stock lags its index).
4. *Your costs*: spread, fees and stamp duty. You can change them on the page and the score follows.

Every measured effect is shrunk by its own uncertainty (`effect x t^2 / (1 + t^2)`), so a shaky effect counts for little.
The chances of the endings are then tilted so that their average equals the average result. *Confidence* is the chance that the
true average is above zero, given the standard error.

## News points

Official news is read every night and three times a day from the SEC (8-K, 6-K, offerings, late-filing notices) and HKEXnews
(all announcements) for every company:

- +3 a US stock is low and no official company news is behind the fall
- +3 the fall is market-wide (index down 3% or more in 5 days)
- +4 the year-end window for the year's losers (US, down 20% or more over 12 months, last 5 trading days of the year)
- -4 the fall came with results
- -8 bad official news (insolvency, restated accounts, delisting, default, impairment, cyber attack, late accounts, an
  investigation of a director) or new shares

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
the same days. t-values treat the stock-days of one day as one observation and allow for overlapping weeks.

| US | trades | days | average after costs | extra | ended with a gain | touched +8% |
|---|---|---|---|---|---|---|
| **Learned from data up to 2019, tested on 2020-2026** | | | | | | |
| Buy | 153 | 24 | +2.12% (t 2.8) | +1.54% (3.3) | 62% | 20% |
| Watch | 31,784 | 676 | +0.63% (1.0) | +0.28% (2.5) | 51% | 28% |
| Avoid | 1,392,161 | 1,751 | +0.15% (2.1) | -0.01% | 49% | 10% |
| Each day's 10 highest scores | 17,510 | 1,751 | +0.30% (2.4) | +0.12% (1.5) | 49% | 19% |
| **All years 2015-2026** | | | | | | |
| Buy | 420 | 43 | +3.32% (4.1) | +2.18% (4.7) | 76% | 24% |
| Watch | 58,286 | 1,692 | +0.54% (1.3) | +0.17% (2.5) | 50% | 23% |

| Hong Kong | trades | days | average after costs | extra | ended with a gain | touched +8% |
|---|---|---|---|---|---|---|
| Buy | 0 | | | | | |
| Watch, tested on 2020-2026 | 1,165 | 99 | +0.24% (0.4) | -0.34% (-1.0) | 52% | 27% |
| Avoid, tested on 2020-2026 | 927,098 | 1,713 | -0.53% (-5.4) | 0.00% | 41% | 18% |
| Each day's 10 highest scores, 2020-2026 | 17,072 | 1,713 | -0.50% (-3.5) | +0.02% (0.2) | 42% | 25% |

**How to read it**

- **A Buy is rare.** All past Buys fell in the last days of a year, in the US. 221 of the 420 came in December 2018 alone, so the
  average rests on few separate events: 13 Decembers. Two years lost money (2015: -4.2%, 2017: -0.5%).
- **Watch is not a trade signal.** In the US it did slightly better than the average stock; in Hong Kong it did not.
- **In Hong Kong quick trades lost about 0.5% a week after costs** on average, mainly because of stamp duty, fees and spreads.
- The year's losers bounce around New Year most likely because of tax-loss selling: people sell losers in December to pay less
  tax, and the pressure ends with the year. Hong Kong has no capital-gains tax, and the effect is not there. In the US the
  losers beat equally jumpy stocks in 10 of 13 years.

## Limits you should know

1. The scales and conditions were chosen after looking at the data. The 2020-2026 test uses only averages, effects and chances
   measured up to 2019, but the rules themselves were set with all years in view, so expect less than the table shows.
2. Only securities listed today are in the data. Companies that failed are missing, which makes falls look a little better than
   they were.
3. The history tables use closing prices without dividends added back (a small error, mostly for funds and high payers).
4. News can move a price past the stop overnight: the loss can be larger than planned.
5. The year-end averages in Hong Kong come from the index (39 years, a gain in 28), not from proof that low stocks bounce then.
6. The site's prices are end-of-day closes; between two closes the score does not change.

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

Checked on the site's own 14 years of prices: RSI under 30, RSI(2) under 5, the lower Bollinger band, high volume and an up day
after the fall gave almost no edge over the average stock (0.1 to 0.2% a week, t about 1 or less). They are used to say *how
low* a price is, not to promise a bounce.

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
