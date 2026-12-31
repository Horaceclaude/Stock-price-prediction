# What runs by itself, and what does not

The website needs no AI, no chat and no computer of yours. The programs run on GitHub's free machines, and your browser only shows
the result. You can close the page at any time; the next time you open it, the newest numbers are there. (Checked on December 23, 2026.)

## What happens without anybody

| When (trading days) | What | Where in the code |
|---|---|---|
| Every 5 minutes while the US or Hong Kong trades; every 10 minutes in the US pre-market and after hours | New prices for all 584 US and 560 Hong Kong securities, then the quick-trade score, label, target prices, stop-loss and today's score history | `scripts/live_keeper.py`, `live_prices.py`, `live_grades.js` |
| With each of these updates | The newest official company papers (SEC, HKEXnews) | `scripts/live_news.py` |
| With each update of the scores | A second program works out every number again and takes a name with a wrong one out | `scripts/check_quick.py` |
| With each full update | Closing prices of a second source, the numbers of the predicted next close, and yesterday's forecasts compared with the real closes | `scripts/second_prices.py`, `scripts/tomorrow.js` |
| Every 10 minutes | Analysts' actions and bad company news, judged by fixed rules | `engine/headlines.py`, `scripts/news_rules.js` |
| 12:00 to 13:00 in Hong Kong, and 12:00 in New York | A fixed snapshot of the scores ("at lunch", "at noon") | `scripts/live_grades.js` |
| 16:40 Hong Kong time and 16:25 New York time; on half days 12:40 and 13:25 | The full update: closing prices, all models, charts, then that market's company accounts and papers | `.github/workflows/nightly.yml` |
| Three times a day, weekends too | News feeds and YouTube channels (titles and descriptions) | `.github/workflows/news.yml` |

On a half day in Hong Kong the full update starts at 12:40 with the closing prices. The exchange's own daily file comes out late in the evening, so
the next full update (the one after the US close) adds what Yahoo does not have: volume, high and low. Until then the page says "not reported yet".

An open page looks for a new update by itself and shows it, usually within a minute. A closed page misses nothing: the work is done on GitHub.

## How long the work takes (measured)

| Work | Time | When measured |
|---|---|---|
| One round of live prices and scores | 22 seconds from start to publishing (18 s prices, 1.3 s scores) | US session, December 23, 2026, every round from 20:25 to 21:05 UTC |
| Full update after the US close | 43 min 49 s from start to the new website. Before the changes of December 23: 53 minutes. The slowest parts wait for the price source on purpose (a pause between requests): closing prices 15 min 28 s, charts' bars 11 min 47 s | December 23, 2026, 21:25:03 to 22:08:52 UTC |
| The company-data update after it | 16 min 55 s | December 23, 2026, 22:09:01 to 22:25:56 UTC |

The live job of that night ran from 20:20 to 02:05 UTC with no refusal by the price source and started its successor by itself. From 21:20 UTC its machine
could not reach the SEC, Defense World and Investing.com (requests timed out; prices were not affected). The machine of the next run could. While that lasted, each
after-hours round took 66 to 94 seconds, because the scores waited for the SEC's answer.

## Where the data comes from, and how late it is

| Data | Source | Delay |
|---|---|---|
| US prices | Yahoo Finance (free, no key) | practically none: the last trade was 6 seconds old at the median when read (US session of December 23, 2026), plus up to 5 minutes until the next update and about 30 to 60 seconds to reach the page |
| Hong Kong prices | Yahoo Finance (free, no key) | at least 15 minutes, by the exchange's rule for free data |
| Prices that Yahoo refuses or leaves out, in regular trading | Tencent's public quote address (free, no key) | US: the last trade was 21 seconds old at the median, 103 at most (all 584 US securities, December 23, 2026). Hong Kong: about 15 minutes late, like Yahoo (December 24, 2026, 10:11 Hong Kong time: newest trades 929 seconds old at the median; all 561 names asked for were answered; the price differed from Yahoo's, read a minute earlier, by 0.08% at the median and 2.3% at most) |
| Company papers | SEC EDGAR, HKEXnews | minutes |
| Analysts' actions, bad company news (US) | feeds of Defense World and Investing.com | minutes to hours: whenever they write about it |
| Accounts, dividends, results dates | SEC, Yahoo Finance, HKEXnews | once a day |

