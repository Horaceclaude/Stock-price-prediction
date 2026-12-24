# Does the Quick trades ranking make money? A backtest, 2016 to 2026

*Research for the site's own use, not a feature of the website. Run on GitHub on December 11, 2026 with the price
histories saved by the nightly run: 772 US stocks and 641 Hong Kong stocks. Re-run with the "Backtest quick
trades" workflow (`.github/workflows/backtest.yml`, script `scripts/backtest_quick.py`). Not investment advice.*

![Growth of $10,000 following the Quick trades list, 1-week holding](quick_trades_backtest.png)

## The short answer

**No, not reliably.** Following the page's default list (best expected result after costs, top 10) did not earn
more than the market gave, and it took much bigger risks.

- **United States.** The short-term models never passed their own reliability test in any of the 11 years, so
  the page gave their view no weight. The list was then ordered by each stock's required return, which is
  highest for the most volatile stocks. Holding the top 10 for a week at a time earned **+14.8% a year**, about
  the same as the S&P 500 (+14.0%), but with **more than twice the market's swings** (market beta 2.2) and a
  worst drop of **−66%** (the index: −32%). In 2022 it lost 58% while the index lost 15%; in 2023 it gained 76%.
  Once the market's ups and downs are taken out, nothing is left (−6.7% a year, not distinguishable from zero).
  Simply holding all the same stocks in equal amounts did better: +19.4% a year with a −37% worst drop.
  Next-day and 3-day trading gave the same picture (+13.7% and +11.8% a year, worst drops −58% and −71%).
- **Hong Kong.** Stamp duty (0.1% each way) and spreads cost more than the models expect to gain over a day or
  three, so the page's list was usually empty: the next-day list had a stock to buy on only 12% of days. On the
  1-week list, trading every week earned **+2.0% a year** (+3.2% buying at the next morning's open), against
  +12.4% for holding all the same stocks and +4.2% for the Hang Seng with dividends. Before costs the same trades
  earned +16.1% a year: **costs ate about 13 points a year**.
- **Nvidia.** The list almost never picked it: 0 of 550 weeks on the 1-week list, 8 of 916 periods on the 3-day
  list and 55 of 2,750 days on the next-day list, when it lost 0.50% per trade on average. Anyone who simply
  held Nvidia did far better. Apple, Microsoft and Amazon were never picked at all: they are not volatile enough
  to top a list ordered by required return.

## Why

1. **In the US there was no proven short-term signal to follow.** Ranking by the models' view alone earned
   about 5 to 10 points a year more than the market explains, but with t-statistics of only 1.0 to 2.0, so it
   could easily be luck. The page's reliability test (the lower edge of the measured calibration) never let the
   view in. That test did its job; it just leaves nothing to rank on but risk.
2. **Ranking by required return is ranking by risk.** A riskier stock is *supposed* to earn more over the long
   run, so it gets a higher expected result. Over a few days that difference is tiny, but it decides the order.
   The result is a portfolio of the most volatile stocks, which behaves like the market with leverage.
3. **In Hong Kong the models do see something, but you can't collect it.** Ranking by the models' view alone
   earned **+68% a year before costs** on next-day trades: last few days' losers bounced back. But trading every
   day cost 126% a year, and even holding for a week left +7% at the close and −0.2% when buying at the next
   morning's open. Much of a one-day bounce happens overnight, before you can buy, or is just the closing price
   jumping between the buyers' and sellers' quotes.
4. **"Best for the risk" was calmer but not richer.** Sorting by expected result ÷ typical move picks steadier
   stocks: market beta about 0.6, worst drops about −30%, and 2.6 to 4.1 points a year more than the market
   explains in the US (t-statistics 1.1 to 1.6: suggestive, not proven). It still earned less than holding all
   the same stocks equally.

## What this means for using the page

- Treat the Quick trades list as a **list of what is cheap to trade and how much it swings**, not as a list of
  stocks that will go up. The page already says how close to a coin flip each market's short-term model was.
- If you trade short-term anyway, sort by **"Best for the risk"**, keep positions small, and expect costs to
  matter more than any forecast, especially in Hong Kong.
- For most people, holding a diversified basket or an index fund beat trading this list, with smaller drops.

## How the test was done

The Quick trades page ranks every stock by its **expected result after costs** for the next trading day, 3
trading days or 1 week, and by default shows only the positive ones. The test rebuilds that ranking for every
trading day of past years, using only what was known that day, then follows it:

1. **The same models, retrained every January.** The short-term models (the same 22 signals, the same
   signal tests, the same four model types as the nightly run) are trained on the 10 years before each year,
   with the same gap between training and testing. They never see the year they are tested on.
2. **The same weighting, learned from the past only.** How much the page trusts the models' view (the
   calibration slope) and how the four models are blended come only from earlier test years. When the models
   had not proven themselves, the view gets no weight, exactly as on the page.
