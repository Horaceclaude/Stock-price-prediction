# Stock Price Prediction: US & Hong Kong

A website that analyzes every covered US and Hong Kong stock and the most traded **ETFs** with **90 equations
from bank and regulatory standards, university quantitative-finance courses and published research**. For each stock
or ETF it gives:

- **written for complete beginners**: every page opens with *The short answer* (keep it for a year? quick trade? borrow
  to buy it? how bumpy?) with traffic lights and money examples, a report card of A-F grades, Morningstar-style value
  stars with a margin of safety, a plain-English meaning for every equation's result, and a step-by-step guide to
  investing the way professionals do (including what paid "AI prediction" sites really show and why top investors earn
  so much);
- a **"Learn the math" school**: 29 step-by-step lessons covering all 90 equations. Each one states the question,
  explains the formula symbol by symbol, works it through with the real numbers of the stock or fund you pick, offers a
  calculator (Black-Scholes, Kelly, Basel traffic light, deflated Sharpe, DCF sensitivity, a 2,000-path Monte Carlo
  and more), names the banks and funds that use it, and ends with a check-yourself question. The last lesson walks
  through a whole analysis the way an investment-bank analyst does, with a valuation "football field" chart;
- a **beginner slide deck**, [docs/Investing-from-Zero.pptx](docs/Investing-from-Zero.pptx) (323 slides, for complete
  beginners) in 9 parts:
  - why investing confuses people, with 10 confusing things and 10 common mistakes, why people make them and what to do instead;
  - what stocks, ETFs, indexes and dividends really are, how to stay safe and how buying works;
  - a tour of the website with real screenshots;
  - how to read the price chart: every setting and indicator, with candle drawings, a quiz and a 60-second routine;
  - every function of the website, one slide each, including the quick-trade score with its 5 parts, the 5 checks before you buy, the Reality check and the When-to-sell tool;
  - a full worked example and a checklist;
  - a dictionary of 125 professional terms, each with an example, why it confuses people and the usual mistake, and an A-Z index;