When a source gives nothing, the page keeps the last good number, says "data unavailable" and shows the time of that number. It never fills a gap with a guess.

## Two price sources: how the switch works

1. Yahoo Finance is asked first. A request that gets no answer is repeated after 5 seconds and once more after 15. After a refusal (HTTP 429 or 403) nothing more is sent to
   Yahoo in that round, because more questions make a refusal last longer.
   A web page, HTTP 999 or an answer of another form counts as "no answer"; after three such lists in a row the source gets the same rest as after a refusal.
2. Whatever is missing or looks wrong is asked from Tencent in the same round: up to 60 securities per request, one request a second, about 10 for a market.
3. Every price is checked before it is used, from both sources by the same rule:
   - Never used: another currency than ours (where the source names it), a trade time more than 2 minutes in the future, a trade older than the one the page has; from Tencent also a price
     that is not from today.
   - Doubtful: more than 20% away from the last price we believed (for the first one of a day: from the last close), or a previous close more than 10% away from ours.
   - A doubtful price counts at once when the other source says the same within 10%, whatever the size, so a real crash or a share split waits for nothing. When the other source says something
     that fits ours, that price is used instead.
   - When the other source is silent, a doubtful price counts after a second reading with a newer trade, and only up to five times or a fifth of our price. A slip of the unit (100 times too
     much, HKD for USD = 7.8 times) lies beyond that: it waits for the other source or for the next closing price, however often it is repeated. A real move beyond five times with one source
     only therefore comes in late (4 such days in 1.35 million days of this site's price files).
   - What is refused leaves the last good price with its own time. The job's log counts it (`odd`) and names some examples (`odd_names`).
   The day's change is always worked out against the previous close the page already had, unless a split has changed it.
4. After a refusal Yahoo rests for 15 minutes, then 30, then 60. Then one request goes first. Two good rounds (at least 90% answered), and Yahoo does everything again.
5. When neither answers, the last good price stays. After 20 trading minutes without a reading the page calls it "last good price" and gives its time, with the day when it is not from today.
   This stays so in the lunch break and after the close: a price read before the end of the session is never called the closing price. An open page judges this again once a minute by its own
   clock, also when nothing new comes in. A live price of 10 minutes or more shows its age. Nothing is guessed.
6. "No trading today" is said only when a source has answered for most securities and none of their last trades is from today. When nothing answers, nobody knows, and the alarm opens.

Every price row says where its price came from (field 10 in `quotes.json`; the page shows the name). The backup works only in regular trading and for 35 minutes after the
close; before the opening and in the evening only Yahoo is asked, and the last price stays when it refuses.

Tencent's address is public, but it is not an official service and no terms for this use were found. It can end any day; then the site is back to one source. Both could also fail at the
same time. `diagnose.yml` with `what: backup` tests the backup by hand and changes nothing. The code: `scripts/live_backup.py`; the tests: `tests/test_live_backup.py`.

## What the programs do when something breaks

- A run that crashes starts the next one itself, at most three times an hour. A timer every 2 hours is a second safety net (GitHub starts timers late, sometimes by hours).
- GitHub switches timers off after 60 days without a change to a project. The live job switches them on again at every start.
- When for an hour of trading no fresh prices come in, no scores can be worked out or nothing can be saved, or when closing data or analysts' news are missing for too long, the job opens an
  issue called "The website gets no fresh data" in this project. GitHub e-mails it to the owner if their notification settings allow it. The job closes it when the data is back.
- A second, small check runs apart from the live job (`.github/workflows/check.yml`, `scripts/check_site.py`): four times on weekdays, once a day at the weekend, some seconds each. It sees what
  the live job can't see: that the live job doesn't run or save (no update for 150 minutes of trading), that the published website lacks the closing prices of a day that ended more than 20 hours
  ago or can't be read, that the news update has not worked for 36 hours, or that a new design could not be published. It counts in trading time, with the calendar of `site/calendar.js`, so
  weekends, holidays, half days and late starts are no alarm. It writes into the same issue, and the issue closes when both checks find nothing.
- The packages the programs use are pinned to fixed versions, so a new version of someone else's program can't change a number overnight.

This was written after a real failure: on December 23, 2026 the live job stopped at 11:51 UTC because a program part was missing on GitHub's machine, and
prices stood still until 13:57 UTC. That fault is repaired; the restart and the alarm were added the same day. They were tested with simulated
failures, not yet by a real one. The checks of December 24, 2026 (wrong prices, both sources silent, updates that can't be saved, the check from outside) were tested in the same way.

A second one the same day: for two hours the job asked for prices every 2 minutes (about 1,950 requests), and from 17:08 UTC Yahoo refused every request (HTTP 429, "too many
requests"). The website said "data unavailable" and kept the time of the last good prices, 17:06 UTC. At 17:28 UTC the author stopped that run and started a new one by hand,
with the rhythm of 5 and 10 minutes again; it got all prices at 17:29. Left alone, a refused run keeps asking (at most every 30 minutes) until its time is over, up to 5 h 45 min. The faster rhythm is the likely cause; that is not proven.

## What does not run by itself

These parts keep working, but slowly get older until a person changes them:

| Part | How it ages | How serious |
|---|---|---|
| The test results behind "odds" and the label rules (`scripts/quick_stats.json`, `scripts/quick_midday.json`) | They contain prices until December 22, 2026. The page says so. Markets change; a yearly re-run is sensible. | Medium: the scores still work, but the odds describe an older market |
| Fees and taxes (`site/fees.js`) | New rates must be typed in. You can type your own broker's fees on the page. | Small |
| The key words that judge news | New ways of writing are missed | Small to medium |
| List of US funds, YouTube channels, news feeds | New funds are not added; a feed can close | Small |
| Holidays | Known until 2045; a new or moved holiday is not. An unplanned closing (a typhoon) is noticed because the sources answer and nobody has traded. | Small |
| Yahoo Finance's and Tencent's free data | Neither is an official service: each can change or stop without notice. If Yahoo stops, Tencent gives prices in regular trading, but charts, dividends and accounts still come from Yahoo. If both stop, prices stop, the page says so, and the alarm opens. | **The biggest risk** |
| GitHub's free machines and pages | Free for public projects today; that could change | Small to medium |

If a source changes its format, someone has to repair the program. No free website can promise otherwise. A paid data source with a contract would make the
prices safer; the program would need a small change to use one.

## Accuracy

Self-running does not mean always right. The scores are estimates from past prices and fixed rules: of the US trades with 70 points or more in 2020-2026,
56% made money after costs: 64% of the year's losers bought in the last 5 trading days of a year (called "Buy" from December 24 to 30, 2026; no longer, because counted year by year that proof is not good enough), 50% of all others. The limits, and what is lost without an AI reading the news, are in `docs/QUICK_TRADE_GRADE.md`.

## The archive of the whole Hong Kong market

Each full update saves the exchange's daily file (HKEX, "Daily Quotations", main board) that it has read anyway, so nothing more is downloaded:
`store/hk_market/YYYY-MM.csv.gz` in the branch `data`, one line per security and day (date, code, name, currency, previous close, open, high, low,
close, volume, turnover, suspended). An empty field means that the exchange gave no number. Days are only added, so the files of past months stay as
they are. Not in it: GEM shares (the exchange has a separate file for them), warrants and the 5-digit yuan counters.

- Size: about 78 KB a day, 1.6 MB a month, 19 MB a year (measured on Dec 18, 21 and 22, 2026, with about 3,500 securities a day).
- Days read before Dec 24, 2026 have no name and no turnover.
- `scripts/hk_market_log.py` writes it. If it fails, the update goes on without it, and the next one adds the missing days that are still in the cache.

## Which names are on the site

Every full update takes the 500 largest stocks of each market by company value, all funds of the US list and the 60 most traded Hong Kong funds. Since December 30, 2026 a name
that is on the site counts with 1.25 times its value, so it leaves only when it is clearly smaller than the last one that stays, and a name that said Buy (quick trade) within the last
20 trading days stays in any case, on top of the others. Before that, Fiserv lost its page, with its stop, on the evening after a fall of 4%. The log of each run lists the names that
came and went (`on_site` and `pick` in `engine/pipeline/collect.py`).