3. **The page's formula.** Expected result after costs = (required return for the holding period, from each
   stock's 2-year beta, as on the stock pages) + (trusted share × the models' view) − round-trip trading cost.
   The cost is each stock's own: quoted spread estimated from the year before, broker and exchange fees, and
   Hong Kong stamp duty.
4. **Trading.** Every 1, 3 or 5 trading days, buy the top 5, 10 or 20 stocks by that number (only positive
   ones, like the page's default), hold, sell, pay the cost, repeat. Two timings: at the close the ranking was
   computed ("ideal") and at the next morning's open ("realistic": the list is published after the US close).
5. **Benchmarks over the same days.** The equal-weight average of all the same stocks (no trading costs) and
   the market index with dividends (SPY for the S&P 500, the Tracker Fund 2800 for the Hang Seng).
6. **Is it skill or just risk?** Each strategy's returns are regressed on the index: the **market beta** says
   how much of the result is simply riskier stocks moving more with the market, and the **return not explained
   by the market** (with its t-statistic; above about 2 is unlikely to be luck) is what's left.

Three other rankings are tested for comparison: "best for the risk" (expected result ÷ typical move, another sort
on the page), and the models' view alone (ignoring the required return and costs when ranking), to see whether the
models have any skill before costs.

**Limits, stated plainly.**
- **Survivorship bias.** Free data only has today's listed companies. Companies that shrank, were taken over or went
  bust are missing, so every strategy here, and the equal-weight benchmark, look better than real life. The fair
  comparison is the strategy against the equal-weight average of the same stocks.
- Today's risk-free rate and equity premium are used for all years (they only shift every stock's required return
  by the same amount, so they hardly change the ranking).
- No market impact (fine for small amounts), no taxes, no borrowing.

## All results

Generated by `scripts/backtest_quick.py`. "Invested" is the share of periods with at least one stock to buy; the
rest earned the cash rate. "Per trade" and "Trades in profit" count only invested periods. "Yearly return not
explained by the market (t)": the CAPM alpha against the index, with its t-statistic.


### US: 772 stocks, 2012-12-03 to 2026-12-09

#### Hold next trading day (2016-2026; the model's view was used on 0% of days)

| Strategy | Invested | Per trade (after costs) | Trades in profit | Beat equal-weight | Yearly (ideal) | Yearly (next open) | Before costs | Market beta | Yearly return not explained by the market (t) | Worst drop | $10,000 became |
|---|---|---|---|---|---|---|---|---|---|---|---|
| page default: best expected after costs, positives only, top 5 | 100% | +0.06% | 52% | 50% | +4.8% | +5.6% | +6.6% | 1.86 | -12.3% (-1.3) | -68% | $16,666 |
| page default: best expected after costs, positives only, top 10 | 100% | +0.08% | 54% | 50% | +13.7% | +13.9% | +15.9% | 1.79 | -5.2% (-0.7) | -58% | $40,779 |
| best for the risk (expected / typical move), top 10 | 100% | +0.05% | 55% | 49% | +13.2% | +13.6% | +15.3% | 0.73 | +3.0% (1.2) | -30% | $38,793 |
| model view only (no required return), any sign, top 10 | 27% | +0.07% | 55% | 49% | +8.1% | +8.4% | +10.3% | 0.18 | +5.5% (2.0) | -22% | $23,345 |
| page default: best expected after costs, positives only, top 20 | 100% | +0.07% | 54% | 52% | +12.4% | +12.6% | +14.6% | 1.69 | -6.3% (-1.0) | -59% | $35,875 |
| Equal-weight, same stocks (no costs) | 100% | +0.08% | 56% | – | +19.6% | – | – | – | – | -39% | $70,702 |
| S&P 500 (with dividends, via its index fund) | 100% | +0.06% | 55% | – | +14.0% | – | – | 1.00 | – | -34% | $41,614 |

