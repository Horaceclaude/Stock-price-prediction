# When to sell

Every stock page has a **When to sell** card, made first for quick trades. You type how many shares you hold (or
the amount), what you paid and, if you like, the date you bought. It compares sell plans on the same thousands of
possible futures and on the stock's real past, and shows how each plan tends to end. It never names one best moment
to sell, because nobody can know that. It shows the trade-offs so you can choose a plan whose bad case you can live
with. Everything runs in your browser (`site/sell.js`, `site/sellcore.js`), and what you type stays in your browser.

## What you type

| Box | What it is | If you leave it |
|---|---|---|
| Shares you hold, or the amount | your position (the amount is turned into shares at the latest price) | about 10,000 in the stock's currency (one board lot or more in Hong Kong) |
| Price you paid | per share | today's price, which means "if I buy now" |
| Date you bought | used for what the plans would already have done, and for the US one-year tax date | nothing from the past is shown |
| Stop-loss, take-profit, trailing stop (%) | the levels of the plans | set from the stock's own typical move: 1 typical week (quick trades) or 3 months (longer); stop and trailing stop = 1 typical move, take-profit = 1.5 |
| Measure the % from | the price you paid, or today's price | the price you paid |
| Most you'd accept losing (%) | your limit, after costs | 10% |

The periods are **next day, 3 days, 1 week, 2 weeks and 1 month**, plus 3 months, 6 months and 1 year under "Longer".

## The plans

1. **Sell now**: what you get today after costs, for comparison.
2. **Keep until the end**: sell at the last close of the period.
3. **Stop-loss**: sell if the price falls to the stop level.
4. **Take-profit**: sell if the price rises to the take-profit level (a limit order).
5. **Stop-loss + take-profit**: both orders at once; whichever is reached first sells.
6. **Trailing stop**: the stop rises with the highest price since you bought.
7. **Half at take-profit, rest trailing**: sell half at the take-profit level, then keep the other half with the trailing stop.

## Where the futures come from

- **This site's model** (the default):
  - **1 day to 1 month:** the same short-term model as the page's forecasts (`site/simcore.js`, filtered historical simulation). It uses today's volatility, which rises after big moves, and the stock's own past daily shocks, centred on the site's short-term forecast.
  - **3 months to a year:** the 1-year model (GJR-GARCH-t with jumps and calm and stressed regimes).
  - **Checked against the engine:** for VOO with 20,000 paths, the 1-in-20 low and high prices match the engine's own forecast:

    | Period | Low, tool vs engine | High, tool vs engine |
    |---|---|---|
    | Next day | 658.11 vs 658.26 | 682.06 vs 682.00 |
    | 1 week | 642.16 vs 642.53 | 696.31 vs 695.75 |
    | 1 month | 614.57 vs 616.01 | 720.67 vs 718.79 |

    Tencent (0700), next day: 331.57 vs 331.40 and 351.65 vs 351.36.
- **Real days:** whole real trading days of the stock's last 5 years, drawn at random. Each day keeps its own opening gap, high, low and close.
- **Bad-stretch test:** only the real days of the stock's worst month (for 1 day to 1 month) or worst year (for longer) in those 5 years, drawn in random order. This is the pessimistic case.

## How orders fill

Real orders don't wait for the close, so the tool doesn't either.

- **Each simulated day** gets an opening gap, a high and a low:
  - The gap carries the stock's own measured overnight share of the day's variance, about 35–40% for most stocks (`short_term.gaps.share_of_variance`).
  - The high and low are drawn from the Brownian bridge between the open and the close. That is the exact law of a random walk's extremes, the same correction barrier-option pricing uses.
- **A stop-loss** fills at its level when the day's low touches it. If the price opens below it, it fills at the opening price, which is worse.
- **A take-profit** fills at its level when the day's high touches it. If the price opens above it, it fills at the higher opening price.
- **Both levels inside one day:** the one nearer the opening price is counted first.
- **The trailing stop's level** follows the highest price up to the day before, and that day's open.
- **Already past a level today:** that plan sells now, at today's price.
- **Costs:** every sale pays the market's selling cost: half the bid-ask spread plus fees, which in Hong Kong include stamp duty. For example, about 0.002% for VOO and 0.17% for Tencent.
- **Dividends:** while you hold, you collect the dividend yield.
- **After a sale:** money from a sale earns nothing, and you don't buy back.

## What the columns mean

