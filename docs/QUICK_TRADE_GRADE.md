# The quick-trade score (rebuilt December 22, 2026, corrected and working during the day since December 23)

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

Every part only adds points. The most possible is 30 + 20 + 20 + 10 + 20 = **100** (since January 1, 2027; before: 30 + 20 + 25 + 10 + 15, see "Sudden drops and rises").

| Part | Points | What goes in |
|---|---|---|
| Is now a good moment? | 0 to 30 | 10 is an ordinary day. **Dip:** up to +20 for a very low RSI(2) (none at 20, all at 5) times strength (none when the stock is stronger than 50% of its market, all at 90%), only in an uptrend. **Low price:** up to +5 for how low it is; the larger of the two counts. **Just ran up:** up to -10 for a 5-day rise above 5% (all at 15%) or an RSI(14) above 70 (all at 85) with a 20-day rise of at least 2%. **Breakout:** at least 15 to 20. **Good results in Hong Kong:** at least 28. **The year's losers in the US** (down 20% or more over 250 trading days at the last full close; the price during the day doesn't move a stock in or out of the group) with 4 or fewer trading days left in the year: at least 30, fading to 10 when the price has just run up (measured the same way: a 5-day rise from 5% to 15%, or an RSI(14) from 70 to 85) |
| Is it one of the strong ones? | 0 to 20 | 14 x the share of its market's stocks with a lower 12-month return (the last month left out), +3 above its 200-day average, +3 when the 50-day average is above the 200-day average |
| How likely and how big is a gain? | 0 to 20 | chance that the trade ends with a gain after costs (10: none at 44%, all at 56%), average result after costs (10: none at -0.3%, all at +0.4%) |
| News | 0 to 10 | 5 is neutral; see "News points" |
| How safe is it if things go wrong? | 0 to 20 | chance of a sudden drop, a day that closes 3% or more lower, within 5 trading days (12: none at 40%, all at 5%), support below the price (2), no results due within the week (3), turnover (3: none at US$200,000 a day, all at US$5 million) |

**Why RSI needs a real rise.** RSI compares rises with falls, not with the price. A money-market fund that creeps up 0.3% a month, or a share that moved once, has an RSI near 100 without having run away. At the closes of
December 28 (US) and 29, 2026 (Hong Kong) the old rule took 5 to 10 points from nine names for that (the funds 3053, 3137, 3152, 3472 and BIL, the shares 4333, 4335, 4336 and INSM). They got them back; all of them were Avoid and
still are, and no other score changed. In the past prices (2017 to 2026, 3.05 million stock-days) the new rule changes 274 stock-days, and none of them crosses 60 or 70. Without a single rise or fall there is no RSI at all (0 ÷ 0), and nothing is said about it.

`score = moment + strength + odds + news + safety`, each part with two decimals, then rounded to a whole number (a half goes up: 46.50 becomes 47).

**The label comes only from the score:** Buy 65-100, Watch 60-64, Avoid 0-59 (until December 31, 2026 the line for a Buy was 70). **Each kind of moment must earn the word Buy**: US stocks have, since
December 31, 2026, with a rule of their own for selling (see "The US Buy" below). Funds, Hong Kong stocks and the US year's losers in the last trading days of a year have not; their scores stop at 64.
**Watch** is used in every market. Where trades of 60 to 64 points made no money after costs in those years, the page says **"not proven"** once: in the
table "Past results" above the list and on each stock's page. The number is the average of a whole market, so it never stands in a stock's row (the owner's choice of December 28, 2026). There, Watch means one of the better scores of its market, not an expected profit. (From December 24 to 28, 2026 such scores said
"No tested gain after costs" instead of Watch; the owner chose Watch again on December 28.) The rule reads the tables
below by itself (`unearned`, `whyNot` and `warning` in `site/quickgrade.js`), so the word Buy and the note come or go when the test is repeated. A higher score can never carry a worse label
(the build stops if it would). "Avoid" means *no quick trade now*; it says nothing about keeping a stock for years. The page also
shows the place in its market (for example "US no. 1 of 584"), as most ranking sites do; the place is not part of the label.

**Limits on the score:**

- **59 at most (so Avoid)** when a sudden drop is too likely: its chance within 5 trading days is above 40% or unknown, or the name dropped suddenly on 4 or more of its last 20 trading days (since January 1, 2027).