- a **"Quick trades" page**: is now a good moment to buy for up to a week? Every stock and ETF ranked by one score, with its price,
  "can it rise or drop in a week?" (each stock's own chances to end 3% or more higher, 3% or more lower or in between, and how far 8 out of 10 move),
  what is happening now, how low it is, a target price range, the chance of reaching it before the stop-loss, reward-to-risk, the
  average result after costs and one label. It also shows how past scores really did, and which famous signals worked in 11 years
  of prices and which didn't. A second view keeps the older 1-day, 3-day and 1-week outlook (built nightly into `data/quick.json`),
  next to how close to a coin flip that model was in its own out-of-sample tests;
- a **short-term model rank (0-100, Eq 90) that changes every trading day**: each night the next-day, 3-day and 1-week
  models are re-trained, tested on years they had not seen, and blended with weights from that test (no rank when none
  passed), with a live track record from a nightly archive (`store/quick_scores` on the data branch). It is
  not a rating of its own: the quick-trade score uses it only as a small correction of its average result (under 0.1%). How
  it works and its limits: `docs/QUICK_SCORE_AND_LIVE_PRICES.md`;
- **every text in two wordings, Pro and Plain**: one switch at the top of every page (remembered in the browser). *Pro* uses
  the exact trading and finance terms; *Plain* says the same in everyday words, with small examples. Numbers, scores,
  labels and formulas are the same in both. `site/lang.js` is the switch, `site/words.js` puts the nightly engine's own
  sentences into both wordings, and `tests/test_wording.py` checks that no text is left with one version only and that
  both versions carry the same numbers;
- **live prices every 5 minutes in trading hours**, every 10 in the US pre-market and after hours (`.github/workflows/live.yml`,
  `scripts/live_keeper.py`, `scripts/live_prices.py`): every security's latest price and today's 5-minute bars go to
  the branch `live`, which charts, stock pages, the rankings and Quick trades read straight from GitHub and refresh
  by themselves (delayed; Hong Kong by at least 15 minutes). After every refresh the same job reads the newest official
  company news and works out **every quick-trade score again** (`scripts/live_news.py`, `scripts/live_grades.js`): score, label,
  target range, stop, what changed since the update before, new and lost Buys, and a small chart of the day's scores, with snapshots at the Hong
  Kong lunch break and at noon in New York. A security without a fresh price is marked "not updated", never guessed. It also starts the full update right after each
  market closes (16:40 HKT, 16:25 New York time; on half days 12:40 and 13:25): scores, tables and charts first (about an hour), then that market's
  company data;
- a **backtest of the older Quick trades ranking** (research, not on the site): `docs/QUICK_TRADES_BACKTEST.md`, made by
  `scripts/backtest_quick.py` on GitHub ("Backtest quick trades" workflow) with the nightly run's saved prices;
- a **"YouTube & news" page**: about four times a day, weekends included (with the nightly run and by itself at
  05:41, 11:41 and 17:41 UTC, plus weekend evenings, in `.github/workflows/news.yml`; no AI involved), the site reads the public feeds of 9 financial-news feeds (MarketWatch, the Wall
  Street Journal, Bloomberg, the Financial Times, RTHK and the South China Morning Post: headlines and the newsroom's own
  summaries, with stricter rules that count only analyst calls such as upgrades, downgrades and price-target changes)
  and of 15 professional YouTube channels
  (Goldman Sachs, Morgan Stanley, J.P. Morgan Asset Management, Morningstar, Professor Aswath Damodaran, Patrick Boyle,
  Ben Felix, The Plain Bagel, Bloomberg, CNBC, CNBC International, Yahoo Finance, the Financial Times, the Wall
  Street Journal and, for Hong Kong in Chinese, etnet 經濟通), finds the stocks and ETFs each new video talks about, reads the tone of the sentence that mentions
  them and any stated value ("worth $650"), and shows it next to the site's own rating: *worth a closer look* when the
  experts and the site's numbers agree, *careful* when they disagree. The page (and a card on the home page) lists every
  buy and sell call of the last 30 days with the source's exact words (call words in bold) and, for each one, **why the site agrees or not** in plain words
  (which of its six score parts are weak, the gap between the expert's stated value and the site's, red flags), plus
  an explanation of why the experts' favorite fast growers often score "Reduce" here. Every mention is archived so a
  record of what happened afterward (versus the market, after 1 and 3 months) builds up per channel. "Buy below $430" counts as a
  buy call only once the price is there;
- a **"Think like a pro" page**: what the tracked channels and newsrooms actually talk about (a running tally of 15
  topics, counted with fixed English and Chinese word lists on the archived exact words, each video or article once
  per topic), what published research says about relying on analysts, TV picks, finfluencers, fund managers and day
  trading (with links to the papers), why professionals are good (their process) and where they slip, and how the
  site copies and improves on that process. On every stock page, **"How a pro would check it"** applies the
  professionals' checklist with the site's own numbers: growth, profits, return on capital vs its cost, **what growth
  the price already assumes** (a reverse DCF: the same value-driver model solved for the starting growth that equals
  today's price), cheap or dear vs the typical stock, survival (Altman, Merton), trustworthy accounts (Piotroski,
  Beneish), dilution, trend (50/200-day averages, 52-week high, momentum), the next results date, the possible loss,
  a bear/base/bull case from the simulated paths, "what would change the view", and the experts' calls **weighted by
  each source's measured record** (beta-binomial accuracy with 20 pseudo-calls at 50%, combined as naive-Bayes
  log-odds, so unproven sources don't move the odds);
- **bank-standard risk models**: Merton/Moody's KMV distance to default, Federal Reserve-style historical stress tests,
  Basel FRTB 97.5% 10-day Expected Shortfall and a Barra-style market vs company-specific risk split; every equation
  is labeled as a bank/industry standard, advanced research, an accuracy test or a simple baseline;
- **short-term outlooks first** (next day, 3 days, 1 week, 1 month), *after trading costs*: typical move, 80% range,
  1-in-20 loss, chance of a gain, with an **honest out-of-sample accuracy test** of the ranges (models fitted on
  older prices, scored on days they never saw, weighted by QLIKE loss);
- a **leverage check** for people who borrow to invest: for the leverage, loan rate and maintenance margin you enter,
  the chance of a margin call and of losing everything before you sell (from each simulated path's lowest point),
  the interest cost, the highest leverage with at most a 1-in-100 chance of a margin call, a Kelly check, and the
  biggest overnight price gaps;
- **ETFs** (84 widely traded US ETFs and the most traded Hong Kong ETFs, including leveraged & inverse products):
  priced with their own beta, their own scorecard (trend, risk, cost & structure, forecast), the daily-reset
  "volatility decay" of leveraged and inverse funds, and Hong Kong's finer ETF price steps and stamp-duty exemption;
- a **1-year forecast**: expected return, median target price, 50/80/95% price ranges, probability of a gain;
- a **score out of 100** with a written rubric, and a rating (Strong Buy / Buy / Hold / Reduce / Avoid);
- a **suggested position size** (how much to buy) for your portfolio value, holding period and risk profile;
- **short-term outlooks** (next day, 3 days, 1 week, 1 month) reported *after trading costs*, with their measured accuracy;
- an **"Invest my money"** page: type an amount (USD for US, HKD for Hong Kong) and choose stocks, ETFs or both to get a
  diversified list of what to buy, rounded to whole shares / board lots, with the expected result and the bad-case
  loss (leveraged and inverse ETFs are never suggested). It starts with cash allowed, keeps the buying fees aside, names the day of its
  prices, and for plans of up to a week shows the quick-trade label of every name;
- a fair value from discounted cash flow, residual income, dividend discount and peer multiples, with **two value methods
  the visitor chooses between**: *Cautious* (the default: 3-year median cash flow, growth fading from year 1) and
  *Growth-friendly* (latest year's cash flow, recent sales growth kept for 5 years, a calmer discount rate, next year's
  profits), which is closer to how analysts value fast growers; the choice changes the value points, score, rating and
  Invest my money plans on every page;
- a **professional price chart** on every stock page: 1 day, 3 days and 5 days of 5-minute bars, then 1 month to the
  whole history; candles, bars, line, area, baseline or Heikin Ashi; volume, moving averages, Bollinger bands, VWAP,
  RSI, MACD, Stochastic, ATR and on-balance volume; comparison with the S&P 500 or Hang Seng Index from the same
  starting close; log scale; dividend and results markers; red-for-up colors as an option (drawn with TradingView
  Lightweight Charts, Apache-2.0);
- a **price simulator** on every stock page: thousands of possible price paths for 1 day, 3 days, 1 week, 1 month or
  1 year, run in your browser with the same models as the forecasts; the chance of ending above a target or below a
  stop, of touching either along the way, which comes first, the "expected move", the worst drop along the way and
  the result on an amount after costs, with a volatility box for what-ifs. Which features were taken from 120 charting
  and 118 simulation platforms, one by one, is in `docs/CHARTS_AND_SIMULATION_RESEARCH.md`;
- **Quick-trade score** for every stock and ETF, out of 100 (higher is always better): is now a good moment for a trade of up to a
  week? Five parts that only add points: the moment (30: a short dip in a strong rising stock, a breakout, good results), strength
  against the whole market (20), chance and size of a gain after costs (20), news (10) and safety (20, most of it for a low chance of a sudden drop). The chances come
  from replaying the same trade (buy at the next open, a stop just under the nearest support, a target 1 to 2 typical days up,
  5 trading days at most) on every stock and fund since 2015. The label comes only from the score: Buy 65-100, Watch 60-64,
  Avoid 0-59 ("no quick trade now"). Where past trades with 60 to 64 points made no money after costs, the table "Past results" above
  the list says so once (Hong Kong: not proven). A kind of stock gets the word Buy only after its scores earned it on older years that played no part in finding the rule: US stocks have, at most 6 a day (the names with enough points that rose most over 12 months;
  2000-2014: 14,728 trades, 65% gains, +0.19% on average after costs), funds and Hong Kong have not. Names that are likely to drop 3% or more in one day (chance above 40% within 5 trading days, or 4 such days in the last 20) stop at 59 points and are left out of the list. A Buy also needs a known date of the next results that is not within the week and no bad company news. It is sold in
  the way that was tested: at the close of the first day above its 5-day average, at the latest on the 5th day, with an emergency stop far below. It is never forced. The score follows the market every 5 minutes during the day.
  The table "Reality check" shows how many people would have lost money by following the page for a year, and "Before you buy" lists the checks that would have protected them.
  Method, tests and limits: `docs/QUICK_TRADE_GRADE.md`; how 116 other websites rank: `docs/RANKING_100_SITES.md`.
- **Rise speed vs. drop speed** for every stock and ETF: how far it moves on a typical rising and falling day, and the chances of a sudden rise and a sudden drop (3% or more in one day) within 5 trading days, tested on past years; with the
  causes of all 486,000 sudden moves of stocks since 2016.
- **Predicted next closing price** for every stock and ETF, with the range that should hold it 8 times out of 10 and the chance of a higher close, tested on almost 4 million past forecasts and compared with the real close
  every day. In the US it is close to a coin flip from the last close alone; the page says so.
- **Every quick-trade number is worked out twice**, by two programs written apart, at every update; closing prices are compared with a second source. A name with a number that doesn't agree loses its score.
- **Official company news, read every night and three times a day** for every stock: SEC filings and HKEXnews announcements
  (results, new shares, investigations, takeovers, buybacks) and Hong Kong ex-dividend dates from the exchange's dividend forms.
- **Hong Kong prices that don't get lost**: the free price source drops days of Hong Kong funds it already had; the nightly update
  keeps them. The wrong fund prices of December 18 and 21, 2026 were replaced by the exchange's official ones.
- **Your own trading costs**: position size, minimum commission per order, brokerage rate, and exchange fees with
  stamp duty, in the Short-term outlook and the Price simulator. The expected result after costs, the chance of a gain,
  the exact break-even sell price and the minimum gain needed are worked out again in whole board lots. The defaults are the
  site's published assumptions, and the When-to-sell tool uses the same settings (site/fees.js).
- **Honest labels everywhere** (audit of December 2026, docs/AUDIT_2026-12.md):
  - Prices are shown to each stock's price step (HK$0.005 steps: 2.205), with the official close or delayed quote named.
  - Moving averages carry their bar ("SMA 50 (5m)").
  - Volatility is called total and given a period.
  - One quick-trade rating only (score and label); the short-term model rank is a small input of it, not a
    second rating.
  - Low-liquidity stocks get a badge.
  - Checklist items with missing figures are never ticked.
  - Hong Kong interim results are read from the HKEX announcements.
  - Win rates from fewer than 20 results are not shown.
- **When to sell** on every stock page, made for quick trades (next day, 3 days, 1 week, 2 weeks, 1 month; also 3, 6
  and 12 months): type how many shares you hold (or the amount), what you paid and, if you like, when you bought. It
  tries seven plans on the same thousands of futures: sell now, keep until the end, stop-loss, take-profit, both,
  trailing stop, and half at the take-profit then trailing. It shows how often each plan sells, the average, middle
  and 1-in-20 bad result after selling costs, and how often it sells too early. It also shows the bad case in the
  stock's worst month (or year) of the last 5 years, the average on every start day of the real history, and what each
  plan would already have done since your buy date. Orders fill as they really do: a stop or take-profit fills when
  the price touches it during the day, and at the open when the price gaps past it (Brownian-bridge highs and lows
  around the site's own short-term model, with the overnight share of each stock's variance). An accuracy check rebuilds
  the chances for every past day and compares them with what really happened. It never names a best day to sell;
  your numbers stay in your browser. Details and test results: `docs/WHEN_TO_SELL.md`;
- every equation's result for that stock, plus the model's own out-of-sample track record.

It runs **without API keys and without Claude/AI after it is built**. A scheduled GitHub Actions job
(free for public repositories) downloads public data each weeknight, runs plain numerical Python, and
publishes a static site on GitHub Pages.

> Educational quantitative model, **not investment advice**. No model predicts prices exactly; the site
> shows probabilities and states each forecast's uncertainty and track record.

**It runs without anyone, and without any AI.** What happens when, how late the data is, what the programs do when something breaks, and
what still gets old with time: `docs/RUNS_BY_ITSELF.md`.

## One-time setup (about 5 minutes)

1. **Enable GitHub Pages**: repository *Settings → Pages → Build and deployment → Source: GitHub Actions*.
2. **SEC contact email** (needed for the official US financial statements, insider trades and 10-K text):
   *Settings → Secrets and variables → Actions → Secrets → New repository secret*,
   name `SEC_CONTACT_EMAIL`, value = an email you are happy to send to sec.gov (it goes only in the request
   header the SEC requires). Use a **secret**: GitHub hides it in the job logs. A *variable* of the same name works
   too, but its value is printed in the logs, and the logs of a public repository can be read by anyone signed in to
   GitHub. Without the address, US stocks fall back to Yahoo's fundamentals and a built-in list of 121 large US companies.
3. **First run**: *Actions → Full update (after each market closes) → Run workflow* (phase `phase1`), then
   *Actions → Live prices → Run workflow*. The live job keeps itself running on weekdays and starts the full update
   after each close. The site appears at `https://<your-user>.github.io/<repo>/`.
4. Optional: repository variable `UNIVERSE_PHASE` = `all` to cover every listed stock instead of the
   largest ~500 per market. The job works through the list over several nights (oldest data first).

## How it works

```
download (polite, cached) → point-in-time monthly panel → per-market models (walk-forward tested)
   → per-stock analysis (valuation, volatility, regimes, jumps) → Black-Litterman → Monte Carlo
   → scorecard, rating, position size → static JSON + website
```

| Step | What happens | Equations |
|---|---|---|
| Data checks | returns, unit-root test, variance ratio | 1-3 |
| Fair value | FCFF, WACC, DCF, Gordon/DDM, residual income, DuPont, multiples, ROE fade, earnings forecast, implied cost of capital | 4-10, 37-39 |
| Quality | Piotroski F, Altman Z, Beneish M, SUE, accruals, gross profitability | 11-14, 42-43 |
| Risk & return | beta, CAPM, Fama-French 5 + momentum, implied ERP, country risk premium | 15-18, 40-41 |
| Volatility & time series | ARIMA, GARCH, GJR-GARCH, EWMA, Kalman, OU, Student-t, EVT, regime switching, Yang-Zhang, HAR | 19-24, 44-48 |
| Price paths & risk | GBM, Merton jumps, Black-Scholes implied vol, Monte Carlo, VaR/ES, Sharpe/Sortino | 25-30 |
| Signals | Amihud, reversal, IVOL, report tone, Lazy Prices, insider buying, short selling | 34-36, 49-52 |
| Combination | Black-Litterman, elastic net, IC, Fama-MacBeth, boosted trees, Bates-Granger | 31-32, 53-56 |
| Honesty checks | OOS R², Diebold-Mariano, Kupiec, pinball loss, deflated Sharpe, Newey-West | 33, 57-60 |
| Position size | Bayesian fractional Kelly, expected-shortfall risk budget | 61-62 |
| Short term & costs | Corwin-Schultz spread + fee/stamp-duty cost model, MAX effect, 52-week high; 1-day/3-day/1-week/1-month forecasts | 63-65 |
| Machine learning | Neural network (NN3), weighted only by out-of-sample accuracy | 66 |
| Portfolio ("Invest my money") | Ledoit-Wolf correlations, constrained fractional-Kelly optimization, risk contributions, correlated Monte Carlo, HHI | 67-71 |
| Short term & leverage | overnight vs daytime returns, sector momentum, seasonality, issuance, growth, results calendar, QLIKE-tested volatility combination, margin-call probability, leveraged-ETF decay, time-series momentum, filtered historical simulation | 72-82 |
| Bank-standard risk | Merton/KMV distance to default, historical stress tests (CCAR style), Basel FRTB expected shortfall, factor risk split (Barra style) | 83-86 |

The full list with formulas, reasons and sources is on the site's **Method & equations** page
(`site/equations.js`) and in `engine/equations/`.

**Anti-overfitting rules.** A signal is used only if its information coefficient has a Newey-West
t-statistic above 3 inside the training window (Harvey, Liu & Zhu 2016) *and* points in the direction published
research found (an economic prior fixed in advance). Company size and trading volume are never used: with free
data the panel is today's companies followed back in time, so those signals mostly measure **survivorship bias**
(firms that were small or thinly traded then and are large now must have done well). Models are tested walk-forward:
for each test year they only see data that was public before it. Each view's weight in the final
forecast is its measured out-of-sample calibration, so a model that does not work gets ~0 weight.
The long-short backtest is reported with a deflated Sharpe ratio.

**Valuation safeguards.** Cost of equity is at least the risk-free rate + 3%; DCF terminal growth stays
at least 3 points below the discount rate; residual income is skipped when book value is too small to anchor
a value (e.g. heavy buybacks); the dividend model is used only when dividends are 40-100% of earnings; fair
value is scored relative to each market's median gap, so persistent market-wide discounts don't earn points.

## Expert videos: how it works and how to change the channels

The channels are listed in `expert_channels.json` with who the people are and why they are included. To add one, copy
an entry and put in the channel's id (the `UC...` part of `https://www.youtube.com/channel/UC...`). The nightly job
reads only YouTube's public feed for each channel (`https://www.youtube.com/feeds/videos.xml?channel_id=...`): titles,
descriptions, dates and view counts. It does not download videos, audio or transcripts (YouTube's terms don't allow
that, and its official API lets only channel owners download captions). Tone is read by fixed word rules, not by AI,
so it can be wrong; most videos are news rather than calls. Chinese titles and descriptions are read too (the Hong
Kong channel, etnet 經濟通): HKEX's official Chinese names and the usual press nicknames (騰訊, 新地, 潤地), Chinese
and Cantonese advice words (推介, 增持, 值博 / 減持, 看淡, 不宜沾, with 唔好買 as negative) and target prices
(首望40元, compared with today's HKD price). Shows paid for by a sponsor (特約) are skipped, and so are ETF picks when
a guest comes from the fund house that issues them. A guest's employer ("— Liz Ann Sonders, Charles Schwab"),
a bank's research on another stock ("JPMorgan's note on Nvidia"), comparisons ("the Goldman Sachs of Turkey") and a
channel's own company don't count as mentions. Every night each saved mention is checked again against its stored
quote with the current rules, so a fix to the rules also cleans up older records. A security is listed as *worth a
closer look* only when the experts sound positive **and** the site's own tested numbers rate it Buy or Strong Buy.

## Data sources (all free, no keys)

| Data | Source |
|---|---|
| Daily prices, dividends, HK/US fundamentals (fallback) | Yahoo Finance public chart & fundamentals endpoints |
| US statements (exact filing dates), insider trades, 10-K text | SEC EDGAR |
| HK results announcements (release times, text, older statements) | HKEXnews |
| HK board lots, short-selling turnover, stock-option implied volatility, director dealings, Chinese names | HKEX |
| HK short positions | SFC aggregated reportable short positions |
| US short volume | FINRA Reg SHO daily files |
| Factors | Kenneth French Data Library (US daily; Asia Pacific ex Japan monthly) |
| Risk-free rates | US Treasury, HKMA open API |
| Country risk premiums | Damodaran |
| Expert videos (titles and descriptions) | YouTube public channel feeds |
| US analysts' ratings and target prices, bad company news (headlines and summaries) | public news feeds of Defense World and Investing.com |
| General financial news (headlines) | 9 public newsroom feeds (list in `news_feeds.json`) |
| News and videos per stock and fund, 30 days | GDELT's open article list, public feeds of newsrooms, press-release services and official bodies, YouTube channel feeds (`docs/NEWS_AND_VIDEOS.md`) |

The client identifies itself honestly, paces requests, backs off when a site refuses, and stops calling
it for the rest of the run after repeated refusals. Stocks whose data could not be refreshed keep their last
data and are labeled as stale. Missing data switches equations off for that stock rather than guessing.

**Known limits.** Free data has no prices for delisted stocks, so the 1-year ranking model's backtest is
survivorship-biased and should be read as an upper bound (the site says so next to the results). US option
data is not available without a key (implied volatility is used for HK stocks with listed options only).
Some HK report PDFs cannot be parsed; parsed history is used only if it matches Yahoo within 3%.
Yahoo may rate-limit; live prices then come from the backup source (Tencent), and affected daily data is marked stale until the next run.

## Run locally

```bash
pip install -r requirements.txt
python -m pytest -q
SEC_CONTACT_EMAIL=you@example.com python -m engine.run --phase test --budget-minutes 30
python -m http.server -d build 8000   # open http://localhost:8000
```

## Project layout

```
engine/equations/   the 90 equations (pure functions, unit-tested in tests/)
engine/data/        downloaders: Yahoo, SEC, HKEX/HKEXnews, SFC, FINRA, Treasury, HKMA, Ken French, Damodaran
engine/pipeline/    collect → panel → models → analyze → score (charts.py writes the chart and simulator data)
engine/run.py       the nightly job
site/               the static website (reads build/data/*.json); chart.js, indicators.js, sim.js and simcore.js
                    draw the price chart and run the simulator in the browser; sell.js and sellcore.js are the
                    "When to sell" tool; brief.js the Trading Signals Brief card; quickgrade.js and quicktrade.js the quick-trade score, livescore.js the scores during the day,
                    news.js the news and video list with "Copy all", newsbox.js the news formula with its word lists,
                    calendar.js trading days and half days; metrics.js (price steps, volatility, liquidity) and fees.js (trading
                    costs, break-even) are shared by every card; vendor/ holds Lightweight Charts
scripts/            quick_grades.js scores every security at each deploy, live_grades.js every 5 minutes during the day;
                    quick_stats.json and quick_midday.json hold the history tests, made by
                    scripts/research/; news_rules.js counts the news by fixed rules and site/newsmath.js
                    turns the counts into points (no AI); news_log.py records the counts every day;
                    search_names.py writes the other names people type in the search (data/names.json)
.github/workflows/  full update (after each close), live prices (every 5 minutes, keeps itself running), news, tests
```
