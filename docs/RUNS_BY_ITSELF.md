# What runs by itself, and what does not

The website needs no AI, no chat and no computer of yours. The programs run on GitHub's free machines, and your browser only shows
the result. You can close the page at any time; the next time you open it, the newest numbers are there. (Checked on 23 December 2026.)

## What happens without anybody

| When (trading days) | What | Where in the code |
|---|---|---|
| Every 5 minutes while the US or Hong Kong trades; every 10 minutes in the US pre-market and after hours | New prices for all 584 US and 560 Hong Kong securities, then the quick-trade score, label, target prices, stop-loss and today's score history | `scripts/live_keeper.py`, `live_prices.py`, `live_grades.js` |
| With each of these updates | The newest official company papers (SEC, HKEXnews) | `scripts/live_news.py` |
| Every 10 minutes | Analysts' actions and bad company news, judged by fixed rules | `engine/headlines.py`, `scripts/news_rules.js` |
| 12:00 to 13:00 in Hong Kong, and 12:00 in New York | A fixed snapshot of the scores ("at lunch", "at noon") | `scripts/live_grades.js` |
| 16:40 Hong Kong time and 16:25 New York time | The full update: closing prices, all models, charts, then that market's company accounts and papers | `.github/workflows/nightly.yml` |
| Three times a day, weekends too | News feeds and YouTube channels (titles and descriptions) | `.github/workflows/news.yml` |

An open page looks for a new update by itself and shows it, usually within a minute. A closed page misses nothing: the work is done on GitHub.

## Where the data comes from, and how late it is

| Data | Source | Delay |
|---|---|---|
| US prices | Yahoo Finance (free, no key) | practically none: the last trade was 6 seconds old at the median when read (US session of 23 December 2026), plus up to 5 minutes until the next update and about 30 to 60 seconds to reach the page |
| Hong Kong prices | Yahoo Finance (free, no key) | at least 15 minutes, by the exchange's rule for free data |
| Company papers | SEC EDGAR, HKEXnews | minutes |
| Analysts' actions, bad company news (US) | feeds of Defense World and Investing.com | minutes to hours: whenever they write about it |
| Accounts, dividends, results dates | SEC, Yahoo Finance, HKEXnews | once a day |

When a source gives nothing, the page keeps the last good number, says "data unavailable" and shows the time of that number. It never fills a gap with a guess.

## What the programs do when something breaks

- A run that crashes starts the next one itself, at most three times an hour. A timer every 2 hours is a second safety net (GitHub starts timers late, sometimes by hours).
- GitHub switches timers off after 60 days without a change to a project. The live job switches them on again at every start.
- When no fresh prices, closing data or analysts' news come in for too long, the job opens an issue called "The website gets no fresh data" in this project. GitHub
  e-mails it to the owner if their notification settings allow it. The job closes it when the data is back.
- The packages the programs use are pinned to fixed versions, so a new version of someone else's program can't change a number overnight.

This was written after a real failure: on 23 December 2026 the live job stopped at 11:51 UTC because a program part was missing on GitHub's machine, and
prices stood still until 13:57 UTC. That fault is repaired; the restart and the alarm were added the same day. They were tested with simulated
failures, not yet by a real one.

A second one the same day: for two hours the job asked for prices every 2 minutes (about 1,950 requests), and from 17:08 UTC Yahoo refused every request (HTTP 429, "too many
requests"). The website said "data unavailable" and kept the time of the last good prices, 17:06 UTC. At 17:28 UTC the author stopped that run and started a new one by hand,
with the rhythm of 5 and 10 minutes again; it got all prices at 17:29. Left alone, a refused run keeps asking (at most every 30 minutes) until its time is over, up to 5 h 45 min. The faster rhythm is the likely cause; that is not proven.

## What does not run by itself

These parts keep working, but slowly get older until a person changes them:

| Part | How it ages | How serious |
|---|---|---|
| The test results behind "odds" and the label rules (`scripts/quick_stats.json`, `scripts/quick_midday.json`) | They contain prices until 22 December 2026. The page says so. Markets change; a yearly re-run is sensible. | Medium: the scores still work, but the odds describe an older market |
| Fees and taxes (`site/fees.js`) | New rates must be typed in. You can type your own broker's fees on the page. | Small |
| The key words that judge news | New ways of writing are missed | Small to medium |
| List of US funds, YouTube channels, news feeds | New funds are not added; a feed can close | Small |
| Holidays | Known until 2045; a new or moved holiday is not. An unplanned closing (a typhoon) is noticed because no price arrives. | Small |
| Yahoo Finance's free data | Not an official service: it can change or stop without notice. Then prices stop, the page says so, and the alarm opens. | **The biggest risk** |
| GitHub's free machines and pages | Free for public projects today; that could change | Small to medium |

If a source changes its format, someone has to repair the program. No free website can promise otherwise. A paid data source with a contract would make the
prices safer; the program would need a small change to use one.

## Accuracy

Self-running does not mean always right. The scores are estimates from past prices and fixed rules: of the trades they would have called "Buy" in the US in 2020-2026,
56% made money after costs. The limits, and what is lost without an AI reading the news, are in `docs/QUICK_TRADE_GRADE.md`.
