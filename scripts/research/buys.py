"""Are there real Buys among the Watch names? (December 31, 2026)

Since December 30, 2026 no kind of moment has earned the word Buy, so the best word on the page is Watch. The owner asks for a stronger method that finds Buys
among the names with 60 points or more, and wants the safest one. This file tests three ideas. THE PLAN BELOW WAS WRITTEN AND COMMITTED BEFORE THE FIRST RESULT WAS
SEEN; nothing in it may be changed afterwards, only added to, with the date.

Plan
  A  model   many signs weighed together. About 45 facts per name and day (returns over 1 to 250 days, distance from averages and highs, RSI, volume, swings, results,
             strength against the market and the own industry, the market's own state and breadth) go into a linear model (ridge) and into a few hundred small decision
             trees (gradient boosting). They learn the result of the next 5 days from the years before and are used in the year after, year by year.
             A Buy: the 3, 5 or 10 names of each day with the highest forecast among those with 60 points or more.
  B  funds   a short dip of a fund that is in a long upward trend: price above its 200-day average, RSI(2) below 5, 10, 15, 20 or 30. Sold after 5 days, or at the
             first close above the 5-day average (5 days at most).
  C  price   not at the next open, but only if the price falls to 0.5 or 1 typical day (ATR) below the last close on the next day. Together with A.

  choosing   A and C: the version is chosen on 2018-2021 only (highest t of the average result after costs; days as the independent units). B: chosen on the S&P 500
             from 1970 to 2014 and the Hang Seng Index from 1987 to 2014 only.
  confirming the one chosen version per idea and market is looked at once, on years that played no part in choosing it: A and C 2022-2026, B the real funds 2015-2026.

The bar (all of it, on the confirming years)
  1  at least 300 trades
  2  a gain after costs, with a t of 3 or more by days (several versions are tried, so 2 is not enough)
  3  every year as one case: gain after costs, and a gain more often than a loss, each with a t of 2 or more
  4  better than the average name of its group on the same days, t of 2 or more
  5  still a gain with twice the costs
  6  no more than one year in the confirming years with a loss

What passes may carry the word Buy. What fails stays a Watch, whatever its average looks like. The number of points needed (70) and the bar are not lowered.

    python scripts/research/buys.py --data DIR --work DIR
"""