Year by year (page default, top 10, after costs):

| Year | Strategy | Next-open timing | Equal-weight | Index | Periods beating equal-weight |
|---|---|---|---|---|---|
| 2016 | -4.2% | -4.8% | +24.3% | +14.5% | 46% |
| 2017 | +29.9% | +30.8% | +28.3% | +21.6% | 47% |
| 2018 | -15.1% | -16.5% | -4.5% | -5.1% | 48% |
| 2019 | +43.9% | +45.2% | +35.7% | +32.3% | 51% |
| 2020 | +67.2% | +67.2% | +23.6% | +15.6% | 52% |
| 2021 | +15.6% | +12.9% | +31.7% | +31.3% | 48% |
| 2022 | -50.8% | -49.3% | -9.0% | -19.0% | 43% |
| 2023 | +55.3% | +50.7% | +27.7% | +26.0% | 55% |
| 2024 | +13.7% | +19.1% | +23.6% | +25.3% | 50% |
| 2025 | +37.4% | +40.3% | +27.0% | +18.2% | 52% |
| 2026 | +16.1% | +13.2% | +15.2% | +3.8% | 57% |

Famous names (page default, top 10):

| Stock | Times picked | Average result when picked (after costs) | Picks in profit | Its average result over all periods (before costs) |
|---|---|---|---|---|
| US:NVDA | 55 of 2750 | -0.50% | 51% | +0.23% |
| US:TSLA | 709 of 2750 | +0.14% | 51% | +0.18% |
| US:AAPL | 0 of 2750 | – | – | +0.11% |
| US:MSFT | 0 of 2750 | – | – | +0.10% |
| US:META | 53 of 2750 | +0.31% | 57% | +0.10% |
| US:AMZN | 0 of 2750 | – | – | +0.10% |
| US:AMD | 113 of 2750 | -0.33% | 46% | +0.25% |
| US:PLTR | 0 of 1556 | – | – | +0.28% |

#### Hold 3 trading days (2016-2026; the model's view was used on 0% of days)

| Strategy | Invested | Per trade (after costs) | Trades in profit | Beat equal-weight | Yearly (ideal) | Yearly (next open) | Before costs | Market beta | Yearly return not explained by the market (t) | Worst drop | $10,000 became |
|---|---|---|---|---|---|---|---|---|---|---|---|
| page default: best expected after costs, positives only, top 5 | 100% | +0.30% | 53% | 51% | +14.6% | +13.9% | +15.8% | 2.12 | -5.9% (-0.6) | -71% | $44,342 |
| page default: best expected after costs, positives only, top 10 | 100% | +0.24% | 54% | 50% | +11.8% | +11.3% | +13.0% | 2.01 | -9.2% (-1.1) | -71% | $33,904 |
| best for the risk (expected / typical move), top 10 | 100% | +0.13% | 60% | 48% | +11.1% | +11.7% | +12.2% | 0.60 | +2.6% (1.1) | -31% | $31,598 |
| model view only (no required return), any sign, top 10 | 63% | +0.43% | 55% | 49% | +22.5% | +22.5% | +25.2% | 1.01 | +9.9% (1.3) | -44% | $91,421 |
| page default: best expected after costs, positives only, top 20 | 100% | +0.26% | 54% | 52% | +16.0% | +16.5% | +17.2% | 1.91 | -5.7% (-0.8) | -62% | $50,464 |
| Equal-weight, same stocks (no costs) | 100% | +0.23% | 60% | – | +19.7% | – | – | – | – | -35% | $71,278 |
| S&P 500 (with dividends, via its index fund) | 100% | +0.17% | 59% | – | +14.3% | – | – | 1.00 | – | -29% | $42,848 |

