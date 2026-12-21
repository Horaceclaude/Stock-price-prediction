# Quick-trade grade (1 day to 1 week)

Every stock and ETF gets a score out of 100 and a verdict, **Reasonable trade**, **Watch** or **Avoid**, for one kind of
trade:
- buy now (long only);
- then sell at a stop-loss, at a target, or after 5 trading days, whichever comes first;
- every trading cost is paid.

The same code (`site/quickgrade.js`) produces:
- the Quick-trade check card on each stock page;
- the "Quick-trade grade" column, sort and filter on the Quick trades page;
- `data/quick_grades.json`, which `scripts/quick_grades.js` builds at every deploy (nightly update, design update,
  YouTube & news update).

## Six scores (0–10) and their weights

| Score | Weight | How |
|---|---|---|
| Liquidity | 15% | Half the median daily value traded over 20 days, on a log scale (US$100K = 0, US$1M = 3.3, US$10M = 6.7, US$100M = 10; HK dollars at the 7.8 peg). Half the estimated spread (0 = 10, 1% = 0). Minus 2 when 20% or more of the last session's 5-minute slots had no trade. At most 2 when the price is stale. |
| Volatility | 15% | The typical day's range (ATR 14) must be in a sweet spot: 0 at 0.5% or below, 10 from 1.5% to 4%, 0 at 10%. It must also be at least 5 times the round-trip cost (10 at 5×, 0 at 1×). The lower of the two counts. Capped at 5 for leveraged or inverse funds. |
| Trend | 15% | 2.5 each for: close above the 50-day average; 20-day average above the 50-day; 20-day average rising over 5 days; positive month. Minus 3 if RSI 14 is above 75. |
| Clear levels | 15% | Stop: a quarter-ATR under the lowest low of 10 days. If that is less than 0.75 ATR away, 1 ATR instead (−2). If it is more than 2.5 ATR away, 1.5 ATR instead (−3). Target: twice the risk when the 20-day high is further than that; else just under the 20-day high. When the price is at its 20-day high, twice the risk (−2). When the 20-day high is less than 1.5× the risk away (the price is pressing against it), −5. All levels are on prices the market trades at. |
| Events this week | 10% | Results expected within 5 trading days: 2; within 10: 7; none: 10. Minus 2 for a dividend that went ex in the same week of an earlier year (a pattern, not a confirmed date). Economic news is not covered. |
| Reward for the risk | 30% | The trade is played on 4,000 possible next weeks from the site's short-term model, with the When-to-sell tool's tested volatility correction. Stops and targets fill as real orders do, gaps included (`site/sellcore.js`). Half: the expected result after costs in units of the money at risk (0 at −0.25, 5 at 0, 10 at +0.25). Half: reward-to-risk after costs (0 at 0.5 : 1, 5 at 1.5 : 1, 10 at 2.5 : 1). |

Total = 10 × the weighted sum.

## Verdict

**Reasonable trade** needs every condition:
- an expected gain after costs of at least **0.10 × the money at risk**;
- at least 1.5 : 1 after costs;
- liquidity score ≥ 6 and volatility score ≥ 5;
- trend score ≥ 5;
- no results due within the week;
- the site's confidence is not Low, and uncertainty is not Extreme;
- not a leveraged or inverse fund, and not stale;
- a total score of at least 60.

**Watch:** liquid, in an up-trend and about break-even after costs (expected result above −0.05 × the risk), with each
missing condition listed.

**Avoid:** anything else, with the main reason. It is always Avoid for:
- no trading;
- liquidity score under 3;
- a typical day's range over 10%;
- a leveraged fund;
- a stale price.

Why 0.10 × the risk: the market's normal upward drift alone gives most liquid, cheap-to-trade stocks a tiny positive
expected result over a week (+0.01 to +0.06 × the risk). That is not a trading edge, and it is smaller than the error in
the model's own expected return. Without this bar, about 30 US large caps passed on 21 Dec 2026 purely on drift; with
it, none did.

The verdict never forces a pick. On 21 Dec 2026 (HK close 21 Dec, US close 18 Dec), none of the 1,144 securities
passed: 336 were Watch and 808 Avoid. The best real edge among those that move enough was 0.085 × the risk.

## Position size (stock page)

The card sizes the position by how much of the account you'd lose if the stop is hit:

shares = round down (account × risk % ÷ loss per share at the stop, costs included), in whole board lots, and never
more than the account's cash.

Account size, currency and risk % are entered on the page and kept in this browser. The defaults are US$10,000 and 1%.
US and HK dollars are converted at the peg's 7.8.

## Limits

- Long trades only.
- Prices are the last close.
- Ex-dividend dates are guessed from past years.
- No economic calendar.
- The expected result comes from the site's short-term models, whose tested edge is small: see the Track record page
  and docs/QUICK_SCORE_AND_LIVE_PRICES.md.

Not investment advice.
