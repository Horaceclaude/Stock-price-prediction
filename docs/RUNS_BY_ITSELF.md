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

## How long the work takes (measured)

| Work | Time | When measured |
|---|---|---|
| One round of live prices and scores | 22 seconds from start to publishing (18 s prices, 1.3 s scores) | US session, 23 December 2026, every round from 20:25 to 21:05 UTC |
| Full update after the US close | 43 min 49 s from start to the new website. Before the changes of 23 December: 53 minutes. The slowest parts wait for the price source on purpose (a pause between requests): closing prices 15 min 28 s, charts' bars 11 min 47 s | 23 December 2026, 21:25:03 to 22:08:52 UTC |
| The company-data update after it | 16 min 55 s | 23 December 2026, 22:09:01 to 22:25:56 UTC |

The live job of that night ran from 20:20 to 02:05 UTC with no refusal by the price source and started its successor by itself. From 21:20 UTC its machine
could not reach the SEC, Defense World and Investing.com (requests timed out; prices were not affected). The machine of the next run could. While that lasted, each
after-hours round took 66 to 94 seconds, because the scores waited for the SEC's answer.

## Where the data comes from, and how late it is

| Data | Source | Delay |
|---|---|---|
| US prices | Yahoo Finance (free, no key) | practically none: the last trade was 6 seconds old at the median when read (US session of 23 December 2026), plus up to 5 minutes until the next update and about 30 to 60 seconds to reach the page |
| Hong Kong prices | Yahoo Finance (free, no key) | at least 15 minutes, by the exchange's rule for free data |
| Prices that Yahoo refuses or leaves out, in regular trading | Tencent's public quote address (free, no key) | US: the last trade was 21 seconds old at the median, 103 at most (all 584 US securities, 23 December 2026). Hong Kong: about 15 minutes late, like Yahoo (24 December 2026, 10:11 Hong Kong time: newest trades 929 seconds old at the median; all 561 names asked for were answered; the price differed from Yahoo's, read a minute earlier, by 0.08% at the median and 2.3% at most) |
| Company papers | SEC EDGAR, HKEXnews | minutes |
| Analysts' actions, bad company news (US) | feeds of Defense World and Investing.com | minutes to hours: whenever they write about it |
| Accounts, dividends, results dates | SEC, Yahoo Finance, HKEXnews | once a day |

When a source gives nothing, the page keeps the last good number, says "data unavailable" and shows the time of that number. It never fills a gap with a guess.

## Two price sources: how the switch works

1. Yahoo Finance is asked first. A request that gets no answer is repeated after 5 seconds and once more after 15. After a refusal (HTTP 429 or 403) nothing more is sent to
   Yahoo in that round, because more questions make a refusal last longer.
2. Whatever is missing is asked from Tencent in the same round: up to 60 securities per request, one request a second, about 10 for a market.
3. A Tencent price is checked before it is used: traded today, not older than the price the page has, its previous close within 10% of ours, and a jump of more than 20% only after a second reading
   confirms it. The day's change is always worked out against the previous close the page already had.
4. After a refusal Yahoo rests for 15 minutes, then 30, then 60. Then one request goes first. Two good rounds (at least 90% answered), and Yahoo does everything again.
5. When neither answers, the last good price stays. After 20 trading minutes without a reading the page calls it "last good price" and gives its time. Nothing is guessed.

Every price row says where its price came from (field 10 in `quotes.json`; the page shows the name). The backup works only in regular trading and for 35 minutes after the
close; before the opening and in the evening only Yahoo is asked, and the last price stays when it refuses.

Tencent's address is public, but it is not an official service and no terms for this use were found. It can end any day; then the site is back to one source. Both could also fail at the
same time. `diagnose.yml` with `what: backup` tests the backup by hand and changes nothing. The code: `scripts/live_backup.py`; the tests: `tests/test_live_backup.py`.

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
| Yahoo Finance's and Tencent's free data | Neither is an official service: each can change or stop without notice. If Yahoo stops, Tencent gives prices in regular trading, but charts, dividends and accounts still come from Yahoo. If both stop, prices stop, the page says so, and the alarm opens. | **The biggest risk** |
| GitHub's free machines and pages | Free for public projects today; that could change | Small to medium |

If a source changes its format, someone has to repair the program. No free website can promise otherwise. A paid data source with a contract would make the
prices safer; the program would need a small change to use one.

## Accuracy

Self-running does not mean always right. The scores are estimates from past prices and fixed rules: of the trades they would have called "Buy" in the US in 2020-2026,
56% made money after costs. The limits, and what is lost without an AI reading the news, are in `docs/QUICK_TRADE_GRADE.md`.