Year by year (page default, top 10, after costs):

| Year | Strategy | Next-open timing | Equal-weight | Index | Periods beating equal-weight |
|---|---|---|---|---|---|
| 2016 | -14.5% | -14.9% | +24.2% | +14.5% | 36% |
| 2017 | +32.7% | +33.2% | +29.1% | +22.4% | 55% |
| 2018 | -18.4% | -18.7% | -3.8% | -4.9% | 46% |
| 2019 | +39.0% | +35.7% | +33.1% | +30.7% | 52% |
| 2020 | +94.1% | +94.7% | +24.5% | +16.9% | 58% |
| 2021 | +4.1% | +3.8% | +30.5% | +30.3% | 50% |
| 2022 | -63.5% | -63.8% | -8.7% | -19.3% | 38% |
| 2023 | +92.8% | +89.7% | +24.9% | +25.4% | 60% |
| 2024 | +41.9% | +47.9% | +26.4% | +27.9% | 52% |
| 2025 | +39.1% | +35.3% | +25.4% | +16.8% | 55% |
| 2026 | -6.1% | -7.8% | +18.0% | +6.9% | 51% |

Famous names (page default, top 10):

| Stock | Times picked | Average result when picked (after costs) | Picks in profit | Its average result over all periods (before costs) |
|---|---|---|---|---|
| US:NVDA | 8 of 916 | -1.98% | 38% | +0.69% |
| US:TSLA | 107 of 916 | +0.34% | 50% | +0.55% |
| US:AAPL | 0 of 916 | – | – | +0.34% |
| US:MSFT | 0 of 916 | – | – | +0.29% |
| US:META | 0 of 916 | – | – | +0.29% |
| US:AMZN | 0 of 916 | – | – | +0.29% |
| US:AMD | 2 of 916 | +5.06% | 100% | +0.75% |
| US:PLTR | 0 of 518 | – | – | +0.87% |

#### Hold 1 week (2016-2026; the model's view was used on 0% of days)

| Strategy | Invested | Per trade (after costs) | Trades in profit | Beat equal-weight | Yearly (ideal) | Yearly (next open) | Before costs | Market beta | Yearly return not explained by the market (t) | Worst drop | $10,000 became |
|---|---|---|---|---|---|---|---|---|---|---|---|
| page default: best expected after costs, positives only, top 5 | 100% | +0.43% | 51% | 48% | +7.7% | +7.5% | +8.6% | 2.32 | -11.8% (-1.0) | -79% | $22,430 |
| page default: best expected after costs, positives only, top 10 | 100% | +0.50% | 54% | 49% | +14.8% | +15.1% | +15.7% | 2.21 | -6.7% (-0.7) | -66% | $45,244 |
| best for the risk (expected / typical move), top 10 | 100% | +0.25% | 61% | 47% | +12.3% | +12.9% | +13.1% | 0.57 | +4.1% (1.6) | -28% | $35,375 |
| model view only (no required return), any sign, top 10 | 37% | +0.57% | 57% | 50% | +11.7% | +10.9% | +13.8% | 0.49 | +6.4% (1.0) | -43% | $33,477 |
| page default: best expected after costs, positives only, top 20 | 100% | +0.56% | 55% | 50% | +21.4% | +22.3% | +22.3% | 2.06 | -1.4% (-0.2) | -59% | $82,731 |
| Equal-weight, same stocks (no costs) | 100% | +0.38% | 63% | – | +19.4% | – | – | – | – | -37% | $69,344 |
| S&P 500 (with dividends, via its index fund) | 100% | +0.29% | 61% | – | +14.0% | – | – | 1.00 | – | -32% | $41,614 |

Year by year (page default, top 10, after costs):