- **69 at most (so no Buy)** when one of these is true: the average result after costs is zero or less; less than 95% confidence
  that it is above zero (at the turn of the year the lower of two confidences counts: with that week's average and with an ordinary
  week's; until December 24, 2026 it was the higher one); the whole market is falling (index down 3% or more in 5 days); results are due within the week, **the date of the next
  results is not known**, or results came out after the last price; the fall came with results; official bad news, new shares or a
  takeover offer; the official
  news could not be read; the share goes ex-dividend on the next trading day and the amount is not announced yet; **this kind of
  moment has not earned the label**: trades of 70 or more points of the same kind (the year's losers around New Year, or all other
  moments) must have made money after costs, and reliably (t of 2 or more), in both tests below, and must also pass the strict count, in which every year is one
  case. No kind of moment passes for now, so there is no Buy label in either market.
- **59 at most (so Avoid)** when the key-word rules found bad news about the company (such as an investigation, a recall or a
  break-in) in the last 5 trading days **and** the price confirms it (rule 3 under "News points"). The history tests contain no news
  articles, so this limit is a judgment, not a measured rule.
- **49 at most (so Avoid)** when it can't be traded sensibly: old price, turnover under US$200,000 a day, a typical day's move
  above 10% or below 0.1% of the price, a leveraged or inverse fund, or a price pinned to a takeover offer (typical day under 1%).

### How "how low is it" is counted

Five measures give 0 to 30 low-price points; the score uses a sixth of them, so at most 5 points of "a good moment".

| Measure | Points | None at | All at |
|---|---|---|---|
| Fall in 5 trading days | 0 to 10 | 0% | -10% |
| Fall in 20 trading days | 0 to 5 | 0% | -20% |
| Price below its 20-day average | 0 to 5 | 0% | -10% |
| RSI(14) | 0 to 5 | 50 | 25 |
| Distance to the support below, in typical days (ATR) | 0 to 5 | 3 | 1 |

Between "none" and "all" the points grow in a straight line. Example: a stock that fell 5% in 5 days (5.0 points) and 8% in 20 days
(2.0), stands 4% below its 20-day average (2.0), has an RSI of 40 (2.0) and support 2 typical days below (2.5) has 13.5 of 30, which
adds 5 x 13.5 / 30 = 2.25 points to the ordinary day's 10. If the "dip" points are higher than that, they count instead.

### Why the older version was replaced

The version of the morning of December 22 gave 30 points for a low price, 50 for the expected rise, 20 for news, and took off up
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

**The average result** is built in steps, each shown on the card. It follows a rule of thumb of portfolio managers (Richard
Grinold, "Alpha Is Volatility Times IC Times Score", Journal of Portfolio Management 20(4), 1994, 9-16: expected extra return = volatility x skill
x signal): the same sign is worth more in a jumpy stock than in a calm one.

1. *The market's usual next 5 days*, by the index's own last 5 days and the time of the year (S&P 500 since 1970, Hang Seng
   since 1986). In % (standard error in points):

   | | normal | after -3% | after -5% | last 10 trading days of the year |
   |---|---|---|---|---|
   | US | +0.13% (0.03) | +0.36% (0.15) | +0.30% (0.69) | +0.27% (0.22) |
   | Hong Kong | +0.04% (0.07) | +0.03% (0.20) | +0.60% (0.37) | +0.84% (0.31) |

2. *What each sign added or took away*, measured against equally jumpy stocks on the same day, in hundredths of a typical day's move
   (already shrunk; t of the measured effect in brackets). For a stock that moves 3% on a typical day, +4 means +0.12%.
   US: the year's losers at the year's end +22.57 (3.0), fading to nothing as the price runs up; fall with new shares or bad official news -6.14 (-2.8); short dip in a strong stock +4.04 (2.5); breakout +3.09 (1.3); fall on results -2.24 (-1.7); just ran up -1.98 (-2.1); near its 250-day high in an uptrend -1.61 (-1.9); weak short-term model rank -1.12 (-1.2); fall of 10% on its own -0.55 (-0.8); weakest 10% -0.19 (-0.6); good results +0.07 (0.4); slow slide +0.03 (0.3); strongest 10% +0.03 (0.3).
   Hong Kong: good results +9.10 (5.9); fall with new shares or bad official news -8.95 (-2.7); short dip in a strong stock +3.46 (2.8); slow slide +3.23 (3.0); strongest 10% +2.46 (2.6); just ran up -2.35 (-2.7); high short-term model rank +2.06 (3.4); fall on results -1.83 (-1.4); near its 250-day high in an uptrend +1.70 (1.6); weakest 10% -1.36 (-2.1); breakout +1.07 (0.8); fall of 10% on its own -0.48 (-0.9); weak short-term model rank -0.27 (-0.9).
3. *What using a stop costs on average*: US -0.05%, Hong Kong -0.10% (and -0.05% because the average Hong Kong stock lags its index).
4. *A limit for calm stocks*: the average is never taken to be more than 0.6 of a typical day's move. Without it, very calm
   shares and funds were credited with the whole market's year-end gain, which they never made.
5. *Your costs*: spread, fees and stamp duty. You can change them on the page and the score follows.

Every measured effect is shrunk by its own uncertainty (`effect x t^2 / (1 + t^2)`), so a shaky effect counts for little; its standard
error is **not** shrunk with it. The chances of the endings are then tilted so that their average equals the average result.
*Confidence* is the chance that the true average is above zero, given the standard error (index, trade and all signs together).

## News points

Since December 24, 2026 the news points come from **one formula** (`site/newsmath.js`), without any AI. The same headlines, word lists, prices and
official papers always give the same points; `tests/test_news_math.py` works every step out a second time in another language and compares.

```
news points = 5 + 4·Ts·m + 2·A + 1·G + 1·K − 1·E − 4·B − 2·R + 1·M        (never below 0 or above 10)
```

| Letter | Formula | What it catches | What it misses |
|---|---|---|---|
| V | stories of the last 24 hours ÷ (stories of the last 30 days ÷ 30) | how loud it is around a name | whether the news is good; a busy results season is loud too |
| m | 0.5 + V ÷ 4, from 0.5 to 1; 0.75 while V isn't known | fresh news counts more | |
| T | (P − N) ÷ (P + N), 0 without any; P, N = phrases of the good and the bad list in the headlines | which way the words point | sarcasm, context, what was already expected; many headlines only repeat the price move |
| Ts | (P − N) ÷ (P + N + 2) | T, but one single word doesn't count like twenty | |
| A | (U − D) ÷ (U + D + 1); U, D = analysts' upgrades and downgrades | a change of opinion | why; Hong Kong has very few in free sources |
| G | the same for price targets raised and cut by at least 5% | smaller changes of opinion | |
| K | +1 or −1 when the price confirms the headlines: on the trading day before, of or after one of them it did at least 3%, and at least 1.5 times its usual day's move, better (or worse) than its market | news that moved the price | news the price hasn't reacted to yet |
| E | 1 when results or a report the law requires are due within 5 trading days | a jump is likely | in which direction |
| B | 1 for a bad official paper or new shares while the price is low, or a danger found by key words that the price confirms | company-specific trouble | how bad it is |
| R | 1 when the price fell with its results | | |
| M | 1 when the whole market fell 3% or more in 5 days and the price is low | a fall that isn't about the company | |

What goes in:

- **Headlines** (P, N): at most the 100 newest stories of the last 5 trading days whose headline is about the company, from newsrooms, the company itself and official bodies.
  Videos, stories that only mention it, and automatic or law-firm notices don't count. Bad news that `engine/headlines.py` finds in its two feeds is added. Only the part of a headline that
  names the company counts: "Nvidia falls as AMD jumps" is bad for one and good for the other. These count for nothing: a headline that denies something or
  says that a court turned a claim down ("denies layoffs", 謠言, 駁回), a sentence that ends with a question mark ("Can Boeing recover?"), and lines that a program writes and that only
  repeat a price (微軟2倍做多ETF收漲0.53%，成交額2102.8萬美元). Since Dec 24, 2026 a word also counts for nothing when the headline is the company's
  opinion on others (a bank's rating or survey: 滙豐調查), when the company is the one who acts ("sued by Ford", 遭匯豐提出清盤呈請), when another share moves because of it ("Cerebras stock surges on Nvidia
  deal"), or when it refuses something itself. Checked by hand on 480 counted words, spread evenly over all phrases: right in 74% of the first 320 before these rules and 81% after; on 160 fresh ones, judged after the rules were
  fixed, 73% before and 76% after. Rare phrases are over-represented in these samples. About half of the clearly good or bad headlines contain no listed phrase and are missed. Several headlines about one story count once: they are one story when they share at least 3 words of 4 letters or more (in Chinese 4 pairs
  of characters; the company's name and very common words left out) and at least 40% of the shorter one. One phrase of the lists counts at most 3 times. The lists are in `site/news_words.json`, one phrase per line; anyone can read and the owner can edit them.
  How the headlines are collected: `docs/NEWS_AND_VIDEOS.md`.
- **Upgrades and downgrades** always say whether a target price was given (only what the headline or the article states, never a guess, and never converted from another currency)
  and what the share returned over the 20 trading days that end with the last close before the day of the action, dividends included. Neither changes the points.
- **V** counts only when at least 90% of the last 30 days have been read.
- **A results date** comes from the company, an article, or past dates. When none of them gives one, the law's last day is used: in the US 40 days after a quarter and 60 after a
  year (forms 10-Q and 10-K of large companies), in Hong Kong 2 months after a half-year and 3 months after a year. Only when the last known results came out before that period ended.
- **Official papers** are read every night and three times a day from the SEC (8-K, 6-K, offerings, late-filing notices) and HKEXnews (all announcements) for every company, and those of
  the day by the live job. Bad ones: insolvency, restated accounts, delisting, default, impairment, cyber attack, late accounts, an investigation of a director.

A danger found by key words (an investigation or lawsuit by an authority, a recall, a break-in, a refused approval, a failed study, a lowered forecast, an accounting problem, insolvency, a
boss leaving unexpectedly, a credit rating cut, a short-seller's report) that the price confirms also keeps the whole score at 59 at most.

**What is tested and what is judgment.** B, R and M were measured on prices and official papers since 2015. E is in the history test too. The weights of tone, analysts, targets and K are judgment:
there is no free archive of old headlines to test them on. So that they can be tested later, `scripts/news_log.py` writes down every number of the formula for every name once a day
(`store/news_log/` on the branch `data`) and never changes a line again. A first look makes sense after about a year (250 trading days).

Two overlaps to know about: many headlines only say that the price rose or fell, which other parts of the score see as well; and a results date costs 1 point here and up to 3 in the safety part.

A Hong Kong **profit warning** is shown but costs no points of its own. We checked 5,459 stock-days with a warning in the last 5 days since 2022: once the
price had reacted, the next 5 days were no worse than those of equally jumpy stocks (+0.21%, t 1.6). News that is **newer than the price** on
the page is another matter: the price has not reacted yet, so the page says so, and new results block a Buy.

A fall is called **industry-wide** when the middle one of at least 8 stocks of the same industry and market fell at least 2%, and at least half
as much as this share, over the same 5 days. No points: it explains the fall.

When a source can't be read, the page says "data unavailable" with the time of the last reading, and that part counts as neutral (0 points up or down).

**Before December 24, 2026** fixed rules took points off one by one: −3 for a downgrade no upgrade canceled, −2 for a target cut of 5% or more, −2 or −4 for bad news found by key words, 5 at most in all.
Good news earned nothing. **Before December 23, 2026** an AI's findings were kept in a list. Measured on the prices of December 22, 2026 with the stories of that day, the change from rules to the formula moved the news points of
231 of 1,144 names and the label of 7.

## Dividends

Prices are compared with past dividends added back, so an ex-dividend day does not look like a fall. For Hong Kong the site
reads the exchange's dividend forms: when a share goes ex-dividend on the next trading day, a buyer at the open does not get the
dividend and the price should open lower by about that much, so the target range and the stop are measured from the price
without it. Upcoming US ex-dividend dates are not read (the site has no official source for them); most US companies that pay do so every quarter, in smaller amounts.
The holidays and half days of both exchanges until 2045 are in `site/calendar.js` (until 2027 from HKEX circular CT/077/26 and the NYSE
Group's calendar, after that worked out from the exchanges' fixed rules by `scripts/make_calendar.js`).

## Sudden drops and rises (January 1, 2027)

Fiserv was a Buy at 64 points and fell. The owner asked for every sudden move of the past, its causes, both chances for every name, a better score and no names in quick trades that are likely to drop suddenly.
**Sudden** means: a day that closes 3% or more away from the close before. Code: `scripts/research/drops.py` (study), `scripts/sudden_moves.json` (result), `site/movepace.js` (formulas), `site/pacebox.js` (card and list).

**All sudden moves since 2016 and what stood behind them** (shares of the days; one cause per move, the first that fits):

| | US stocks: drops | US stocks: rises | Hong Kong stocks: drops |
|---|---|---|---|
| number (share of all days) | 116,821 (5.74%) | 123,788 (6.09%) | 118,636 (9.32%) |
| nothing special: a stock that always moves this much | 40.7% | 45.4% | 60.8% |
| the whole market moved | 17.8% | 12.0% | 13.9% |
| no cause found | 12.7% | 12.4% | 5.3% |
| its industry moved | 10.5% | 10.1% | 12.8% |
| results | 6.9% | 7.7% | 2.9% |

What foresees them (each year tested only with the years before it): how much the name moved in the last 5, 20, 60 and 250 days, its typical day, how much the whole market moved in the last 5, 20 and 250 days, results due within the week,
a market that fell 3% in 5 days. What added almost nothing: RSI, beta, turnover, past returns, distance from the 200-day average, the worst day, headlines, and decision trees in place of the equation.

**The equations.** `chance = 1 / (1 + e^-(b0 + b1 z1 + ... + b11 z11))`, one set of weights for a drop and one for a rise, for stocks and for funds. The expected size of a rising day and of a falling day: `e^(c0 + c1 z1 + ... + c11 z11)`.
Names with fewer than 200 prices in 250 days or 55 in 60 days get no number. Said and came true, 2018-2026: US stocks drop 22.6% / 24.1%, rise 25.4% / 25.5%; US funds 18.4% / 20.4%, 18.5% / 20.0%; Hong Kong stocks 35.9% / 37.0%, 38.1% / 38.0%;
Hong Kong funds 29.3% / 32.7%, 31.1% / 33.4%. So the chance of a drop was a little too low everywhere. Whether a name had more sudden rises than drops in the past says nothing about the next 5 days.

**The exam of the new score.** Plan and bar were committed before the older years were looked at (ideas F and F2 in `scripts/research/buys.py`); each run was looked at once:
[F](https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53149603969), [F2](https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53150936313). US, at most 6 a day:

| rule | years | trades | after costs (t) | gains | a sudden drop within 5 days of a Buy | 1 trade in 20 lost | passed |
|---|---|---|---|---|---|---|---|
| before (E) | 2000-2014 | 16,850 | +0.27% (3.9) | 64% | 37.8% | 8.8% or more | |
| new score (F) | 2000-2014 | 14,811 | +0.19% (3.4) | 65% | 21.9% | 6.6% or more | yes |
| **with "4 of the last 20 days" (F2, in use)** | **2000-2014** | 14,728 | **+0.19% (3.5)** | 65% | **21.5%** | 6.5% or more | **yes** |
| middle way (E without "4 of the last 20 days", not in use) | 2000-2014 | 15,755 | +0.21% (3.2) | 64% | 31.9% | 8.1% or more | yes |
| before (E), full score | 2018-2026 | 8,689 | +0.30% (2.9) | 65% | 33.0% | 7.9% or more | |
| middle way, full score | 2018-2026 | 8,331 | +0.23% (2.6) | 65% | 28.0% | 6.9% or more | |
| in use, full score | 2018-2026 | 8,646 | +0.15% (2.1) | 64% | 20.7% | 6.0% or more | not alone: t 3 required |

- **The price of calmer Buys:** the average gain is a third to a half smaller. About 1 Buy in 5 still had a sudden drop within 5 trading days: no stock is free of them, 97 of 100 US stocks have at least one in a year.
- **A year of following only the Buys got worse, not better.** Replay 2020-2026, at most five at a time; all three rules were found with these years in view, which flatters them, the earlier rule most:

| one year of only the Buys | middle person | lost money | 1 in 10 did worse than | ahead of an index fund held in the same year |
|---|---|---|---|---|
| before (E) | +16% | 16 of 100 | -3% | 68 of 100 |
| middle way | +10% | 23 of 100 | -11% | 48 of 100 |
| in use (F2) | +6% | 31 of 100 | -10% | 17 of 100 |
| an index fund, bought once and kept | +17% | 17 of 100 | -9% | |

  Single drops are smaller with the rule in use, but many small trades with a smaller average gain add up to less. The owner asked for names without sudden drops before these numbers were known. **Decided on January 2, 2027:** with all of these numbers in view the owner kept the calmer rule (F2).
- **Why "4 of the last 20":** since 2018, US names with 4 such days in 20 had another one within 5 trading days in 50% of the cases, names without any in 13 to 14%.
- **Fiserv** (December 31, 2026): 28 sudden drops in the last 250 trading days, 5 in the last 20; chance of the next within 5 days 23%. It is held at 59 (Avoid) and left out of the quick-trade list.
- **During the day** the chance is worked out twice, with the last full day and with the day so far; the higher chance of a drop counts.
- The list leaves out the names over these limits; a button shows them. `scripts/check_quick.py` works out both chances, both speeds, the counts and the limits a second time with other formulas.
- The tables and results below this section were made with the score as it was before, unless they say otherwise.

## The US Buy (since December 31, 2026)

**In one sentence:** of all US stocks that meet every condition of a Buy, the 6 that rose most over 12 months (the last month left out) carry the word; the others stop at 64 points, and on a bad day nobody carries it.

### At most 6 a day (evening of December 31, 2026)

With 65 points as the only line, a day had far more Buys than anyone can follow (14 on the evening of December 30, 45 in the afternoon of December 31). The owner asked for about 5 to 10 on a normal day for both
markets together, none on a bad day, chosen by numbers only. The plan and the bar were committed before the older years were looked at (idea E in `scripts/research/buys.py`); each run was looked at once:
[US](https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53023986215), [Hong Kong](https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53024874976).

| the names of the day | years | trades | after costs (t) | against the average stock (t) | gains | years with a loss | passed |
|---|---|---|---|---|---|---|---|
| **US: the 6 strongest with 65+** | **2000-2014** | 16,850 on 3,264 days | **+0.27% (3.9)** | +0.24% (4.6) | 64% | 2 of 15 (2008, 2011) | **yes** |
| US: the 6 strongest with 65+ | 2018-2026, where the rule was found | 8,692 on 1,871 days | +0.29% (2.9) | +0.26% (3.1) | 65% | 1 of 9 (2018) | not alone: t 2.9 (3 required), by year 1.6 (2 required) |
| US: all with 65+ | 2000-2014 | 53,077 on 3,264 days | +0.27% (3.6) | +0.19% (4.8) | 65% | 1 of 15 | |
| Hong Kong: strong stocks within 3% of their one-year high, at most 5 a day, held 5 days | 2003-2014 | 167 on 51 days | +1.38% (1.8) | +0.31% (0.3) | 57% | 2 | no: 300 trades and t 3 required |
| Hong Kong: the same | 2018-2026, where the rule was found | 815 on 370 days | +0.77% (2.1) | +1.08% (3.5) | 53% | 3 of 9 | |

- **The limit makes the list short, not better.** The 6 strongest did as well as all names with 65 points or more, no better on average. Taking the 6 highest scores or the 6 calmest names instead did worse in 2018-2026.
- **How many a day** (2018-2026, 2,254 trading days, the shorter score of the research file): 5 or 6 on 68% of the days, 1 to 4 on 20%, none on 12%. There are none when the index fell 3% or more in 5 trading days.
- **A gain is smaller than a loss:** since 2018 +2.6% against -3.9% on average, and 1 trade in 20 lost 7.9% or more.
- **2000-2012 had been looked at once before**, the same day, for all names with 65 points together; 2013 and 2014 never. The way of selling was picked on index prices of 1970-2014.
- **During the day a Buy keeps its place** as long as it has 65 points and meets the conditions; a free place goes to the strongest name that has none. The close makes a new list. Replayed on hourly prices from 2024-01-26 to
  2026-12-21: bought in the first hour as a Buy: 4,215 trades, +0.72% (t 4.0), 67% gains; the closing list bought at the next open: 1,912 trades, +0.72% (t 3.3), 68%.
- **Hong Kong has no Buys.** The plan said so beforehand for this result.
- By year, average after costs (trades): 2000 +0.20% (1,217), 2001 +0.31% (1,137), 2002 +0.40% (1,069), 2003 +0.49% (1,246), 2004 +0.17% (1,324), 2005 +0.60% (1,301), 2006 +0.16% (1,327), 2007 +0.24% (1,124), 2008 -0.31% (833), 2009 +0.43% (765), 2010 +0.26% (921), 2011 -0.09% (894), 2012 +0.31% (1,229), 2013 +0.57% (1,219), 2014 +0.08% (1,244), 2018 -0.89% (778), 2019 +0.10% (980), 2020 +0.58% (783), 2021 +0.38% (1,041), 2022 0.00% (687), 2023 +0.39% (1,092), 2024 +0.60% (1,139), 2025 +0.56% (1,095), 2026 +0.54% (1,097).
- One year of following only the Buys (at most five at a time, 2020-2026): the middle person ended at +16%, an index fund bought once and kept at +17%; 68 of 100 were ahead of the fund held in the same year. The rule was
  found in these years, which flatters it.
- In the code: `PICKS` in `site/quickgrade.js`, `choose` in `scripts/quick_grades.js` (close) and `scripts/live_grades.js` (day), `strongest` in `scripts/research/quick_stats.py`. `scripts/check_quick.py` works the choice out a second time.

### All names with 65 points or more (afternoon of December 31, 2026)

The owner asked for a stronger method that finds real Buys among the names called Watch, and for the safest one. Three kinds of ideas were tested. The plan, the choice of the versions and the bar were
written down and committed before each result was seen (`scripts/research/buys.py`).

**The bar**, on years that played no part in choosing the rule: at least 300 trades; a mean result after costs with a t of 3 or more (days as the independent units); with every year as one case, a gain
and more gains than losses (t of 2 or more each); better than the average stock of the same days (t of 2 or more); still a gain with twice the costs; a loss in at most one of five years.

| idea | looked at | result | passed |
|---|---|---|---|
| A big model: 57 facts per stock and day, a linear model and decision trees, 54 versions per market, chosen on 2018-2021 | 2022-2026 | US 3,713 trades, +0.42% (t 2.6), 53% gains, a loss in 2 of 5 years. Hong Kong 1,417 trades, -0.06%, 48% gains | no |
| Short dips of funds in a long upward trend, chosen on the indexes up to 2014 | 2015-2026 | US 14,169 trades, +0.15% (t 2.2), 67% gains. Broad US stock funds only: 4,275 trades, +0.20% (t 2.1), 70%. Hong Kong 2,897 trades, +0.16% (t 0.7), 52% | no |
| The page's own score, 65 points or more, sold at the first strength instead of at a target | **2000-2012** | **US stocks: 43,624 trades, +0.26% (t 3.0), 65% gains, a loss in 1 of 13 years** | **yes** |

**The rule.** A US stock (no fund, not one of the year's losers in the last trading days of a year) with 65 points or more and none of the limits below. Bought at the next open. Sold at the close of the first day that closes
above its 5-day average (the day of the purchase counts), at the latest at the close of the 5th trading day, or at an emergency stop 3 typical days (ATR) below the last close before the purchase. A close is above its
5-day average exactly when it is above the average of the four closes before it, so the page can name each day's selling line beforehand (`sellRule` and `follow` in `site/quickgrade.js`; `quick_exit` in `quick_stats.py`).

| what was bought, all sold in this way | years | trades | after costs (t) | against the average stock (t) | gains |
|---|---|---|---|---|---|
| **US stocks, 65 points or more** | **2000-2012, stock prices never looked at before** | 43,624 on 2,788 days | +0.26% (3.0) | +0.18% (3.9) | 65% |
| US stocks, 65 points or more | 2018-2026, where the rule was found | 21,392 on 1,871 days | +0.33% (3.0) | +0.23% (3.5) | 65% |
| every US stock on every day | 2000-2012 | 1,740,584 | +0.04% | | 59% |
| every US stock on every day | 2018-2026 | 1,690,675 | +0.06% (1.4) | | 60% |
| the year's losers, last trading days of the year (no Buy: only 8 year ends, no old years) | 2018-2026 | 2,370 on 39 days | +0.85% (4.3) | +0.53% (3.4) | 70% |
| US funds (no Buy) | 2018-2026 | 805 on 408 days | +0.34% (1.5) | +0.22% (1.1) | 68% |
| Hong Kong stocks (no Buy) | 2018-2026 | 13,254 on 1,730 days | -0.32% (-3.0) | +0.18% (2.4) | 53% |
| Hong Kong funds (no Buy: too few) | 2018-2026 | 229 on 143 days | +0.24% (0.6) | +0.31% (1.1) | 57% |

By year, average after costs (trades). 2000-2012: 2000 +0.34% (2,884), 2001 +0.10% (3,207), 2002 +0.37% (2,902), 2003 +0.71% (4,446), 2004 +0.06% (5,525), 2005 +0.45% (4,361), 2006 +0.02% (4,428), 2007 +0.13% (3,161), 2008 -0.24% (1,705), 2009 +0.31% (1,924), 2010 +0.26% (2,366), 2011 +0.38% (2,870), 2012 +0.33% (3,845). 2018-2026: 2018 -1.09% (1,477), 2019 +0.29% (1,899), 2020 +0.56% (1,507), 2021 +0.81% (3,175), 2022 -0.36% (1,554), 2023 +0.34% (2,879), 2024 +0.37% (3,465), 2025 +0.61% (2,816), 2026 +0.48% (2,620).
Costs: 0.10% a round trip for the old years, the stock's own (0.05% on average) for the new ones.

**What to keep in mind**

- **The gain is small:** about $3 on $1,000 a trade. A gain came in 65 of 100 cases, but 59 to 60 of 100 is what this way of selling gives for any US stock: it takes many small gains and fewer, bigger losses
  (since 2018 the average gain was +2.4%, the average loss -3.5%, and 1 trade in 20 lost 6.7% or more). The score adds about 5 or 6 in 100 to that.
- **It passed just barely:** the t of the old years is 3.0, the bar was 3. The average Buy lost money in 2008, 2018 and 2022, and the Buys of one day mostly rise and fall together.
- **The old years are strong evidence, not a perfect proof.** The stock prices of 2000-2012 had not been looked at, but one part of the rule was not blind to those years: the sale at the first close above the 5-day
  average was picked on the prices of indexes from 1970 to 2014 (idea B). The lead over the average stock (+0.18%, t 3.9) is the fairer number here, because that stock is sold in the same way.
- **2018-2026 alone doesn't pass the same bar:** the average Buy lost money in 2 of those 9 years (one is allowed), the results varied too much from year to year (t 1.1 with
  each year as one case, 2 required), and the t by days is 2.99, just under 3.
- **The line went from 70 to 65 points.** The plan said that the 70 points are not lowered. That names with 65 points did better was seen in 2018-2026; it was written down before the years 2000-2012 were looked at, and
  the bar was not changed. Since more than 100 versions of all ideas were tried on the newer years, only the old years count as proof.
- **Old years are not today.** They have no filings, no model ranks and few results dates; what is unknown takes no points there. Only companies that are still listed today are in the prices, which flatters all results.
- **An index fund did better in the middle case** (all names with 65 points or more; for the 6 see above). In the replay of one year of following the page (2020-2026), people who took only Buys (five at a time) ended at +12% in the middle; an index fund, bought once and kept, at
  +17%. 62 of 100 of them ended ahead of the fund that was held in the same year. The replay covers years in which the rule was found, so it flatters the Buys.

**Buying during the day, all names with 65 points or more** (hourly prices, 2024-01-26 to 2026-12-21, `scripts/research/midday.py`; the rule for what to do with the result was written down before the run). Stocks with 65 points or more, all sold by the
rule above; the rest of the first day is followed hour by hour.

| | trades | after costs (t) | against the average stock (t) | against equally jumpy ones (t) | gains | still 65+ at the close |
|---|---|---|---|---|---|---|
| US: closing score, bought at the next opening | 5,119 on 611 days | +0.51% (2.8) | +0.43% (3.3) | +0.29% (3.2) | 67% | |
| US: **bought at the first hour mark with 65+** | 8,269 on 657 days | +0.71% (3.9) | +0.56% (4.2) | +0.41% (4.1) | 67% | 57% |
| Hong Kong (no Buy): closing score, bought at the next opening | 3,860 on 562 days | -0.30% (-1.6) | +0.11% (0.8) | +0.12% (1.1) | 54% | |
| Hong Kong (no Buy): bought at the first hour mark with 65+ | 6,461 on 682 days | +0.16% (0.9) | +0.38% (3.3) | +0.31% (3.0) | 56% | 57% |

So the word Buy stays during the day too. These are years in which the rule was found, so this is a check and no second proof; the test buys at the last price traded, which is not always possible; scores before
10:30 are untested. The older tables in "During the trading day" below are for the rules before December 31, 2026.

## Does it work? The test

The tables of this part were made with the rules before December 31, 2026 (Buy from 70 points, sold at the target or the stop). They are kept as the record of why that Buy was taken away; the page shows the new numbers.

Finished score, on every past stock-day, after costs, up to 5 trading days. "Extra" is the result above the average stock on
the same days; "alike" above equally jumpy stocks on the same days. t-values (in brackets) treat the stock-days of one day as one
observation and allow for overlapping weeks; from about 2 on, luck is an unlikely explanation.

- **Held-out years, 2020-2026:** each year is scored only with averages and chances measured on the years before it.
- **All years, 2015-2026:** measured on the same years. That describes the past; it is not a real test.

**Which kinds of moment had earned the Buy label until then?** (trades of 70 points or more)

| kind | years | trades | after costs | extra | alike | ended with a gain | label on |
|---|---|---|---|---|---|---|---|
| United States: the year's losers, last 5 trading days of the year | 2020-2026, held-out | 1,579 on 30 days | +1.63% (4.7) | +0.98% (4.3) | +0.77% (3.4) | 64% | no (until Dec 30, 2026: yes) |
| United States: the year's losers, last 5 trading days of the year | all years | 2,002 on 54 days | +1.75% (4.0) | +1.04% (4.8) | +0.84% (4.4) | 64% | no (until Dec 30, 2026: yes) |
| United States: all other moments (nearly all of them short dips in strong stocks) | 2020-2026, held-out | 2,176 on 519 days | +0.53% (1.8) | +0.37% (1.8) | +0.20% (1.4) | 50% | no |
| United States: all other moments (nearly all of them short dips in strong stocks) | all years | 6,355 on 1,582 days | +0.46% (2.8) | +0.34% (3.1) | +0.26% (3.1) | 50% | no |
| Hong Kong: all other moments (nearly all of them short dips in strong stocks) | 2020-2026, held-out | 185 on 98 days | -0.65% (-0.5) | -0.11% (-0.1) | +0.09% (0.1) | 44% | no |
| Hong Kong: all other moments (nearly all of them short dips in strong stocks) | all years | 500 on 211 days | -0.33% (-0.5) | -0.02% (-0.0) | -0.02% (-0.0) | 46% | no |

**One year is one case (since December 30, 2026).** The trades of one year end are bought on the same five days and mostly rise or fall together: on 46 past
days with 5 or more such Buys, their average moved with that of all stocks (correlation 0.84), and on 15 of the 46 fewer than half of them gained. The t-values
above count days, so they make the proof look stronger than it is. The label now also needs a second count in which every year is one case, however many trades it had:
the result after costs above zero, better than the average stock of the same days, and a gain more often than a loss, each with a t of 2 or more, in both tests
(`by_years` and `proven_by_years` in `scripts/research/quick_stats.py`, in use until December 31, 2026; the bar of today is `bar` in the same file).

| year end | trades | after costs | against the average stock | ended with a gain | held-out: after costs | held-out: gain |
|---|---|---|---|---|---|---|
| 2015 | 86 | -2.98% | -0.40% | 8% | – | – |
| 2016 | 15 | +1.73% | +1.34% | 87% | – | – |
| 2017 | 18 | +3.09% | +1.91% | 78% | – | – |
| 2018 | 299 | +4.03% | +1.99% | 86% | – | – |
| 2019 | 29 | -0.24% | -0.16% | 45% | – | – |
| 2020 | 232 | +2.31% | +1.86% | 62% | +2.55% | 64% |
| 2021 | 57 | +0.87% | +1.08% | 56% | +1.02% | 57% |
| 2022 | 795 | +2.03% | +0.88% | 71% | +2.04% | 71% |
| 2023 | 120 | +1.16% | +2.11% | 60% | +1.50% | 64% |
| 2024 | 140 | +0.29% | +0.20% | 46% | +0.41% | 46% |
| 2025 | 211 | +0.48% | +0.01% | 52% | +0.43% | 51% |
| **average of the years (t)** | | +1.16% (2.1) | +0.98% (3.5) | 59% (1.3) | +1.32% (3.7) | 59% (2.3) |

(The t of the gains is that of being above one half.) Over all years the last test fails: 1.3 instead of 2. In 2024 and 2025 these Buys were about as good as a coin toss, while the
score had said 59%. **How this came about, openly:** the check was made because the first Buys of December 2026 fell (December 24 to 30), so the rule was changed after seeing a
bad week. It was not tuned to that week: the live results are not in the numbers, and the reason (one year end is one case) was already written on this page as a limit.
It can also be wrong in the other direction: on average these trades did make money, and if the bounce comes, the site will not have said Buy.
Simple filters were tried and not used, because none was clearly better: only when the market or the share rose that day or over 5 days, without shares that fell 10% in a month.

**United States** (last column: how often +8% / -8% was touched)

| | trades | days | average after costs | extra | ended with a gain | touched +8% / -8% |
|---|---|---|---|---|---|---|
| *Held-out years, 2020-2026* | | | | | | |
| Buy (70-100) | 1,579 | 30 | +1.63% (4.7) | +0.98% (4.3) | 64% | 15% / 2% |
| Watch (60-69) | 76,144 | 1,750 | +0.23% (2.0) | +0.06% (1.1) | 49% | 13% / 11% |
| Avoid (0-59) | 1,346,375 | 1,751 | +0.15% (2.1) | -0.01% (-3.5) | 49% | 10% / 9% |
| Each day's 10 highest scores | 17,510 | 1,751 | +0.28% (2.7) | +0.10% (1.4) | 49% | 14% / 12% |
| Every stock, every day | 1,424,098 | 1,751 | +0.16% (2.2) | -0.01% (-3.5) | 49% | 10% / 9% |
| *All years, 2015-2026* | | | | | | |
| Buy (70-100) | 2,002 | 54 | +1.75% (4.0) | +1.04% (4.8) | 64% | 15% / 3% |
| Watch (60-69) | 120,574 | 3,001 | +0.26% (2.8) | +0.08% (2.1) | 50% | 10% / 9% |
| Avoid (0-59) | 2,222,768 | 3,009 | +0.13% (2.6) | -0.01% (-5.0) | 49% | 8% / 7% |
| Each day's 10 highest scores | 30,090 | 3,009 | +0.22% (3.2) | +0.07% (1.4) | 49% | 10% / 10% |
| Every stock, every day | 2,345,344 | 3,009 | +0.14% (2.8) | -0.01% (-4.6) | 49% | 8% / 7% |

**Hong Kong** (held at 69, so there are no Buys)

| | trades | days | average after costs | extra | ended with a gain | touched +8% / -8% |
|---|---|---|---|---|---|---|
| *Held-out years, 2020-2026* | | | | | | |
| Buy (70-100) | 0 | | | | | |
| Watch (60-69) | 28,078 | 1,683 | -0.20% (-1.3) | +0.19% (2.6) | 45% | 25% / 20% |
| Avoid (0-59) | 900,766 | 1,712 | -0.54% (-5.5) | 0.00% (-0.9) | 41% | 18% / 16% |
| Each day's 10 highest scores | 17,072 | 1,713 | -0.47% (-3.8) | +0.05% (0.6) | 43% | 25% / 22% |
| Every stock, every day | 928,843 | 1,713 | -0.53% (-5.4) | 0.00% (0.9) | 41% | 18% / 16% |
| *All years, 2015-2026* | | | | | | |
| Buy (70-100) | 0 | | | | | |
| Watch (60-69) | 44,970 | 2,852 | -0.08% (-0.6) | +0.22% (4.1) | 46% | 23% / 17% |
| Avoid (0-59) | 1,353,994 | 2,942 | -0.52% (-7.1) | 0.00% (-1.9) | 41% | 16% / 14% |
| Each day's 10 highest scores | 29,372 | 2,943 | -0.36% (-4.1) | +0.14% (2.6) | 44% | 22% / 19% |
| Every stock, every day | 1,398,964 | 2,943 | -0.51% (-6.9) | 0.00% (1.2) | 42% | 17% / 14% |

**By range of the score, all years**

| US score | trades | average after costs | extra |
|---|---|---|---|
| 70-100 | 2,002 | +1.75% (4.0) | +1.04% (4.8) |
| 60-69 | 120,574 | +0.26% (2.8) | +0.08% (2.1) |
| 50-59 | 950,559 | +0.09% (1.9) | -0.04% (-2.3) |
| 40-49 | 967,778 | +0.16% (3.0) | 0.00% (-0.1) |
| 30-39 | 290,478 | +0.19% (2.4) | +0.04% (1.1) |
| 0-29 | 13,953 | -0.08% (-0.2) | -0.16% (-0.6) |

| Hong Kong score | trades | average after costs | extra |
|---|---|---|---|
| 70-100 | 0 (held at 69) | | |
| 60-69 | 44,970 | -0.08% (-0.6) | +0.22% (4.1) |
| 50-59 | 122,303 | -0.32% (-3.1) | +0.01% (0.3) |
| 40-49 | 558,076 | -0.49% (-7.1) | +0.03% (1.9) |
| 30-39 | 585,910 | -0.57% (-6.9) | -0.01% (-0.4) |
| 0-29 | 87,705 | -0.73% (-5.1) | -0.24% (-4.1) |

**US trades of 70 points or more by year**, held-out years (average after costs, number of trades). The year's losers: 2020 +2.55% (201), 2021
+1.02% (54), 2022 +2.04% (814), 2023 +1.50% (116), 2024 +0.41% (168), 2025 +0.43% (226). All other moments: 2021 +1.56% (373), 2022 -0.24% (166),
2025 +0.31% (728), 2026 +0.41% (909); none in 2020, 2023 and 2024.

**What the lower confidence changed (December 24, 2026).** Around New Year the whole market usually rises, but there are only a few dozen year ends to
learn from. Until then a trade counted as "95% sure" when it was so with *either* the year-end average *or* an ordinary week's. Now both must say so.
That takes 145 US and 110 Hong Kong trades of the held-out years out of the 70s. The US trades that leave had done well (thanks to the time of year), so
the rest of "all other moments" falls from +0.60% (t 2.1) to **+0.53% (t 1.8)**: still positive, but below the bar of t 2 that this page set
before. The rule was not bent for it: these trades were held at 69 points, until another way of selling passed the test (see "The US Buy").

**How to read it**

- **There was no US Buy on December 30 and 31, 2026.** From December 24 to 30, 2026 it was one thing only: the year's losers in its last 5 trading days. 64% ended with a gain in the held-out years, but on only 30 days in
  six year ends, and 2024 and 2025 were much weaker. In the hourly test of those two year ends they did worse than equally jumpy stocks. Counted year by year the proof is not good enough.
- **Short dips in very strong stocks**, the other US kind, made +0.53% a trade in the held-out years (t 1.8) and beat equally jumpy stocks by +0.20%
  (t 1.4). Both can be luck. They lost money in 2022, and in 2020, 2023 and 2024 no trade of this kind reached 70 points with 95% confidence.
- **Below 70 the US score hardly sorts.** Watch did only slightly better than the average stock (+0.06% on the same days, t 1.1).
- **In Hong Kong the higher the score the better the result, but from a low level:** a week's trade lost about 0.5% on average after
  costs, mostly because of stamp duty, fees and spreads. Trades of 70 or more points lost 0.65% on average in the held-out years (185 trades).
- **Stress test of the US Buys, held-out years** (worked out with the rules before December 23, 2026, for both kinds together; not repeated since): held 5 days without stop and target +1.36%; bought one day later +1.35%; costs of 0.30% a round
  trip instead of 0.05% +0.77%; without the best 1% of the trades +0.87%, without the best 5% +0.48%; only the 3 highest Buys of each day
  +0.41% (t 1.9). The worst 5% of the trades lost 6.1% or more. Without the year's losers: costs of 0.30% +0.35% (t 1.2), bought one day later +0.45% (t 1.2).

## During the trading day (since December 23, 2026)

`scripts/live_grades.js` works the whole score out again after every price refresh: every 5 minutes while a market trades. The day so
far is taken as today's price bar, and everything is recalculated by the same rules: how low the price is, RSI, averages, ATR, the market's
own 5-day change, chances, target range, stop, score and label, with the official filings of the day. Fixed snapshots are kept at the Hong Kong lunch break and at noon
in New York. After the close the official closing prices replace the live score.

- **Prices** come from Yahoo Finance: Hong Kong at least 15 minutes late, the US nearly live. Each price carries the time of its last trade.
- **A security is "not updated"** (and keeps its last closing score, marked as such) when the source gives no price of today, or when its previous
  close does not fit ours and no dividend explains the gap. Nothing is guessed.
- **Volume** is compared with the usual volume by that time of the day and shown as information. It earns no points: over three years of
  hourly data, US Buys did about as well on light, normal and heavy volume.

**Does a score from the middle of the day work?** We replayed it on hourly prices of 2024-01-26 to 2026-12-21 (729 trading days, 579 US and 535 Hong
Kong securities; each year scored with the years before it only; bought at that hour's price, same stop and target, sold at the latest at
the close of the 5th trading day after; `scripts/research/midday.py`):

| | trades | after costs | extra | alike | ended with a gain | still 70+ at the close |
|---|---|---|---|---|---|---|
| US: closing score of 70+, bought at the next opening | 1,156 on 297 days | +0.54% (1.7) | +0.41% (1.7) | +0.27% (1.4) | 51% |  |
| &nbsp;&nbsp;the year's losers | 202 on 10 days | +0.18% (1.0) | -0.17% (-0.7) | -0.95% (-4.0) | 47% |  |
| &nbsp;&nbsp;all other moments | 954 on 287 days | +0.62% (1.6) | +0.54% (1.8) | +0.48% (2.5) | 52% |  |
| US: **during the day: bought at the first hour mark with 70+** | 1,778 on 363 days | +0.67% (2.0) | +0.47% (1.7) | +0.30% (1.5) | 52% | 57% |
| &nbsp;&nbsp;the year's losers | 183 on 8 days | +0.25% (2.3) | -0.32% (-2.4) | -0.83% (-4.5) | 46% |  |
| &nbsp;&nbsp;all other moments | 1,595 on 355 days | +0.72% (1.9) | +0.57% (1.9) | +0.43% (2.1) | 52% |  |
| Hong Kong: closing score of 70+, bought at the next opening | 90 on 51 days | -0.74% (-0.4) | -0.38% (-0.3) | +0.05% (0.0) | 42% |  |
| Hong Kong: **during the day: bought at the first hour mark with 70+** | 108 on 60 days | -0.79% (-0.4) | -0.67% (-0.5) | -0.56% (-0.6) | 47% | 76% |

| US, hour (New York) | Buys | average after costs | still a Buy at the close | same label as the close, all securities | average difference in points |
|---|---|---|---|---|---|
| 10:30 | 1,179 | +0.83% (2.1) | 62% | 96.7% | 1.38 |
| 11:30 | 1,158 | +0.73% (1.9) | 66% | 97.1% | 1.22 |
| 12:30 | 1,167 | +0.70% (2.0) | 70% | 97.4% | 1.09 |
| 13:30 | 1,207 | +0.59% (1.6) | 71% | 97.7% | 0.95 |
| 14:30 | 1,161 | +0.66% (1.9) | 77% | 98.1% | 0.81 |
| 15:30 | 1,149 | +0.56% (1.7) | 82% | 98.5% | 0.62 |
| 16:00 | 1,135 | +0.81% (2.3) | 92% | 99.5% | 0.18 |

- These are all trades of 70 points or more. From December 24 to 30, 2026 only the US year's losers in its last 5 trading days carried the Buy label, since then none does; the
  others are held at 69 (see "Limits on the score").
- In the US, buying during the day did at least as well as buying after the close; the difference is within chance. In Hong Kong neither made
  money, so there is no Buy label during the day either.
- **About 4 in 10 US scores of 70 or more during the day were below 70 at the close.** They did not do worse than the others, but expect a score to come and go.
- **The year's losers did badly in the only two year ends of this test** (December 2024 and 2025), much worse than in the longer history.
- Scores from before 10:30 could not be tested: the data has one price an hour.

## Each stock's own chances for a week (since January 2, 2027)

The reader's question: nearly the whole table said "54% rise, 46% drop"; is that made up? It was not, but it was the number of a **group** (all names with a similar score) shown as if it were each
stock's own. Now the lists and the first bar on a stock's card show three chances for the close 5 trading days later, bought at the next open: **3% or more higher, 3% or more lower, in between**.

- **How far** is each stock's own number. The chance of ending 3% or more away, up or down, comes from 11 signs: the average size of its own daily moves over 5, 20, 60 and 250 days, its
  typical day (ATR), the square of their mean, the market's sizes over 5, 20 and 250 days, results due, and a market that just fell 3%.
- **Which way** is one number per market: of the big moves of US stocks 54.0% went up, of Hong Kong stocks 46.9%. So ▲ and ▼ always stand in the same proportion within a market; a high ▲ means big
  moves, not a good trade.
- `week()` in `scripts/research/drops.py` measures it, `week()` in `site/movepace.js` reads it, `scripts/check_quick.py` works it out a second time. It takes no part in the score.

Said and came true, each year 2018-2026 with the years before it only (tenths of the cases, from the lowest to the highest chance):

| | 3%+ higher | 3%+ lower |
|---|---|---|
| US stocks (1,674,674 cases) | 21.7 > 22.2: 9>8 12>12 15>15 17>18 19>20 22>23 24>26 28>29 32>33 39>39 | 18.5 > 19.4: 7>10 11>12 13>14 15>16 17>18 19>20 21>22 24>24 27>27 33>31 |
| Hong Kong stocks (1,054,014) | 24.5 > 24.1: 11>11 17>17 20>20 22>22 24>24 26>26 28>28 30>29 32>31 35>34 | 27.0 > 27.9: 12>13 18>19 22>23 24>26 27>28 29>30 31>32 33>34 35>36 39>39 |

It beats one constant for all (log loss, t -12.5 in the US, -27.7 in Hong Kong, months as units) and a bell curve with the stock's own 60-day size (t -7.0 and -8.5). Past US Buys (8,651): said 19.5 up
and 16.8 down, came 21.6 and 17.8. Weak spot: years of a falling market. In 2018 we would have said 16.0 drops in the US and 19.7 came; in 2022, 22.2 and 25.8.

**What did not work, and why the number for "higher or lower at all" stays a group number** (`scripts/research/own_chance.py` repeats it). The rule was written down before each test.

1. An own chance of ending higher at all, from the size of a stock's moves, or from 16 signs at once. US stocks: the order of the names within a day has nothing to do with what came (rank correlation
   0.011, t 1.3; the group number: 0.013, t 1.7), and the highest tenth said 55.4% and 53.4% came. So there is no honest own number. Hong Kong stocks: it works a little (0.042, t 6.7, against 0.033, t 6.2, for
   the group number; range 44 to 50%). That is so close to the group number that we did not add it.
2. One formula that lets the 11 signs choose the side as well. Its tenths looked good at first, but it made a call on the whole market: on 559 of 2,753 US days it said "more drops than rises" (-8.0
   points), and +4.7 came; its months have no connection with what came (correlation -0.03; Hong Kong -0.02). On December 31, 2026 it said so for 976 of 1,000 stocks. Not used.
3. Three repairs of that formula (squares, its level corrected by the years before, both): for stocks none was better on 2018-2022.
4. Letting the stock's own size or its 12-month strength move the share of rises: no better in the US, and in Hong Kong 0.0002 better in log loss on 2018-2022, the years used to choose (0.0007 over all years). The simplest one stays.
5. Funds: the same formula is not clearly better than the bell curve for US funds in 2023-2026 (t -2.5; 3 was the limit) and misses by up to 4.5 points in Hong Kong. Funds show only their usual range.

The years 2018-2026 have now been used to choose between several forms, so the real quality can be a little lower than the table says.

## Higher or lower at all: the group number (December 29, 2026)

Until January 2, 2027 the first thing on a stock's card and a column of both lists; since then one sentence on the card, called a group number. Our estimate of how many of 100 names like this one end higher a week later. It comes from past cases. A case is bought at the next
open and looked at again at the close of the 5th trading day, before costs and without a target or a stop. `moves()` in `scripts/research/quick_stats.py` measures it,
`move()` in `site/quickgrade.js` reads it. Checked on 2020 to 2026, each year with only the years before it.

| Score | Hong Kong stocks | US stocks | Hong Kong funds | US funds |
|---|---|---|---|---|
| 0-29 | 43.4% | 49.7% | 48.4% | - |
| 30-39 | 45.7% | 52.0% | 48.4% | 52.5% |
| 40-49 | 47.2% | 53.1% | 48.7% | 53.0% |
| 50-59 | 47.3% | 53.3% | 49.1% | 55.3% |
| 60-69 | 49.1% | 53.9% | 49.1% | 56.7% |
| 70-100 (Buy) | - | 61.5% | - | - |
| all names, ordinary weeks | 46.4% ± 1.4 | 53.1% ± 1.3 | 48.7% ± 2.4 | 54.2% ± 1.7 |

- The number is the average of all names in ordinary weeks plus what the score adds (compared with the other names of the same day). What a group adds is shrunk by its own
  uncertainty, and a higher score never gets a lower number. Between two groups we read it on a straight line. From 65 points on it is the number of the Buys (held for all 5 days, not sold by their rule); a name
  held at 64 never borrows from them.
- Said and came true, in unseen years. Hong Kong stocks: 44.8 > 44.3, 45.9 > 45.4, 46.5 > 46.2, 47.0 > 47.5, 47.6 > 46.4, 49.1 > 50.3. US stocks: 51.9 > 51.4, 53.0 > 52.8, 53.5 > 52.7, 53.7 > 53.2, 54.1 > 53.0, 55.0 > 53.2. The US numbers were a little too high in all six groups (by 0.2 to 1.8 points). The funds are rougher, most of all the few in Hong Kong.
- The number of the US Buys was the least certain (this was the Buy of December 24 to 30, 2026; since December 31 the group from 65 points on is much bigger, and its number is 55 of 100). It is the average of ordinary weeks (53.1) plus 8.4 points, measured on 1,579 cases on 30 days in 6 years, all of them the year's losers in its last
  5 trading days. Of those cases about 68 of 100 really ended higher; the number is lower because the market's own New Year effect is left out and the rest is shrunk. They are too few for a group of
  their own in the check above, so the 61 itself is not checked. The card says so.
- How far: 8 out of 10 cases ended between -1.74 and +1.79 typical days (Hong Kong stocks) and -1.84 and +1.95 (US stocks); in unseen years 79 to 80% ended inside.
- The words follow the number: "about even" when it can't be told from 50 (less than 2 standard errors away), "a little more likely" up to 5 points away, "more likely" beyond.
- No number for funds that multiply or reverse an index, and none for names that are hardly traded or too jumpy.

**How much can be known?** Little. In Hong Kong past data does separate later risers from droppers (rank correlation of a score with the next week's return: 0.035, t 4.3; the best of the
models we tried: 0.065, t 6.6). In the US it hardly does (0.011, t 1.1; best model t 1.9), except for the year's losers in the last 5 trading days of a year.

**Tried and not used.** (1) The older "chance of a gain" as a ranking: it ranks nothing in the US and the wrong way round in Hong Kong (-0.028, t -3.8), so it is not shown as the chance to rise.
(2) Its points in the score replaced by a model of up or down: Hong Kong's correlation rose by 0.007, its groups were no better, and US scores of 70 or more fell from 60.5% to 56.3% risers. The score, its points and
its limits stay as they are. (3) How calm a stock is: the gap between the best and the worst fifth in Hong Kong fell from 3.4 to 0.6 points. (4) The time of the year: around New Year more names rose
(Hong Kong stocks about 10 in 100 more), but that is one week or two a year, and adding it made the US numbers worse (said 57.8%, came 52.7%). The card says that this is not in the number.

**A share that has just fallen a lot** (added December 30, 2026, after a reader asked why Fiserv was a Buy while it fell). Does a fall go on? `fallen()` in `scripts/research/quick_stats.py`: stocks
that lost 10% or more in the last 20 trading days, 2015 to 2026, looked at 5 trading days later against all stocks on the same days. US: 54.7% of 187,372 cases ended higher, all stocks 54.9% (t -0.1, months as
the independent units). Hong Kong: 48.2% of 216,566, all stocks 48.3% (t 0.2). So a fall alone says nothing about the next week, up or down. It is no part of the score; the card shows this line when the share has
fallen 10% or more. The short answer on a stock's page gives the past share of gains beside a Buy.

**The reader's own fees** change the cost line, the break-even price and the size, and bring a warning when the trade is too expensive for that reader. They no longer change the score or the label: until
December 29, 2026 the same stock could read 56 Avoid in one place and 69 Watch in another. The score uses the usual fees for everybody.

## Can a quick trade win 90 times out of 100? (January 1, 2027)

Asked by a reader who saw "54% rise, 46% drop" beside the best Buy of the day. Measured by `scripts/research/ninety.py` (results in `scripts/ninety.json`, shown in the box "Our Buys"), US stocks,
2018 to December 21, 2026, costs 0.05% a trade.

- **The 54 is real, if anything a little high.** Of 8,651 past Buys 52.9% were higher after 5 trading days, of all US stocks 53.0%. Compared on the same days the Buys are 0.8 points ahead (t 0.5): no measurable lead.
- **The Buys' small lead is in how they are sold.** Sold by their steps 64.4% ended with a gain (any stock sold that way 60.2%): average gain +1.84%, average loss -2.89%, +0.15% per trade after costs (any stock +0.06%).
- **The chances of a sudden move.** US stocks, said and came: drop 22.6% > 24.1%, rise 25.4% > 25.5%. For the Buys they are a little too low: drop 17.4% > 20.7%, rise 18.7% > 20.2%. Most of the difference comes from
  2018, 2021 and 2022. Thirteen further signs on top of the formula (each name's own share of weeks with a sudden drop, how many names dropped lately, past returns, strength, RSI and others) made no chance better in 2020 to
  2026, so the formula stays and the card says so.
- **Searched for 90.** 19,703 rules (15 signs cut at 10 levels, alone, in pairs and in triples) on 2016-2021: one reached 90.5%, on 388 cases of only 26 days; from 2022 on it had 67.5%. The best 55 rules with at least 30 days
  in 3 years fell from 78.9% to 52.0%, which is the average of all stocks. Decision trees, each year with the years before it: their surest 1% was given 82.8% and 43.7% rose.
- **A 90 that can be made.** Sell at a small goal, otherwise wait:

| Sell at | Wait at most | Buys with a gain | Any stock with a gain | Average gain | Average loss | Per trade | SPY on the same days (t of the lead) |
|---|---|---|---|---|---|---|---|
| +0.25% | 5 days | 94.0% | 94.3% | +0.21% | -3.95% | -0.04% | +0.02% (-2.6) |
| +0.5% | 5 days | 88.5% | 89.0% | +0.46% | -3.75% | -0.02% | +0.03% (-1.7) |
| +1% | 20 days | 89.9% | 90.1% | +1.00% | -7.50% | +0.14% | +0.16% (-0.5) |
| +2% | 60 days | 91.0% | 90.1% | +2.05% | -14.12% | +0.60% | +0.50% (0.8) |
| +5% | 250 days | 90.4% | 90.5% | +5.16% | -22.52% | +2.51% | +2.61% (-0.3) |

  Stocks drawn at random reach the same share of gains, and none of the plans is measurably ahead of the fund. So the label Buy keeps its rule, and no plan of this kind is offered as a better one.
- **What did rise 9 times out of 10:** the S&P 500 over ten years or more (from every day since 1970, without dividends): after a week 56.4%, a year 76.5%, 5 years 81.5%, 10 years 94.7%, 15 years 100%. The worst 10 years: -48%.
- Companies that have left the market are missing, so the real losses are larger.

## The predicted next closing price (December 31, 2026)

Every stock and ETF on the Quick trades list and on its own page shows an estimate for the next closing price, the range that should hold it 8 times out of 10,
and the chance of a higher close. It is extra information: the score doesn't use it. The rule is in `site/tomorrow.js`, the nightly numbers and the live record in
`scripts/tomorrow.js`, the test in `scripts/research/tomorrow.py` and `extended.py`, the results in `scripts/tomorrow_stats.json`.

What it rests on:

- **Hong Kong, while closed:** what New York did after Hong Kong's close: three US funds (SPY, FXI, KWEB; the night and the session apart) and Hong Kong's own last day, with weights fitted
  for each name on its last 750 trading days; for a company that also trades in the US, its US share as well.
- **United States, before the opening and after the close:** the part of the move in these hours that was still there at the next close in the past. If nobody has traded the name yet: SPY's
  move times its beta, partly. With no price at all: the last close plus the average drift of a day.
- **While the market is open:** the price now; the range is wider, because the rest of the day comes on top.
- A dividend that a buyer no longer gets that day is taken off. Across a rights issue, a split or a similar day there is no forecast, and none from a trade more than 5 trading days old.

The test: every day from 2016 to 2026, each predicted price made with earlier data only, names of today (delisted companies are missing). "Miss" is the average distance from the real close.

| Group | Forecasts | Right about up or down | Miss | Miss of "no change" | Right from the opening to the close |
|---|---|---|---|---|---|
| US stocks, from the last close | 2,061,878 | 52.1% (as often as they rose) | 1.518% | 1.519% | 51.1% |
| US funds, from the last close | 225,000 | 52.5% (as often as they rose) | 1.324% | 1.325% | 51.5% |
| Hong Kong stocks | 1,482,669 | 57.1% | 1.913% | 1.941% | 51.9% |
| Hong Kong funds | 164,158 | 62.9% | 1.311% | 1.438% | 53.6% |
| Hong Kong stocks with a US share | 23,544 | 72.5% | 1.432% | 1.850% | 57.5% |

US names with a price in the last 90 minutes before the opening (2026, not used for fitting): stocks 64.3% right, the miss 13% smaller than for "no change" (228,997 cases); funds 72.1% and 26%
(40,310). After the close it is close to nothing: 51.6% and 51.9%. The 80% range held 77% to 83% of the closes in each year; its width was set on these same years, so that is no independent test
(except US names before the opening: 2026 was kept apart there).

How to read it: from the last close alone the US direction is a coin flip, and the range is the useful part. Where the forecast is better, most of the move is already in the opening price (last
column), so it can't be bought at the old price. The page says this, too, and shows a live record: each forecast is saved before the opening and compared with the real close, right or wrong.

## Two programs, one answer (December 31, 2026)

Two things were wrong with Fiserv in December 2026: its Buy rested on a year-end rule whose proof was too weak (changed on December 30), and its 1-year score counted $1.2 billion of debt instead of
$29.0 billion. The debt didn't cause the Buy, but nobody would have noticed it. So every number of the quick-trade score and of the predicted price is now worked out twice:

- `scripts/check_quick.py` is a second program, written apart from the first, in another language (Python instead of JavaScript). At every full update and in every round of live scores it works out
  about 58 numbers per name again: moving averages, RSI, ATR, support, targets, stop, chances, average result, the five parts, limits, score and label.
- A name with a number that doesn't agree loses its score, and its page says that the check refused it. If more than 2% of a market fail, the program itself must be wrong: the market's new scores are held back.
- `scripts/check_tomorrow.py` does the same for the predicted next close, in Python instead of JavaScript: about 14,800 numbers behind the 1,145 forecasts at every update (last trade, drift, weights, beta,
  dividend days, new price scales), and in the live job the forecasts themselves before they are kept for the record. The width of the range and the drift come from the nightly model and are only compared
  with its files. A name with a wrong number gets no forecast, and the page says why.
- `scripts/second_prices.py` reads the closing prices of a second source (Tencent) at every full update. A close that differs, a jump like an unnoted split, a price outside its day's range or a
  history that is corrected only in part counts as wrong, too.
- The first run compared 65,265 numbers of all 1,145 names: "how sure" was up to 0.5 percentage points off in 101 US names and some in Hong Kong, because of rounding. That is repaired; there are no differences left.
  1,136 closes were the same in both sources (largest gap 0.001%); 9 Hong Kong names had no trade that day.

What it found in the data (right formula, wrong input):

- **A rights issue or a gift of shares corrected only in part.** From that day a buyer no longer gets the new shares, so the price starts lower and all older prices must be lowered by the same factor. The
  price source did this for the last 4 to 6 days only: China Resources Land (December 30, 2026, factor 0.9755; its 1-year high was shown as 38.43, right is 37.49), Yuexiu Property (December 3, 0.9727) and
  Great Eagle (March 12, 0.9978, and October 21, 2025). The factor now comes from the exchange's own daily file, else from the announced terms, else from the source's own corrected days (`engine/data/prices.py`, `mend_older_days`).
- **A rights issue ahead.** New World Development plans to sell 11 new shares for each one held at HK$0.90. If its owners approve that on January 6, 2027, the price should start near HK$1.04 instead of HK$2.53 on January 8;
  that alone is no loss for those who take part or sell their rights. The announcements are read (`engine/data/filings.py`, `hk_changes`); a trade that would run across such a day can't score above 49, no stop, target or
  chance is shown for it, and there is no forecast across that day. No value per share is shown until the new shares are in the share count.

- **Prices without trades.** 7 Hong Kong names (0247, 0853, 2252, 4333, 4335, 4336, 9638) have a price for every day, but nobody has traded them for 9 trading days or longer. The last real trade counts now: no forecast after 5 days without one.

What this can't find: a wrong number in a company's report, such as its debt (a separate rule in `engine/data/fundamentals.py` says "unknown" when only a part of the debt is found and the interest paid is too high for it; a wrong total can still slip through), a wrong number that both price sources share, and a US split before the day it happens. It proves that the numbers are worked out right, not that a price will rise.

## Longer trades in Hong Kong: tested on December 28, 2026, not added

A Hong Kong trade of up to 5 days doesn't earn its costs of about 0.40%. A longer trade pays them once for a longer way, so the owner asked for a test of a
"2 to 4 weeks" score. The plan was saved in the code before the test ran (`scripts/research/hk_longer.py`, first commit): two rules, two lengths, with and
without a stop. **Rule A** buys at 60 points or more of the score above. **Rule B** is a new score made for the longer trade: the effects of the same signs on the
10- or 20-day result, measured only in the years before. **The bar:** a gain after costs in the earlier years *and* in 2020-2026, and there with a t of 3 or more
(not 2, because 8 versions are tried). Bought at the next open, sold at the close after 10 or 20 trading days, or at the stop. Results are after costs:

| Rule | Days held | Stop | Earlier years (A: 2015-2019, B: 2017-2019) | Trades 2020-2026 | Average result 2020-2026 | t | Lead over the average stock of the same days (t) | Without trades open in the last 10 trading days of a year (t) | Years with a gain | Passed |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 10 | no | +1.14% | 28,175 | **+0.49%** | 1.2 | +0.53% (2.8) | +0.26% (0.6) | 4 of 7 | no |
| B | 10 | no | +0.42% | 59,120 | **+0.12%** | 0.3 | +0.48% (2.2) | +0.03% (0.1) | 2 of 7 | no |
| A | 10 | yes | +0.84% | 28,117 | **+0.23%** | 0.6 | +0.42% (2.4) | -0.03% (-0.1) | 4 of 7 | no |
| B | 10 | yes | -0.36% | 30,777 | **-0.56%** | -1.6 | +0.09% (0.4) | -0.63% (-1.7) | 2 of 7 | no |
| A | 20 | no | +1.51% | 28,054 | **+1.32%** | 1.8 | +0.82% (2.4) | +0.73% (1.1) | 5 of 7 | no |
| B | 20 | no | -0.42% | 87,614 | **+0.75%** | 1.1 | +0.92% (2.3) | +0.32% (0.4) | 4 of 7 | no |
| A | 20 | yes | +1.37% | 28,032 | **+0.83%** | 1.2 | +0.69% (2.2) | +0.19% (0.3) | 3 of 7 | no |
| B | 20 | yes | -2.63% | 78,134 | **+0.48%** | 0.7 | +0.78% (2.0) | +0.03% (0.0) | 3 of 7 | no |

**None of the 8 versions passes, so there is no "2 to 4 weeks" score.** The best one, 60 points or more held 20 days without a stop, made +1.32% on average, but its t is
1.8: luck can explain that. By year: 2020 +5.3%, 2021 +0.1%, 2022 +0.4%, 2023 -2.0%, 2024 +1.8%, 2025 +4.8%, 2026 -2.7%. Two of the seven years, 2020 and 2025, carry the average, and without the trades that
were open in the last 10 trading days of a year it is +0.73%. Fewer than half of its trades ended with a gain (48%).

What the test does show: scores of 60 or more did better than the average Hong Kong stock of the same days (+0.82% in 20 days, t 2.4). That is a hint and no proof, and
a lead over a falling market is still a loss. Held 40 days (only for information): rule A without a stop +2.25% (t 1.7), rule B without a stop +2.25% (t 1.5), rule A with a stop +1.63% (t 1.3), rule B with a stop +1.59% (t 1.1). Companies
that were delisted are missing from the prices, so all these averages are a little too good, more so for longer trades. Before the plan was written, rule A without a stop had already
been looked at for 2020-2026. All numbers: `docs/hk_longer.json`.

## The table "Past results", and why a stock's row has no number of its own past (December 28, 2026)

Every Hong Kong row used to say "lost 0.20% after costs": the average of 28,078 trades of all names, so the same in every row. We looked for something that
differs between the stocks. In the unseen years 2020 to 2026, trades with 60 to 69 points in Hong Kong:

| Group | Trades | Ended with a gain | After costs (t) |
|---|---|---|---|
| all | 28,078 | 45% | -0.20% (-1.3) |
| ordinary weeks | 17,015 | 42% | -0.58% (-3.4) |
| last 10 trading days of a year | 4,726 on 53 days | 53% | +0.51% (1.3) |
| after the index fell 5% or more in 5 days | 3,110 on 89 days | 52% | +0.80% (1.6) |

- A stock's own past record is no guide: for the 138 names with at least 20 such trades in 2020-2023 and again in 2024-2026, the two averages have a correlation of 0.04.
  So the site doesn't show one. A row shows the stock's target, stop, chances and estimate; the market's record stands once above the list.
- What does differ is the risk: 13.4% of the trades in the jumpiest stocks (a typical day of 4.5% or more) lost over 8%, 0.3% in those with a typical day of 2 to 3%. The points for safety and the stop use this already.
- Before costs these trades made +0.19%; the costs are 0.40% (shares) and 0.15% (funds).

## High in both scores?

Under each name the list shows the 1-year score and rating in small gray text (field `year` of quick_grades.json: Cautious, Growth-friendly). It is for information only and takes no part in the quick-trade score, the label or the order.

A high quick-trade score often stands beside a low 1-year rating: on December 28, 2026 all 23 US Buys were stocks that had lost 20% to 51% in 12 months, and 5 of them were also a Buy for 1 year.
The two scores ask different questions (the next 5 trading days, or about a year). The 1-year ratings are only stored since December 2026 and can't be tested on past trades, so
`scripts/research/both_high.py` looks at the longer trend instead (12-month rank and 200-day average):

| 2020 to 2026, 60 points or more | Longer trend strong | Longer trend weak |
|---|---|---|
| US stocks | +0.21% (t 1.8), 44,544 trades | +1.25% (t 2.5), 835 trades on 48 days |
| Hong Kong stocks | -0.25% (t -1.7), 20,641 trades | -0.15% (t -0.4), 762 trades on 269 days |

So "both high" did not make quick trades better. It can still suit a careful reader, because a stock with a good 1-year rating is easier to hold; the list has a box for it, which keeps Buy and Watch names with a Buy for 1 year. It changes no score and no label.

## A year of following this page: who lost, and what prevents it (December 28, 2026)

The owner asked for one person who made no profit with this tool, what happened to them, and how to prevent it. `people()` in `scripts/research/quick_stats.py` replays
one year of following the page for everybody who could have started since January 2020: one start every 5th trading day (300 in the US, 293 in Hong Kong), five
random draws per start where names are drawn, bought at the next open, sold by the plan, after costs, everything put back in every week.

| What they did for a year | US: lost money | US: middle person | Hong Kong: lost money | Hong Kong: middle person |
|---|---|---|---|---|
| One name a week with 60 points or more, all the money in it | 46% | +3% | 78% | -30% |
| The same with as much borrowed money on top (6% a year) | 56% | -9% | 87% | -62% |
| Five names a week with 60 points or more | 35% | +6% | 88% | -21% |
| The five highest scores every week | 20% | +24% | 94% | -25% |
| Only names that say Buy (five at most), otherwise cash | 0% | +3% | no Buy was given: 0% | 0% |
| Only names that say Buy, otherwise the index fund | 17% | +18% | - | - |
| The index fund (SPY, 2800), bought once and held | 17% | +17% | 53% | -2% |

- Hong Kong: the costs decide. A round trip costs 0.40%, about 20% of the capital in a year, if all of it is traded every week of weekly trades. Without costs 64% of those with five names a week would have lost, not 88%.
- US: the costs are small. One name instead of five hurts more: 1 in 10 did worse than -29% with one name, -15% with five. The five highest scores did well, but their lead over
  the day's average (+0.09% per trade, t 1.1) could be luck.
- The price paid (`chased()`): names with 60 points or more that opened over a quarter of a typical day above the last close did 0.85% worse than the others of the same morning in Hong Kong (t -2.6),
  0.24% in the US (t -1.4, not reliable). We looked at about 40 such splits, so a t of 2 to 3 is a hint, not a proof. It sets no points.
- What the site does with this: the table "Reality check" above the list, and the checks "Before you buy" on the page of every stock with 60 points or more: is it a Buy, the highest price to pay, the
  most shares for a loss of 1%, no borrowed money, and what a trade a week costs in a year. They change no score and no label.
- Tried for a better score, and not used: (1) weights of the five parts learned only from the years before (2017 on), with and without 7 more facts. In Hong Kong the five highest names did worse than today's in
  2020-2022 (-0.13% against +0.10% above the average stock of the day), better in 2023-2026 (+0.11% against -0.09%); in the US better in both, but within luck (t -0.6 and 1.1). (2) A waiting order below the last close: at a quarter of a typical day lower
  about 6 of 10 orders were filled, and the average trade was 0.06% to 0.16% better, in both markets and both periods; no market or label passes a test because of it.
- Limits: only about 7 separate years, neighbors share most of their result; the site's rules were chosen with these years in view, also the rule which kinds of moment may say Buy: the US Buys come from 6 year ends
  that went well, so "0% lost" proves little; the news points know only official news and the market, not the headlines; companies that left the market are missing; no dividends, for the trades or the fund.

## Which signals worked, and which did not

The same trade after 14 well-known signals, all years, after costs (cases with results due within the week are left out, except in the line about them). "Extra": against the average stock of the same day. "Alike":
against equally jumpy stocks on the same day.

| United States | cases | average after costs | extra | alike |
|---|---|---|---|---|
| Every stock, every day | 2,168,408 | +0.15% (2.8) | 0.00% (-0.8) |  |
| **Short dip in a strong, rising stock** (RSI(2) under 5, uptrend, stronger than 70% of its market) | 23,994 | +0.31% (2.9) | +0.16% (2.6) | +0.13% (2.3) |
| The same dip without an uptrend | 77,167 | +0.18% (1.3) | +0.01% (0.2) | -0.01% (-0.2) |
| Fell 5% or more in 5 days | 195,332 | +0.31% (2.2) | +0.07% (1.6) | -0.01% (-0.3) |
| RSI(14) under 30 | 69,233 | +0.24% (1.2) | +0.04% (0.8) | +0.01% (0.2) |
| Below the lower Bollinger band | 109,350 | +0.14% (1.0) | 0.00% (0.1) | -0.02% (-0.7) |
| **Breakout** from a quiet spell to a new 50-day high, on at least 1.5 times the usual volume | 2,013 | +0.21% (2.0) | +0.18% (1.9) | +0.16% (1.8) |
| The same on at least 3 times the usual volume | 434 | +0.56% (2.7) | +0.46% (2.3) | +0.38% (2.0) |
| New 52-week high | 61,280 | -0.10% (-2.1) | -0.10% (-2.6) | -0.10% (-3.2) |
| Strongest 10% of the last 12 months | 203,403 | +0.18% (2.3) | +0.04% (0.8) | -0.01% (-0.1) |
| Up 8% or more in 5 days | 96,340 | +0.10% (0.8) | -0.05% (-0.8) | -0.09% (-2.0) |
| **Good results** (up 5% or more in 5 days, results in those days) | 27,872 | +0.21% (1.8) | +0.02% (0.4) | +0.01% (0.3) |
| Bad results (down 5% or more in 5 days, results in those days) | 21,105 | +0.26% (1.8) | 0.00% (-0.0) | -0.07% (-1.1) |
| Results due within 5 days | 108,950 | +0.33% (4.1) | +0.11% (3.3) | +0.11% (3.4) |
| **The year's losers** (down 20% or more), bought in the last 5 trading days of the year | 5,000 | +1.72% (2.5) | +1.06% (5.0) | +0.84% (5.3) |
| &nbsp;&nbsp;of these: already up 5% or more in 5 days, or RSI(14) above 70 | 427 | +0.31% (0.2) | +0.55% (1.2) | +0.42% (1.4) |

| Hong Kong | cases | average after costs | extra | alike |
|---|---|---|---|---|
| Every stock, every day | 1,350,849 | -0.52% (-7.0) | 0.00% (0.5) |  |
| **Short dip in a strong, rising stock** (RSI(2) under 5, uptrend, stronger than 70% of its market) | 14,142 | -0.43% (-3.0) | +0.17% (2.4) | +0.19% (3.2) |
| The same dip without an uptrend | 76,502 | -0.68% (-5.0) | -0.11% (-3.4) | -0.10% (-3.3) |
| Fell 5% or more in 5 days | 199,628 | -0.57% (-4.2) | -0.09% (-2.6) | -0.04% (-2.0) |
| RSI(14) under 30 | 61,893 | -0.44% (-2.5) | 0.00% (0.1) | +0.03% (0.7) |
| Below the lower Bollinger band | 72,127 | -0.70% (-4.5) | -0.12% (-4.0) | -0.11% (-4.2) |
| **Breakout** from a quiet spell to a new 50-day high, on at least 1.5 times the usual volume | 1,417 | -0.26% (-1.4) | +0.12% (0.9) | +0.12% (0.9) |
| The same on at least 3 times the usual volume | 554 | +0.01% (0.0) | +0.38% (1.9) | +0.33% (1.7) |
| New 52-week high | 17,927 | -0.45% (-3.6) | +0.06% (0.8) | +0.07% (1.0) |
| Strongest 10% of the last 12 months | 124,396 | -0.46% (-5.0) | +0.05% (1.0) | +0.12% (2.8) |
| Up 8% or more in 5 days | 109,150 | -0.56% (-3.9) | -0.12% (-2.5) | -0.07% (-2.0) |
| **Good results** (up 5% or more in 5 days, results in those days) | 12,584 | -0.13% (-0.5) | +0.28% (3.6) | +0.30% (4.1) |
| Bad results (down 5% or more in 5 days, results in those days) | 10,569 | -0.61% (-2.1) | -0.21% (-2.6) | -0.25% (-3.5) |
| Results due within 5 days | 56,187 | -0.24% (-1.6) | +0.32% (7.8) | +0.31% (7.8) |
| **The year's losers** (down 20% or more), bought in the last 5 trading days of the year | not there in this market | | | |

- **"It fell a lot, so it must bounce" did not work** in either market: against equally jumpy stocks the big fallers were level (US) or
  slightly worse (Hong Kong). The famous "oversold" readings (RSI under 30, the lower Bollinger band) added nothing.
- **The dip in a strong stock worked in both markets**, a small edge. The same dip without an uptrend did not.
- **The year's losers around New Year** are the strongest pattern, in the US only: in 10 of 13 years they beat similar shares. The likely reason is
  tax: people sell losers in December to pay less tax, and that pressure ends with the year. Hong Kong has no capital-gains tax, and the effect is not there.
  The rebound is mostly gone once a loser has already jumped: the 427 cases that were up 5% or more in 5 days (or had an RSI(14) above 70)
  ended with a gain in 51% of the cases (all losers: 63%), and 17% of them touched -8% (all losers: 8%). In 8 of 13 years they still did
  better after costs than the others, so this is a pattern of the average, not of every year. Since December 23 the bonus fades for them.

## Second check: the test repeated by a separate program

A helper that had only the written rules, not our program, wrote its own program and ran the history of the **first version (December 22
2026)** again. On the last day of the data, 1,395 of 1,438 securities got exactly the same score in both programs, 42 differed by one point and
one by 13 (its price series has a missing day, which the two programs treat differently). The history gave nearly the same trades and results:

| First version | trades, ours | trades, second program | average after costs, ours | second program | extra, ours | second program |
|---|---|---|---|---|---|---|
| United States, 2020-2026, held-out: Buy (70-100) | 6,081 | 6,070 | +1.09% | +1.09% | +0.77% | +0.77% |
| United States, 2020-2026, held-out: Watch (60-69) | 92,510 | 92,107 | +0.21% | +0.20% | +0.02% | +0.02% |
| United States, 2020-2026, held-out: 10 highest of each day | 17,510 | 17,245 | +0.31% | +0.32% | +0.14% | +0.15% |
| United States, all years: Buy (70-100) | 18,396 | 18,360 | +0.59% | +0.59% | +0.40% | +0.40% |
| United States, all years: Watch (60-69) | 136,663 | 136,071 | +0.22% | +0.22% | +0.03% | +0.03% |
| United States, all years: 10 highest of each day | 30,090 | 29,644 | +0.23% | +0.24% | +0.07% | +0.09% |
| Hong Kong, 2020-2026, held-out: Buy (70-100) | 43 | 48 | +0.10% | +0.46% | -1.02% | -0.77% |
| Hong Kong, 2020-2026, held-out: Watch (60-69) | 26,675 | 26,856 | -0.28% | -0.27% | +0.19% | +0.19% |
| Hong Kong, 2020-2026, held-out: 10 highest of each day | 17,072 | 16,911 | -0.43% | -0.44% | +0.09% | +0.08% |
| Hong Kong, all years: Buy (70-100) | 496 | 496 | +0.50% | +0.55% | +0.20% | +0.23% |
| Hong Kong, all years: Watch (60-69) | 45,999 | 46,163 | -0.10% | -0.09% | +0.22% | +0.23% |
| Hong Kong, all years: 10 highest of each day | 29,372 | 29,120 | -0.38% | -0.38% | +0.12% | +0.12% |

So the program did what the rules said. But the helper also found **weaknesses in the rules**, and they were real. What was changed on December 23:

| Weakness found | What was wrong | Change |
|---|---|---|
| "95% sure" was not 95% | the standard error of each sign had been shrunk together with the sign | the full standard error counts; far fewer Buys (8,868 instead of 18,396 over all years) |
| Hong Kong's promised average was too rosy | -0.36% promised in 2020-2026, -0.54% came true | the index average is now the smaller of two: its whole history, or the years since 2003; now about -0.42% promised, still about 0.1 points too rosy |
| Unknown counted as good | no results date, or filings not read, counted as "none" | an unknown results date earns no safety points and blocks a Buy; filings not read block a Buy |
| Hong Kong's Buy label | 42 Buys, worse than the average stock | no Buy label in Hong Kong |
| One label for two different things | the year's losers carried the average, ordinary dips had to prove nothing | every kind of moment needs its own record |
| The year's losers that had already jumped kept the full 30 points | a check of the finished answer found names on the list that were up 15% in 5 days | the bonus and its part of the average fade as the price runs up; 51 fewer US Buys in the held-out years, same average |
| Checked news missed analysts' downgrades | a quick search said "nothing found" for names such as Netflix, Cheniere and CSX | the names near the top were searched again, more thoroughly; 16 scores changed by 2 to 5 points |

Our own stress test then showed one more: with the full standard errors, the ordinary dips of the first corrected version **lost money in the held-out years** (986 trades,
-0.12% after costs), because every sign counted the same percentage for calm and for jumpy stocks. Measured in typical days' moves, the
promised results fit calm, middle and jumpy stocks better in both markets (misfit US 33.9 instead of 44.2, Hong Kong 55.4 instead of 70.0; the test
and its rule were fixed before looking). With that change the dips pass, narrowly. It is the second form of the model that was tried; a third attempt would be luck hunting.

## Limits you should know

1. 24 kinds of moments and two forms of the model were tried, and the points were set after looking at all years. The held-out years use only averages, effects
   and chances of the years before, but the rules themselves were chosen with everything in view, so expect less than the tables show.
2. Only securities listed today are in the data. Companies that failed or were taken over are missing, which makes the results look a
   little better than they were (about 0.07% a week for US stocks).
3. The history tables use closing prices without dividends added back (a small error, mostly for funds and high payers).
4. News can move a price past the stop overnight: the loss can be larger than planned. A stop and a target also lower the average result (they limit single losses).
5. Many of the best trades fall on a few days around New Year. The year's losers beat similar shares in 10 of 13 years, but by little in the last two.
6. On an ex-dividend day the closing score counts the dividend as a small fall until the next day, because the source reports it a day late; the score during the day corrects for it.
7. The score was written and tested by the site's own program. A second program, written only from the rules, repeated the first version (see "Second check").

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
- `engine/headlines.py`: reads the two news feeds (analysts' actions, bad news by key words, results dates); `engine/newsfeed.py`: the news and video lists;
  `scripts/news_rules.js` counts, `site/newsmath.js` holds the formula, `site/news_words.json` the word lists
- `engine/data/filings.py`: official news and Hong Kong dividend forms
- `engine/data/prices.py` (`keep_known_days`): Yahoo's daily history loses Hong Kong fund days it already had; the nightly update
  keeps them from the previous download. `engine/data/hk_quotes.json`: HKEX's official fund prices of December 18 and 21, 2026, when
  Yahoo's were wrong or missing, and the official factors of days before the archive. HKEX's own daily file is asked for every night (`engine/data/hkex.py`) and kept in the `data` branch (`hk_market/`, since
  December 8, 2026); its site refused GitHub's computers on December 22, 2026 and has answered since
- `site/tomorrow.js`, `site/nextclose.js`, `scripts/tomorrow.js`: the predicted next close; `scripts/check_quick.py`, `scripts/second_prices.py`: the second calculation and the second price source
- `site/movepace.js`, `site/pacebox.js`, `scripts/sudden_moves.json`: sudden moves and how fast a name rises and drops
- `tests/test_quick_grade.py`, `tests/test_movepace.py`: the tests
- `scripts/live_grades.js`, `scripts/live_keeper.py`, `scripts/live_prices.py`, `scripts/live_news.py`: the score during the day (prices, official news, scores) every 5 minutes; `site/livescore.js`: which score is the current one and everything the page says about it
- `scripts/quick_midday.json`: the test of scores during the day; made by `scripts/research/midday.py`
- `docs/RANKING_100_SITES.md`: how other websites rank stocks and funds
