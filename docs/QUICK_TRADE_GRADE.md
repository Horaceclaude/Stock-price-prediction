# Quick-trade score (1 day to 1 week)

Every stock and ETF gets a score out of 100, where **higher is always better**, and a label that comes **only from the
score**:

| Label | Score |
|---|---|
| **Buy** | 70–100 |
| **Watch** | 50–69 |
| **Avoid** | 0–49 |

Because the label is read off the score, a higher score can never carry a worse label. The nightly build checks this for
every row and stops if it ever fails.

This is the **only** quick-trade rating on the site. The short-term model's rank (Eq 90), which used to appear beside it as
a separate "Quick score" or "Signal rank" with its own words ("Top 10% vs peers today") and warnings, is now one input of
it (turned into an edge and averaged with the chart record in the trend-and-momentum part, where the model has proven
itself after costs). The two used to disagree because they answered
different questions: the rank compared today's short-term forecasts across a market (10% of stocks are always "top 10%",
costs and the trade's levels left out), while this score grades a specific trade plan after costs.

The trade scored is always the same kind:
- buy at the last close (long only);
- then sell at a stop-loss, at a target, or after 5 trading days, whichever comes first;
- every trading cost is paid (half the estimated spread and the fees each way, plus stamp duty in Hong Kong).

The same code (`site/quickgrade.js`) is used by `scripts/quick_grades.js`, which writes `data/quick_grades.json` at
every deploy (nightly update, design update, YouTube & news update). The Quick trades page and each stock page's
Quick-trade check show that file; a stock page prices it again with the reader's own trading costs.

## Five part scores (0–100) and their weights

| Part | Weight | How |
|---|---|---|
| Liquidity | 15% | Half: the median daily value traded over 20 days on a log scale (US$100K = 0, US$100M = 100; HK dollars at the 7.8 peg). Half: the estimated spread (Corwin–Schultz from daily highs and lows, at least one price step): 0% = 100, 1% = 0. Minus 20 when 20% or more of the last session's 5-minute slots had no trade. At most 20 for a stale price. |
| Volatility | 15% | The typical day's range (ATR 14, Wilder) as a share of the price, in a sweet spot: 0 at 0.5% or less, 100 from 1.5% to 4%, 0 at 10%. It must also be at least 5 times the round-trip cost (100 at 5×, 0 at 1×). The lower of the two counts. |
| Trend and momentum | 20% | Measured as an edge over the average share of the same market, in units of the trade's risk (R), before costs (costs are counted once, in the reward part). (1) Chart record: the security's short-term state today (kind of trend from four signs: close above the 50-day average, 20-day above 50-day, 20-day rising over 5 days, a positive month; up = 3–4 signs and not overbought, mixed = 2 or overbought, down = 0–1; and RSI zone below 30, 30–70, above 70), and how this same trade did in past weeks in that state against the average share (empirical-Bayes pooled). (2) The site's nightly short-term model (Eq 90), only in a market where buying its top 10% beat the average share after costs in years it had not seen, with at least 80% confidence (weighted average of the z-scores of the after-cost results ≥ 0.84). Its rank is turned into an edge: c × (rank/100 − ½), with c = g ÷ (0.45 × the market's median risk as a share of the price), g = the model's before-cost top-10% result (a straight line through the middle that gives the top 10%, whose average rank is 95, exactly g; the same rank gives the same edge in R, so in % it grows with each share's swings, as in Grinold's alpha = volatility × IC × score). Trend = 50 + 250 × (½ × chart edge + ½ × model edge) where the model counts, 50 + 250 × chart edge elsewhere (all ETFs; Hong Kong at the last check), kept within 0–100. Over a week, short-term moves have tended to reverse more than continue (Lehmann 1990); the opposite evidence (reversal profits smaller than costs, Avramov, Chordia and Goyal 2006) is why the model must pass an after-cost test first. |
| News and events | 15% | Starts at 50. Results checked by hand within the 5 trading days: set to 10 and no Buy (a jump can skip the stop); 6–10 trading days away: −10. A results date only estimated from past report dates is shown and, inside the week, blocks a Buy, but is not scored (estimates can be wrong). Ex-dividend in the coming week: −5 for a date checked by hand; a date guessed from the same week of an earlier year is shown but not scored (around year-end many funds go ex a few days early or late). News checked by hand (`scripts/news_checks.json`, kept for 7 days): rating downgrade −10, upgrade +10 (Womack 1996); a price-target change of 10% or more, or one that crosses the price, −5 / +5 (Brav and Lehavy 2003), smaller changes 0; a confirmed guidance raise or major positive event +10, a profit warning, guidance cut or legal blow −20; a fall that began with company news within 30 days −10, with sector news −5 (Chan 2003: prices keep drifting after news, while no-news moves tend to reverse); routine insider sales and unconfirmed reports 0. Market-wide events (economic data, holiday hours, index changes) change no single security's score. |
| Reward for the risk | 35% | The **lower** of two scores: reward-to-risk after costs (0.5 : 1 = 0, 1.5 : 1 = 50, 2.5 : 1 = 100), and the lower of the two expected values after costs, in units of the risk (−0.25 = 0, 0 = 50, +0.25 = 100). A far target can't make up for a trade that loses on average, and a positive average can't make up for a target barely above the entry. |