| Year | Strategy | Next-open timing | Equal-weight | Index | Periods beating equal-weight |
|---|---|---|---|---|---|
| 2016 | -9.2% | -9.6% | +25.9% | +15.5% | 45% |
| 2017 | +41.1% | +40.1% | +27.9% | +21.9% | 52% |
| 2018 | -22.9% | -22.4% | -7.2% | -8.4% | 50% |
| 2019 | +49.2% | +46.5% | +37.7% | +35.4% | 47% |
| 2020 | +77.5% | +76.9% | +24.1% | +16.6% | 58% |
| 2021 | +3.1% | +3.0% | +28.7% | +27.2% | 41% |
| 2022 | -57.7% | -56.9% | -4.7% | -15.4% | 38% |
| 2023 | +75.6% | +73.2% | +22.3% | +22.4% | 54% |
| 2024 | +54.1% | +50.3% | +26.0% | +28.1% | 48% |
| 2025 | +64.2% | +59.0% | +26.5% | +17.5% | 56% |
| 2026 | -10.9% | -0.9% | +13.6% | +3.1% | 49% |

Famous names (page default, top 10):

| Stock | Times picked | Average result when picked (after costs) | Picks in profit | Its average result over all periods (before costs) |
|---|---|---|---|---|
| US:NVDA | 0 of 550 | – | – | +1.14% |
| US:TSLA | 20 of 550 | +0.10% | 50% | +0.90% |
| US:AAPL | 0 of 550 | – | – | +0.56% |
| US:MSFT | 0 of 550 | – | – | +0.47% |
| US:META | 0 of 550 | – | – | +0.48% |
| US:AMZN | 0 of 550 | – | – | +0.48% |
| US:AMD | 10 of 550 | -1.57% | 50% | +1.25% |
| US:PLTR | 3 of 311 | +10.22% | 100% | +1.47% |

### HK: 641 stocks, 2012-12-04 to 2026-12-10

#### Hold next trading day (2016-2026; the model's view was used on 100% of days)

| Strategy | Invested | Per trade (after costs) | Trades in profit | Beat equal-weight | Yearly (ideal) | Yearly (next open) | Before costs | Market beta | Yearly return not explained by the market (t) | Worst drop | $10,000 became |
|---|---|---|---|---|---|---|---|---|---|---|---|
| page default: best expected after costs, positives only, top 5 | 12% | -0.00% | 47% | 42% | +2.8% | +3.1% | +4.2% | 0.01 | +2.8% (1.8) | -7% | $13,428 |
| page default: best expected after costs, positives only, top 10 | 12% | +0.01% | 48% | 45% | +3.1% | +3.3% | +3.9% | 0.00 | +3.1% (4.0) | -3% | $13,905 |
| best for the risk (expected / typical move), top 10 | 12% | +0.01% | 48% | 44% | +3.1% | +3.3% | +3.9% | 0.00 | +3.1% (4.0) | -3% | $13,905 |
| model view only (no required return), any sign, top 10 | 100% | -0.27% | 40% | 37% | -52.4% | -54.4% | +68.5% | 0.65 | -72.9% (-8.1) | -100% | $4 |
| page default: best expected after costs, positives only, top 20 | 12% | +0.01% | 55% | 45% | +3.3% | +3.4% | +3.6% | 0.00 | +3.2% (8.4) | -1% | $14,116 |
| Equal-weight, same stocks (no costs) | 100% | +0.06% | 55% | – | +15.3% | – | – | – | – | -33% | $45,662 |
| Hang Seng Index (with dividends, via its index fund) | 100% | +0.03% | 50% | – | +4.2% | – | – | 1.00 | – | -49% | $15,546 |

Year by year (page default, top 10, after costs):

| Year | Strategy | Next-open timing | Equal-weight | Index | Periods beating equal-weight |
|---|---|---|---|---|---|
| 2016 | +3.1% | +2.5% | +13.4% | +8.6% | 47% |
| 2017 | +3.3% | +3.3% | +37.5% | +41.8% | 39% |
| 2018 | +2.1% | +1.9% | -13.3% | -14.5% | 50% |
| 2019 | +3.5% | +3.6% | +24.1% | +17.6% | 40% |
| 2020 | +3.1% | +3.1% | +22.0% | -1.0% | 41% |
| 2021 | +3.1% | +2.8% | +11.3% | -14.8% | 44% |
| 2022 | +2.9% | +3.6% | -0.4% | -9.9% | 51% |
| 2023 | +2.9% | +2.9% | -5.7% | -13.3% | 51% |
| 2024 | +2.8% | +3.5% | +28.1% | +24.4% | 47% |
| 2025 | +0.6% | +1.4% | +100.7% | +38.5% | 38% |
| 2026 | +6.1% | +6.8% | -17.1% | -11.4% | 54% |

