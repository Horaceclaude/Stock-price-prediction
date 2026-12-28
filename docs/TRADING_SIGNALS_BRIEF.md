# Trading Signals Brief

The card right under the price chart on every stock page. It sums up what the **daily** prices, the volume and the official papers
show, in five rows with one label each. It is written by fixed rules in `site/brief.js` (no AI): the same numbers always give the same
words. It changes no score and no rating; the scores above it are worked out elsewhere and are not touched by it.

## Rows, data and rules

| Row | Real data behind it | Label |
|---|---|---|
| 1 Moving averages | `prices/<name>.json`: daily closes, splits and dividends taken into account; today's bar from the live prices | MA5 with MA20, MA10 with MA60, MA50 with MA200. All pairs up = Bullish, all down = Bearish. Two of three: only with a cross that way in the last 5 trading days. Else Neutral |
| 2 Bollinger Bands (20, 2) and RSI(12) | the same closes | Above the upper band and RSI above 70 = Bearish. Below the lower band, RSI below 30 today or the day before, and rising = Bullish. Else Neutral |
| 3 Volume (a stand-in for order flow) | the last **full** day in `prices/<name>.json` against the 20 days before it. Today's volume is not complete, so it is not used while the market trades. A half day is only shown, never compared: the last full day before it counts | Money flow CMF-20 from +0.05 = Bullish, to -0.05 = Bearish. Neutral when volume is under 0.7 of its 20-day average or the share is hardly traded |
| 4 Key levels | real traded lows and highs of the last 10, 20 and 60 trading days and of the last 365 days (a newer listing: of all its days); the target and stop-loss of the quick-trade score | Above every high of the 60 days before = Bullish; below every low (dividends taken off) = Bearish. Else Neutral |
| 5 Official papers and news | `filings.json` (SEC, HKEXnews), last 5 trading days; the news points of the quick-trade score, without the point it takes off for a results date | From 6.5 of 10 points = Bullish, up to 3.5 = Bearish, else Neutral. One single word gives no label |

CMF = sum over 20 days of `((close - low) - (high - close)) / (high - low) x volume`, divided by the sum of the volume.
%B = `(close - lower band) / (upper band - lower band)`. RSI uses Wilder's smoothing.

The headline names the bullish and the bearish rows, and weak volume, by a fixed table of words. It is at most 95 characters long and
never cut off.

## The tag of each row: "Tested: no clear effect", "Tested: small effect", "Not tested"

The tag says what our own test found for the label shown now; a tap opens the numbers. The test was run once, on Dec 23, 2026, with the
plan written down first. All its numbers are in one table, `TEST` in `site/brief.js`; they stand still until the test is run again.

* **What was tested:** the labels Bullish and Bearish of rows 1 to 4, on US and Hong Kong stocks, Jan 2020 to Dec 2026. Label at the
  close, bought at the next open, sold at the close of the 5th day, compared with the average stock of the same market and days.
* **The bar, fixed before the test:** a t-value (the result divided by its uncertainty) of 3 or more and the same direction in 2015-2019
  = "small effect"; 2 or more = a weak hint, also tagged "small effect" with that remark; else "no clear effect".
* **Result:** 13 of 16 labels had no clear effect. Hong Kong's moving averages did (Bullish +0.21%, Bearish -0.12% in 5 days), Hong Kong's
  Bearish volume label was a weak hint (-0.07%). All three are smaller than the cost of a trade there (about 0.40%).
* **Not tested:** Neutral (it claims nothing), funds, stocks with under about US$200,000 traded a day or under 50 days of prices, and the
  news row. There is no archive of old headlines; the site has been keeping its own record since Dec 23, 2026 (`scripts/news_log.py`).
* **Limit:** only companies that are still listed are in the price files, so patterns of strong stocks may look a little too good.

## Not shown, and why

* **Which brokers bought or sold**: no public source gives it for automatic use. The card says "unavailable" in its "Not shown" list.
* **Large and small orders**: the free price source has no trade sizes, so row 3 is called a volume proxy.
* **Open contracts of options**: no free source allows a program to read them for this use. Row 4 takes the place.

## Edge cases

* Fewer than 60 or 200 days of prices: the pairs that need them are left out, with a note.
* A price that did not move for 20 days: no bands and no RSI ("No data"), because they have no meaning there.
* A dividend does not make a "death cross": averages, bands and RSI use closes with dividends taken into account. The buttons switch the
  chart to the same prices, so the numbers agree.
* The time line gives New York time for US names and Hong Kong time for Hong Kong names, and says when the market is closed, on a half day or
  when no newer price has arrived.

## Buttons

Every button acts on the price chart above: it shows the lines that the row talks about, and a second click brings the reader's own
set-up back. The News button goes to the news on the same page.

Tests: `tests/test_brief.py` (every number against values worked out separately, every rule at its edges).
