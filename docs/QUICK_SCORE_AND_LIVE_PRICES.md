# A score that changes every day, and fresher prices

*December 2026. How the site's short-term side works now, what it can and cannot do, and why. Not investment advice.*

## First, is the site "100 times better"? No

Nobody can make short-term forecasts 100 times more accurate: over a day or a week most of a price's move is
random, for professionals too. What can be made much better is everything around the forecast: data that is fresh,
a score that reacts to each day's news, labels that mean something, honest measurements of how often it was right,
and costs that are never forgotten. That is what this upgrade does.

## Why a free website cannot beat professional short-term traders

| What professionals have | Why it decides short-term trading | What this site has |
|---|---|---|
| Real-time prices and the full order book, in microseconds | Most of a short-term edge is gone within seconds to minutes | Prices refreshed every 15 minutes in trading hours, delayed (Hong Kong by at least 15 minutes, as the exchange requires for free data) |
| Costs of a few hundredths of a percent, often rebates for providing prices | Short-term edges are about 0.1-0.5% per trade; retail costs are similar or bigger (Hong Kong: 0.1% stamp duty each way plus the spread) | Shows the expected result after costs for every security and holding period |
| Hundreds of positions at once | A small edge only shows up reliably across many trades; with 3-5 positions, luck dominates | Ranks the whole market, but each user holds a few |
| Paid data: analyst revisions, order flow, options flow, card spending, web traffic | The signals with the most short-term power are in data that costs millions a year | Free data only: prices, volume, results, filings, short selling, news headlines |
| Research teams testing thousands of ideas; signals decay once published | Known signals get weaker as more people trade them | 22 published short-term signals, tested every night on years the model had not seen |

The site's own tests say the same. Over 2024-2026, on data the models had not seen, the short-term signals ranked
securities with a correlation of about 0.03 with what happened next. That is real but small, typical of
professional signals too: they profit from it with scale and low costs, not with accuracy.

Even most professionals do not beat the market after fees: S&P's SPIVA reports find that over 15 years around nine
in ten actively managed US large-company funds trail the S&P 500. A cheap index fund held
for years beats most short-term traders, professional or not.

## Where the site can be better than many professionals

- It says how often it was right, on years it had not seen, and keeps scoring itself every day from now on.
- It has nothing to sell you and no reason to make a forecast look better than it is.
- It puts trading costs next to every expected gain.
- It refuses to show a score when no signal passed its test.

## How to have a dynamic score: the methods, and what the site does

| Method | What it means | On the site |
|---|---|---|
| 1. Recalculate from each day's data | New prices, volumes and results every trading day, then every score again | Done: the nightly run (22:17 UTC, Monday-Friday, after the US close; Hong Kong closed at 08:00 UTC) |
| 2. Fast-moving inputs | Signals that change daily: last day's, week's and month's moves, unusual volume, overnight vs daytime returns, recent results surprise, results due soon, the sector's moves, distance from the 52-week high | Done: 22 published signals, each listed on the method page |
| 3. Re-train the models every night | Fit on all past weeks, so the weights follow the market | Done: next-day, 3-day, 1-week and 1-month models |
| 4. Test out of sample, every night | Judge each model only on years it had not seen | Done: the last 3 years, walk-forward with a gap |
| 5. Weight by measured reliability | A horizon that proved reliable counts more; one that did not counts zero | Done: the **Quick score (Eq 90)** blends the horizons with weights = max(0, t-statistic) and gives no score when none passed |
| 6. Explain each day's score | Which signals moved it, in plain words | Done: the top 3 drivers on every stock page and in the Quick trades list |
| 7. Change since yesterday and history | A score that moves should show how | Done: ▲/▼ change and a 20-day history from a nightly archive |
| 8. Live track record of the score itself | Keep every day's scores and check them against what happened | Done: starts with the first archived day and fills in by itself |
| 9. Fresher prices during the day | Prices between nightly runs | Done: **live prices every 15 minutes in trading hours** on charts, stock pages and the Quick trades list |
| 10. Recalculate the score during the day | A score from mid-session prices | Not done: the models are trained and tested on closing prices, so a mid-day score would be untested. Free intraday history is only about 60 days; once the site's own archive holds months of intraday data, an intraday model can be tested |
| 11. Regime-dependent weights | Different weights in calm and stressed markets | Not yet: needs its own out-of-sample test first |
| 12. Real-time data and order books | Tick data, depth, trade flow | Not possible for free: exchange licences |

## Live prices: what they are, and their limits

- A GitHub workflow runs every 15 minutes in each market's trading hours, fetches every security's 1-minute prices
  (20 securities per request, about 30 requests per market, paced and with an honest User-Agent) and turns them
  into 5-minute bars, pushed as small files to the branch `live`.
- The website reads them straight from GitHub. Nothing is republished, so the page shows them within minutes
  (GitHub caches each file for up to 5 minutes).
- Delays: Hong Kong prices are at least 15 minutes old (exchange rule for free data), US prices a few minutes; a
  scheduled run can start late when GitHub is busy. Every place that shows a live price says what time it is from.
- Live bars are built from 1-minute prices, so their high and low can be slightly narrower than the true trading
  range, and they have no volume until the nightly update replaces them.
- Scores do not change during the day: they use closing prices and are recalculated every night.

## Measured after the first run (14 December 2026, prices of 11 December)

- **Scored:** 500 US and 500 Hong Kong company shares (ETFs have no Quick score: the short-term models are trained on
  company shares). Scores are spread evenly from 0 to 100, about 100 shares in each band of ten.
- **Which horizons count tonight:** United States: only the 3-day model passed (weight 2.5); the next-day and 1-week
  models found no reliable signal. Hong Kong: all three (weights 2.1, 3.3 and 2.9).
- **Out of sample, 2024-2026 (153 weekly tests, years the models had not seen), buying the top 10% vs the average
  share:**
  - United States, 3 days: **+0.40% before costs, +0.38% after**, better than the average in 58% of tests.
  - Hong Kong: next day +0.04%, 3 days +0.17%, 1 week +0.02% before costs; **after buying and selling (stamp duty
    0.1% each way plus spreads) -0.35%, -0.25% and -0.39%**. In Hong Kong the edge is real but smaller than the costs,
    so the page shows the expected result after costs next to every score.
- **What tops the list tonight:** in the US, shares that fell hard over the last week or month but whose latest
  results beat the trend (for example Dell, Vertiv, Bloom Energy; Nvidia scores 99 after a 26.5% fall in a month
  with revenue up 106%); in Hong Kong, banks that fell against their sector last week (BOC Hong Kong, Dah Sing,
  Standard Chartered): the short-term bounce-back effect.
- **Live record:** the first archived day is 11 December 2026; from the next nightly run on, every day's scores are
  checked against what happened over the next 1, 3 and 5 trading days and shown on the Quick trades page.
- **Live prices:** tested on GitHub: 550 of 560 Hong Kong and 584 of 584 US securities refreshed in about 35 seconds
  per market (the 10 missing are small Hong Kong shares Yahoo has no intraday prices for).