Famous names (page default, top 10):

| Stock | Times picked | Average result when picked (after costs) | Picks in profit | Its average result over all periods (before costs) |
|---|---|---|---|---|
| HK:0700 | 0 of 2685 | – | – | +0.06% |
| HK:9988 | 0 of 1727 | – | – | +0.00% |
| HK:3690 | 0 of 2016 | – | – | +0.07% |
| HK:1810 | 0 of 2069 | – | – | +0.06% |
| HK:0005 | 0 of 2685 | – | – | +0.06% |
| HK:0941 | 0 of 2685 | – | – | +0.03% |

#### Hold 3 trading days (2016-2026; the model's view was used on 78% of days)

| Strategy | Invested | Per trade (after costs) | Trades in profit | Beat equal-weight | Yearly (ideal) | Yearly (next open) | Before costs | Market beta | Yearly return not explained by the market (t) | Worst drop | $10,000 became |
|---|---|---|---|---|---|---|---|---|---|---|---|
| page default: best expected after costs, positives only, top 5 | 45% | -0.23% | 44% | 42% | -7.9% | -9.2% | -1.6% | 0.26 | -8.4% (-1.7) | -71% | $4,175 |
| page default: best expected after costs, positives only, top 10 | 45% | -0.07% | 44% | 45% | -1.4% | -2.1% | +2.3% | 0.14 | -1.8% (-0.6) | -41% | $8,593 |
| best for the risk (expected / typical move), top 10 | 45% | -0.07% | 45% | 45% | -1.3% | -1.9% | +2.4% | 0.14 | -1.7% (-0.6) | -39% | $8,705 |
| model view only (no required return), any sign, top 10 | 100% | +0.16% | 51% | 47% | +8.4% | -0.3% | +65.2% | 0.86 | +8.2% (1.0) | -53% | $23,704 |
| page default: best expected after costs, positives only, top 20 | 45% | -0.01% | 48% | 44% | +1.3% | +0.9% | +3.2% | 0.07 | +1.0% (0.7) | -16% | $11,435 |
| Equal-weight, same stocks (no costs) | 100% | +0.16% | 55% | – | +11.8% | – | – | – | – | -33% | $32,936 |
| Hang Seng Index (with dividends, via its index fund) | 100% | +0.07% | 51% | – | +3.8% | – | – | 1.00 | – | -48% | $14,873 |

Year by year (page default, top 10, after costs):

| Year | Strategy | Next-open timing | Equal-weight | Index | Periods beating equal-weight |
|---|---|---|---|---|---|
| 2016 | +3.3% | +3.3% | +14.6% | +9.2% | 44% |
| 2017 | +3.3% | +3.3% | +34.7% | +38.0% | 40% |
| 2018 | +3.3% | +3.3% | -15.3% | -14.7% | 50% |
| 2019 | +3.3% | +3.9% | +22.3% | +17.4% | 43% |
| 2020 | +4.8% | +3.7% | +21.1% | -1.3% | 46% |
| 2021 | +3.5% | +3.5% | +11.0% | -13.6% | 51% |
| 2022 | -13.3% | -10.9% | +0.7% | -7.2% | 51% |
| 2023 | +0.8% | -1.1% | -8.9% | -16.8% | 53% |
| 2024 | -11.4% | -10.6% | +24.6% | +23.3% | 44% |
| 2025 | -2.2% | -1.3% | +63.4% | +37.0% | 32% |
| 2026 | -8.2% | -16.4% | -18.0% | -11.3% | 48% |

Famous names (page default, top 10):

