# A score that changes every day, and fresher prices

> **Update (Dec 22, 2026):** the Quick score is no longer shown as a rating of its own. It is the "short-term model rank", a small
> input of the one quick-trade score: since 2015, low US stocks with a weak rank did about 0.1% worse over 5 days, and Hong
> Kong stocks with a rank above 90 about 0.1% better. See docs/QUICK_TRADE_GRADE.md.
>
> **Update (Dec 23, 2026):** the quick-trade score (score, label, target range, stop, chances) is now worked out again every 5 minutes
> while a market trades. How, and how well a score from the middle of the day did in the past: "During the trading day" in
> docs/QUICK_TRADE_GRADE.md. The other ratings and forecasts still change once a day, after the close.

*December 2026. How the site's short-term side works now, what it can and cannot do, and why. Not investment advice.*

## First, is the site "100 times better"? No

Nobody can make short-term forecasts 100 times more accurate: over a day or a week most of a price's move is
random, for professionals too. What can be made much better is everything around the forecast: data that is fresh,
a score that reacts to each day's news, labels that mean something, honest measurements of how often it was right,
and costs that are never forgotten. That is what this upgrade does.

## Why a free website cannot beat professional short-term traders

| What professionals have | Why it decides short-term trading | What this site has |
|---|---|---|
| Real-time prices and the full order book, in microseconds | Most of a short-term edge is gone within seconds to minutes | Prices refreshed every 5 minutes in trading hours (every 10 in the US pre-market and after hours), delayed (Hong Kong by at least 15 minutes, as the exchange requires for free data) |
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
| 9. Fresher prices during the day | Prices between the full updates | Done: **live prices every 5 minutes in trading hours**, US pre-market and after hours included, on charts, stock pages, the rankings and the Quick trades list, which update by themselves while open |
| 10. Recalculate the score during the day | A score from mid-session prices | Done since December 23, 2026 for the **quick-trade score**, every 5 minutes, after a test on about three years of hourly prices (`scripts/research/midday.py`). Not done for the short-term models of this page: they are trained and tested on closing prices |
| 11. Regime-dependent weights | Different weights in calm and stressed markets | Not yet: needs its own out-of-sample test first |
| 12. Real-time data and order books | Tick data, depth, trade flow | Not possible for free: exchange licenses |

## Live prices: what they are, and their limits

- **Why a job that keeps running, not a timer.** GitHub's scheduler starts this repository's timed jobs late, by 1
  to 7 hours, and sometimes not at all. On December 14, 2026 the 15-minute live timer did not run once, the YouTube &
  news refresh set for 05:41 UTC ran at 10:59, and the nightly update set for 22:17 UTC usually starts about 23:30.
  Runs started by a `workflow_dispatch` event begin within seconds, so one run of `.github/workflows/live.yml`
  (`scripts/live_keeper.py`) loops for up to 5 h 45 min and starts its successor 2.5 minutes before its end, which takes over within
  seconds. If a run crashes, its last job (`again`) starts the next one (at most three times an hour). The timers remain only as a
  watchdog (a timed run that finds a live run working stops at once). The job keeps one of GitHub's free runners busy
  on weekdays, mostly waiting between refreshes.
- **When Yahoo refuses.** What it doesn't answer comes from Tencent in the same round, with checks and a rest for Yahoo: `docs/RUNS_BY_ITSELF.md`, "Two price sources".
- **What it fetches.** Every security's prices from Yahoo's spark endpoint, 20 securities per request (about 30
  requests per market, up to 4 at the same time and one started every 0.6 seconds, with an honest User-Agent; after a round with refusals
  one request goes first, and the others only when it is answered): 1-minute prices in the regular session, turned into
  5-minute bars; 5-minute prices in the US pre-market (04:00-09:30 New York time) and after hours (16:00-20:00),
  from the older v7 spark endpoint (the v8 one answers HTTP 400 when asked for extended hours, seen on December 14).
  The closing auction's print (16:00:00 New York time) ends the last regular bar, so it counts as the day's close.
  Every 5 minutes in regular trading, every 10 in the extended hours. (On December 23, 2026 it was every 2 and 4 minutes for three hours, until the source refused every request.) A run that has made 1,770 requests, as many as ever went well from one machine, asks every 10 minutes from then on. Hong Kong: 09:30-12:00 and 13:00-16:10
  (closing auction included), fetched until 16:35 because of the 15-minute delay.
- **Where it goes.** Small files on the branch `live` (`<market>/quotes.json`, `<market>/bars/<id>.json`,
  `<market>/news.json`, `<market>/grades.json`, `status.json`), read by the website straight from GitHub. GitHub keeps a copy of
  every file for up to 5 minutes, but a name nobody has asked for yet is read afresh. So each update also leaves a signpost,
  `next/<market>-<time the update was promised for>-<a to d>.json`, with the status and the exact version (commit) of the files, which
  is never out of date. An open page knows the promised time from the update before, asks for the signpost 18, 28, 45 and 75 seconds
  after it, and loads that version: in a simulation a new price was on the page 17 to 47 seconds after the update had started
  (the prices then took 8 seconds to read; since the evening of December 23 it is about 18, so 30 to 60 seconds). Without a
  signpost the page asks GitHub's counted interface (60 questions an hour) once or twice, and it still reads the plain files every 90 seconds.