- **Sells:** how often the plan sells within the period.
- **Average you end with, Middle, Bad case (1 in 20):** what you'd have after selling (or the value at the end, if the plan hasn't sold), after costs and with dividends.
- **Sold too early:** the plan sold, and the price at the end was higher than its sale price. For "sell now", it's how often the price ends higher than now.
- **Bad stretch: bad case:** the same plans on the stock's worst month (or year).
- **Real past: average:** the plan started on every trading day of the real history, with its levels measured from that day's price, in today's money.
- **"If you keep holding"** table, for every period:
  - the middle, bad and good cases;
  - how often the price ends higher;
  - how often it ends below what you paid;
  - how often the loss is bigger than your limit;
  - the typical and 1-in-20 deepest dip below today's price, measured during the day.
- **What each plan would already have done since you bought:** the real daily bars from the day after your buy date (weekly bars before the daily history starts). It also shows when your loss limit was broken at a close, and the highest and lowest prices since you bought.

## How accurate is it?

No tool can know the next price, so none can be 100% accurate about it. What can be accurate is the **chances**: when it says 30%, it should happen about 3 times in 10. The tool is checked in four ways.

1. **The fills are checked against a separate implementation.** `tests/test_sell.py` rewrites all seven plans independently in Python. It compares every path's result on real-style bars with gaps, missing values, levels already passed today, costs and dividends. The results agree to 11 significant digits. Hand-made days check:
   - a gap through a stop;
   - a touch;
   - a gap above a take-profit;
   - both levels in one day;
   - the trailing stop;
   - the half-and-trailing plan.
2. **Touches during the day match the exact formula.** With 400,000 simulated days, the share that open below a level, touch it during the day, or touch a level above all match the closed-form Brownian-bridge probabilities to within 0.003.
3. **The accuracy check is right when the model is right, and catches a wrong model.** On 3,000 days drawn from a known model, with a stop at −3% and a take-profit at +4%:

   | Period | Stop touched: said / happened | Take-profit touched: said / happened | Ended higher: said / happened |
   |---|---|---|---|
   | Next day | 1.0% / 0.9% | 0.2% / 0.1% | 50.0% / 49.7% |
   | 1 week | 20.5% / 20.6% | 10.2% / 9.9% | 50.9% / 49.0% |
   | 1 month | 50.9% / 53.1% | 40.3% / 37.1% | 51.9% / 49.4% |

   Fed a forecast with twice the true volatility, it says 50.1% for a 1-week stop when 20.6% happened, so a wrong model shows up at once.
4. **On each stock's own past (the "Check now" button).**
   - **What it rebuilds:** for each of about the last 250 trading days, it rebuilds the chances that your stop and take-profit are touched within the period, and that the price ends higher. It uses the site's own volatility forecast for that day, which the engine made the day before by models fitted only on earlier days (exported nightly as `short_term.sim.oos`, from 21 December 2026). Then it compares them with what really happened.
   - **Simplifications:** the forecast is spread evenly over the period. The small calibration factor the tool also applies is left out, because it was learned from these same days.
   - **What the page shows:** the average chance it gave, how often it really happened, and a skill score: how much better its chances did than always quoting the overall rate.
   - **The model's own record:** the page also shows the engine's nightly out-of-sample check of the model's ranges for that stock. That is how often the price ended inside its 80% range (about 80% expected) and below its 1-in-20 low (about 5% expected).

Results across many stocks are added below once the nightly data includes the stored forecasts.

## What it cannot do

- **The direction over days is close to a coin flip, for everyone.** Most quick-trade "up" chances sit between 45% and 55%, and the honest skill for direction is near zero.
- **It assumes the future moves like the past.** It can't see news, results surprises beyond their usual size, trading halts or a crash bigger than those in the data.
- **Costs only cover a normal day.** In fast markets a stop can fill further away than the opening price, and a large order can move the price.
- **It deducts no tax.** For US-listed shares bought on a date you give, it states the date from which a sale counts as held for more than a year.
- **The past checks share days.** The periods overlap, so the days are not independent tests.

## Files and tests

- `site/sellcore.js`: the maths (bars, plans, replay, backtest, accuracy check); `site/sell.js`: the card.
- `engine/pipeline/charts.py` keeps 5 years of daily bars; `engine/pipeline/shortterm.py` (`oos_export`) and
  `engine/pipeline/analyze.py` export the out-of-sample forecasts.
- `tests/test_sell.py`, `tests/test_charts.py`, `tests/test_pipeline.py`.