| Stock | Times picked | Average result when picked (after costs) | Picks in profit | Its average result over all periods (before costs) |
|---|---|---|---|---|
| HK:0700 | 1 of 895 | -1.20% | 0% | +0.17% |
| HK:9988 | 2 of 576 | +4.24% | 100% | -0.01% |
| HK:3690 | 2 of 673 | +3.24% | 50% | +0.15% |
| HK:1810 | 7 of 690 | -3.25% | 14% | +0.15% |
| HK:0005 | 2 of 895 | -0.17% | 50% | +0.18% |
| HK:0941 | 0 of 895 | – | – | +0.08% |

#### Hold 1 week (2016-2026; the model's view was used on 93% of days)

| Strategy | Invested | Per trade (after costs) | Trades in profit | Beat equal-weight | Yearly (ideal) | Yearly (next open) | Before costs | Market beta | Yearly return not explained by the market (t) | Worst drop | $10,000 became |
|---|---|---|---|---|---|---|---|---|---|---|---|
| page default: best expected after costs, positives only, top 5 | 98% | +0.00% | 51% | 45% | -4.7% | -6.5% | +8.7% | 0.93 | -5.9% (-0.8) | -81% | $5,966 |
| page default: best expected after costs, positives only, top 10 | 98% | +0.12% | 53% | 46% | +2.0% | +3.2% | +16.1% | 0.89 | +0.3% (0.0) | -63% | $12,326 |
| best for the risk (expected / typical move), top 10 | 98% | +0.05% | 55% | 44% | -0.0% | -1.9% | +13.3% | 0.75 | -2.2% (-0.4) | -67% | $9,962 |
| model view only (no required return), any sign, top 10 | 100% | +0.22% | 52% | 48% | +7.0% | -0.2% | +38.3% | 0.89 | +5.3% (0.8) | -53% | $20,620 |
| page default: best expected after costs, positives only, top 20 | 98% | +0.08% | 57% | 44% | +1.0% | +1.0% | +14.9% | 0.84 | -1.3% (-0.2) | -59% | $11,149 |
| Equal-weight, same stocks (no costs) | 100% | +0.28% | 57% | – | +12.4% | – | – | – | – | -32% | $34,796 |
| Hang Seng Index (with dividends, via its index fund) | 100% | +0.13% | 51% | – | +4.2% | – | – | 1.00 | – | -47% | $15,435 |

Year by year (page default, top 10, after costs):

| Year | Strategy | Next-open timing | Equal-weight | Index | Periods beating equal-weight |
|---|---|---|---|---|---|
| 2016 | +4.6% | +4.6% | +13.5% | +9.2% | 48% |
| 2017 | +4.5% | +4.3% | +33.6% | +36.7% | 33% |
| 2018 | +0.1% | +0.3% | -14.3% | -14.7% | 53% |
| 2019 | +25.3% | +30.3% | +18.9% | +15.7% | 50% |
| 2020 | +42.9% | +34.0% | +24.3% | +1.2% | 51% |
| 2021 | -13.5% | -16.3% | +10.4% | -12.6% | 42% |
| 2022 | -17.8% | -9.1% | +2.4% | -7.1% | 43% |
| 2023 | -15.5% | -12.9% | -9.8% | -16.9% | 50% |
| 2024 | +3.2% | +7.8% | +26.2% | +24.1% | 51% |
| 2025 | +31.0% | +32.2% | +67.6% | +42.3% | 39% |
| 2026 | -22.5% | -22.6% | -15.9% | -13.2% | 48% |

Famous names (page default, top 10):

| Stock | Times picked | Average result when picked (after costs) | Picks in profit | Its average result over all periods (before costs) |
|---|---|---|---|---|
| HK:0700 | 7 of 537 | +0.57% | 43% | +0.31% |
| HK:9988 | 12 of 345 | -1.92% | 33% | -0.02% |
| HK:3690 | 23 of 403 | +4.33% | 74% | +0.26% |
| HK:1810 | 20 of 414 | +0.53% | 50% | +0.28% |
| HK:0005 | 15 of 537 | -0.61% | 40% | +0.31% |
| HK:0941 | 1 of 537 | -2.49% | 0% | +0.15% |