- **What is worked out with it.** After every refresh `scripts/live_news.py` reads the newest official filings (SEC, HKEXnews) and
  `scripts/live_grades.js` works out the quick-trade score of every security again. A test run on GitHub on December 23, 2026 took about
  35 seconds per update: 551 of 560 Hong Kong securities got a new score each time. Nobody had traded the other 9 that day (the
  source's answer named last trades from December 21 back to July 2024): such a security is shown as "no trade yet today" and keeps the
  score of its last close.
- **When the source gives nothing.** A refresh without one fresh price is not an update: every security keeps its last good score and
  is marked "not updated: data unavailable", with the time of that score. The job asks again after 5 minutes, then after 10, 20 and at
  most 30, and returns to 5 minutes with the first good answer. "No trading today" is said only when no price of today has arrived an
  hour after the opening.
- **What the pages show.** Each market's state (open, lunch break, pre-market, after hours, closed, with the next
  opening time in the exchange's and the reader's time zone); the stock page's live line (live price, pre-market,
  after hours, or a provisional close); today's 5-minute bars on the chart, with US pre-market and after-hours bars
  drawn faded; a provisional daily bar built from the regular session only; live prices in the rankings and the
  Quick trades list.
- **Delays and limits.** Hong Kong prices are at least 15 minutes old (exchange rule for free data). US prices are practically
  real-time when they are read (in the US session of December 23, 2026 the last trade was 6 seconds old at the median, 69 seconds at the 90th percentile)
  and normally at most about 6 minutes older on an open page just before the next update (11 when the job asks every 10 minutes). Live bars are built from 1-minute (or, in extended hours, 5-minute) prices, so their high and low can be
  slightly narrower than the true trading range, and they have no volume until the full update replaces them.
  Holidays and half days until 2045 are in `site/calendar.js` (until 2027 both exchanges' own calendars, after that
  worked out from their fixed rules by `scripts/make_calendar.js`, which gives every official day of 2022-2027 too; on a half day the volume is
  compared with a normal day up to the same time, and a company paper published after the early close counts as news after the close).
  "Today's first price" is the price at the end of the first minute with a trade in the regular session, never a pre-market price.
- **News feeds.** Every 10 minutes the same job reads two public news feeds, about analysts' actions and bad company news, on the side, so prices never wait
  for them. The result is `headlines.json` on the branch `live`; the rules are in `docs/QUICK_TRADE_GRADE.md` ("News points").
- **It keeps itself running.** One run lasts almost 6 hours and starts the next. If one crashes, its last step starts a new one (three times an hour at
  most), and a timer every 2 hours is a second safety net. GitHub switches timers off after 60 days without a change to the project, so
  the job switches them on again itself. When no fresh prices, closing data or news feeds come in for too long, the job opens an issue in
  the GitHub project ("The website gets no fresh data"), which GitHub sends to the owner by e-mail if their settings allow it, and closes it when data is back.
- **Everything else after each close.** The other ratings and forecasts are not recalculated from live prices (their models are
  tested on closing prices). For them the live job starts the full update right after each market closes: 16:40 HKT
  for Hong Kong and 16:25 New York time for the US (12:40 and 13:25 on half days), in two steps. First prices, scores, tables and charts, from the
  company data already saved: ready about an hour after the close. Then the market's company data again (accounts,
  filings, results; on December 15 this took 99 minutes for Hong Kong's 941 securities, paced for Yahoo), queued
  behind the first step, which refreshes everything once more. The full update downloads prices again whenever its
  saved copy predates the market's latest close
  (before December 14 it reused copies up to 18 hours old, which is why the update of December 14 08:51 UTC still
  showed Friday's Hong Kong closes). Yahoo fills a Hong Kong share's daily bar hours after the close: on December 14
  at 18:30 UTC the day's row was still empty while the quote had the 16:08 HKT close. The update then builds the
  day's bar from the quote (close, day high and low, volume) and the day's 5-minute bars (open), and a saved copy
  that lacks the latest trading day is asked for again. The old 22:17 UTC timer remains as a backup and is skipped when an update was
  started in the last 5 hours.

## Measured after the first run (December 14, 2026, prices of December 11)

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
- **Live record:** the first archived day is December 11, 2026; from the next nightly run on, every day's scores are
  checked against what happened over the next 1, 3 and 5 trading days and shown on the Quick trades page.
- **Live prices:** tested on GitHub: 550 of 560 Hong Kong and 584 of 584 US securities refreshed in about 35 seconds
  per market (the 10 missing are small Hong Kong shares Yahoo has no intraday prices for).