Total = 0.15 × liquidity + 0.15 × volatility + 0.20 × trend + 0.15 × news + 0.35 × reward, rounded.

## Two caps (part of the score, so the label still comes only from the score)

**At most 69** (never a Buy) unless every Buy condition holds:
1. at least **80% confidence** that the expected value per share after costs is above zero, **both** ways it is measured:
   - p × (target − entry) − (1 − p) × (entry − stop) − costs, with p = chance the target comes before the stop
     (confidence from p's standard error, clustered by calendar week);
   - the whole plan, also counting the weeks that hit neither level (sold after 5 days at the close);
2. at least 80% confidence that the trade's **average** edge over the average stock of its market is above zero after
   costs (so a Buy is more than the market's own drift; a single trade still beats the average only about half the time);
3. reward-to-risk after costs of at least **1.5 : 1**;
4. no results due (or estimated to be due) within the week;
5. a person checked the news within the last 7 days (`scripts/news_checks.json`) and it is not negative (news score 40+).
   Elsewhere the page says the news has not been checked yet.

**At most 49** (Avoid) for: a stale price; no trading in 20 days; too thin (less than US$200,000 traded on a typical
day, or a liquidity score under 30); a typical day's range above 10%; a leveraged or inverse fund (they reset every day,
so over a week they drift from their index; FINRA Regulatory Notice 09-31 calls them typically unsuitable for retail
investors holding longer than one session); a price that hardly moves.

## The plan

- Entry: the last close (entry zone: down to a quarter of a typical day's range below it).
- Stop: a quarter-ATR under the lowest low of the last 10 days; if that is less than 0.75 ATR away, 1 ATR under the
  entry; if more than 2.5 ATR away, 1.5 ATR under the entry.
- Target: twice the risk when the 20-day high is further away than that; otherwise just under the 20-day high; when the
  price is at its 20-day high, twice the risk.
- All levels are on prices the market trades at.

## The chances: real history, not a model

For each security, the same trade (stop and target the same number of ATRs from the entry as today) is played out on
past weeks: about 5 years of daily prices, one test trade every 5 trading days so test weeks never overlap. A gap through
a level fills at the open; a day that touched both levels counts as the stop (the worse case, since daily bars don't
say which came first). Only weeks that started in the same short-term state as today count.

- Its own weeks are blended with every other security's weeks from the same market in the same state (the pool).
- The weight on its own history is w = n ÷ (n + sd² ÷ τ²): n its own weeks, sd the spread of its own results, τ² how
  much securities' true average results really differ. τ² counts only the part of a security's difference from the pool
  that **repeated** a year later (the average of earlier gap × last-year gap; noise in two separate periods doesn't
  repeat). On 21 Dec 2026 that was about zero in both markets (US: −0.0008 ± 0.0020 for the result), so w ≈ 0 and the
  pool decides. This is the empirical-Bayes cure for the "winner's curse" of picking the best of many noisy estimates
  (Efron 2011).
- The uncertainty of the pool's average comes from its weekly averages (securities move together within a week).
- "Better than the average stock": each past week's result minus the average result of every security in the market
  that week with the same trade.

## Position size (stock page)

shares = round down (account × risk % ÷ (loss per share at the stop, costs included × the average gap factor)), in
whole board lots, and never more than the account's cash. The gap factor is how much worse than the stop an average
past stop-out was (about 1.09–1.10, from opening gaps). The defaults are US$10,000 and 1%; US and HK dollars are
converted at 7.8.

## Limits

- Long trades only; prices are the last close.
- The universe is today's list of securities, so past weeks miss companies that dropped out (survivorship bias): past
  results, especially after sharp falls, look better than they really were.
- News is checked by hand only for some securities; elsewhere only the site's own data (results dates estimated from
  past report dates, past ex-dividend weeks) is used.
- Short-term edges are small and change over time: see "Tested on real data" for how the rule did out of sample.

## Tested on real data (21 Dec 2026)

- Labels: 0 Buy, 270 Watch, 874 Avoid out of 1,144 (with the model's edge counting in the US); no row has a worse label than a lower score.
- The "target first" chances, built on 2022–2025 and checked on 2026, were well calibrated (US: predicted 4%, 9%, 18%,
  30%, 65% → real 4%, 10%, 19%, 34%, 65%). Average results were not: ranking securities by them had almost no skill
  (rank correlation 0.06 in the US).
- Walk-forward on every 2026 start day, using only 2022–2025 data: trades meeting every Buy condition, 89, averaged
  −0.106 × the risk after costs (−0.077 ± 0.114 averaged by start day), 42% wins; every planned US trade +0.017 ± 0.020;
  every HK trade −0.182 ± 0.025. A Buy from this rule is an experiment, not a proven edge.
- Weights: Buys are decided by the conditions, so no weight set can create one; five weight sets gave the same top 10.

Not investment advice.
