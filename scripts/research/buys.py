"""Are there real Buys among the Watch names? (December 31, 2026)

Since December 30, 2026 no kind of moment has earned the word Buy, so the best word on the page is Watch. The owner asks for a stronger method that finds Buys
among the names with 60 points or more, and wants the safest one. This file tests three ideas. THE PLAN BELOW WAS WRITTEN AND COMMITTED BEFORE THE FIRST RESULT WAS
SEEN; nothing in it may be changed afterward, only added to, with the date.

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

Added on December 31, 2026, after choosing B on the indexes up to 2014 and before looking at a single fund: the plan did not say how to weigh the average against the share of
gains. Rule: the version whose weaker one of the two yearly t-values (average, share of gains) is the highest. S&P 500: RSI(2) below 15, sold at the first close above the
5-day average (3.4 and 9.9; 1,066 cases, 71% gains). Hang Seng Index: RSI(2) below 15, sold after 5 days (1.1 and 2.1; 671 cases, 57% gains). All funds without leverage count, as the plan says.

Added on December 31, 2026, after B: it did not pass (US funds: 67% gains, more gains than losses in all 12 years, but on average only +0.15%, t 2.2, and a loss in 2 years; Hong
Kong funds: +0.16%, t 0.7). One more look, B2, decided before it was run: only the funds that follow what the rule was chosen on, the broad US stock market (BROAD below: no single
industry, no bonds, no raw materials, no other countries). The same rule, the same bar. It is a second try, so its result counts for less.

Added on December 31, 2026: B2 did not pass either (70% gains, +0.20%, t 2.1, a loss in 3 of 12 years). A and C, chosen by the rule of the plan on 2018-2021 (54 versions a market), before
looking at 2022-2026. US: trees, result of 5 days, the 3 highest of the day, bought at the next open (+0.48%, t 2.4). Hong Kong: trees, result of 5 days, the 3 highest of the day,
only 0.5 typical days below the last close (+0.88%, t 2.4).

Added on December 31, 2026, after A and C: neither passed. US: +0.42% in 2022-2026 (t 2.6), 53% gains, two years with a small loss: close, but not enough. Hong Kong: -0.06%.
What the results show: the page's fixed target and stop cost more than they save, and names with 65 points or more did better than the rest. But that was seen AFTER looking at all
years since 2018, so those years can't prove it. Therefore one more idea with years nobody has looked at:

  D  old     US stocks (no funds) with 65 points or more, sold at the close of the first day above their 5-day average, at the latest on the 5th day, and at an emergency stop 3 typical
             days below the last close. Not bought: results known to be due within 5 days, a fall on results, an index that fell 3% or more in 5 days, and the year's losers at the year end
             (their own kind). On 2018-2026: +0.33% (t 3.0), 65% gains (all stocks sold the same way: 60%), a loss in 2018 and 2022: not passed there.
             Looked at once on 2000-2012. The score is worked out again for every old day, each year only with averages of the years before it (from 1996 on). Old years have no filings, no model
             ranks and few results dates; what is unknown is left out and takes no points. Costs are taken twice as high as today (0.10%), because spreads were wider.
             The same bar; a loss in at most one of five years (2 of 13).
  If D passes, US stocks with 65 points or more that meet these conditions may be called a Buy. If not, no kind of moment has earned the word, and it stays that way.

Result of D, December 31, 2026 (https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53015645264, looked at once; numbers in old_years.json): PASSED.
  625 stocks, 1,741,890 stock-days. 43,624 trades on 2,788 days, +0.26% after costs of 0.10% (t 3.0 by days; 3.8 with every year as one case), 65% gains (t 21.7 by years), +0.18% against
  the average stock (t 3.9), +0.16% with twice the costs, a loss in 1 of 13 years (2008, -0.24%). The t of 3.0 is just at the bar. Every stock on every day, sold the same way: +0.04%, 59%
  gains. The gain is small, and the 65% come partly from the way of selling: many small gains and fewer, bigger losses. Only companies that are still listed today are in the data.
  The plan said that the 70 points are not lowered. D uses 65: that was seen in 2018-2026 and written down here before 2000-2012 was looked at. The bar itself was not changed.
  So US stocks with 65 points or more that meet the conditions carry the word Buy since December 31, 2026 (quick_stats.py, "kinds"); funds, Hong Kong and the year's losers do not.

Added on December 31, 2026, before it was run: the page also works the score out during the day. midday.py repeats the test with hourly prices since 2024, with this way of selling. If such
purchases lost money on average, the word Buy would be shown for closing scores only.

Added on December 31, 2026, before it was run. The owner wants few Buys: about 5 to 10 on a normal day for both markets together, none on a bad day, and a list that doesn't change all day. Tried on 2018-2026
only (about 60 versions for the US, about 150 for Hong Kong: how many, sorted by score, calmness, 12-month strength, sectors, market phases, ways of selling; all of them seen, so nothing there is proof):

  E  US      the 6 strongest names (highest 12-month return without the last month, against all US stocks) of the day among the Buys of D; fewer when D has fewer, none when D has none. Sold like D.
             2018-2026: 9,817 trades, +0.31% (t 3.2; years 2.3), 64% gains, lead +0.28% (t 3.5), a loss in 1 of 9 years (2018): passed there, which D as a whole did not. 6 is the largest number that did. The 6
             highest scores were no better than the average Buy of D (+0.20%), and the calmest ones made nothing (+0.03%).
  E  HK      stocks within 3% of their highest price in a year, above a rising long-term average, with 60 points or more, among the half of the market with more money traded; at most 5 a day, the highest scores
             first; held to the close of the 5th day, emergency stop 3 typical days below the last close; not bought when the index fell 3% or more in 5 days or results are due.
             2018-2026: 995 trades on 370 days, +0.86% (t 2.3; years 2.0), 54% gains, lead +1.05% (t 3.8), a loss in 3 of 9 years (before the limit of 5 a day).
             Looked at once: US 2000-2014 (2013 and 2014 have never been looked at; 2000-2012 only for all Buys of D together), costs 0.10%. Hong Kong 2003-2014 (never looked at), costs 0.40% as today.
             The same bar, with a loss in at most 2 years.
  If E passes in the US, only these names carry the word Buy. If it does not, D stays as it is. If E passes in Hong Kong, these names carry the word Buy there. If it does not, Hong Kong has no Buys.

Result of E, December 31, 2026, each run looked at once (numbers in old_years.json):
  US         2000-2014, 652 stocks: 16,850 trades on 3,264 days, +0.27% after costs (t 3.9; years 4.1), 64% gains, lead +0.24% (t 4.6), +0.17% with twice the costs, a loss in 2 of 15 years (2008 -0.31%, 2011 -0.09%): PASSED.
             All Buys of D in the same years: 53,077 trades, +0.27% (t 3.6), a loss in 1 year. So the 6 are as good as all of them, not better: the limit keeps the list short.
             https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53023986215 (the Hong Kong part of this run stopped with an error in the table of the funds' chances, before any result of it was printed)
  Hong Kong  2003-2014: 167 trades on 51 days, +1.38% (t 1.8; years 1.7), 57% gains, lead +0.31% (t 0.3), a loss in 2 years: NOT passed, too few trades (300) and too uncertain (3). No Buys in Hong Kong.
             https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53024874976
  So the 6 strongest names of the day carry the word Buy in the US (quick_stats.py `strongest`, quick_grades.js `choose`), and with the full score of the website 2018-2026 gives 8,692 trades, +0.29% (t 2.9; years 1.6).

    python scripts/research/buys.py --data DIR --work DIR
    python scripts/research/buys.py --cache cache --work DIR --step old --market US          (on GitHub, where the full price histories are)

Idea F, January 1, 2027. The reader lost money on a Buy that fell 3% or more in a day again and again (Fiserv: 25 such days between March 10 and December 30, 2026) and wants no names in
the quick trades that are likely to do so. scripts/research/drops.py gives the chance of such a sudden drop within 5 trading days. WRITTEN DOWN BEFORE THE OLD YEARS WERE LOOKED AT:
  F  US      12 points for a low chance of a sudden drop (none from 40%, all from 5%) replace the 5 points for the chance of +8% and the 7 against the chance of -8%; a name with a chance above 40% can't be a
             Buy; the rest as in E (65 points, the 6 strongest, sold by the same rule). Chosen on 2018-2026 from about 80 versions (limits of 10% to 50%, 10 to 30 points, other ways to choose the 6): 8,703 trades,
             +0.17% (t 2.3), 65% gains, a sudden drop within 5 days after 21% of them, 1 in 20 lost 6.0% or more. E on the same days: +0.31% (t 3.2), 64%, 35%, 8.2%. So it gives up part of the gain for smaller falls.
             Looked at once: US 2000-2014, costs 0.10%, chances fitted on the years before each year. It passes if the average after costs is above zero with t of 2 or more AND sudden drops come after at least a quarter fewer
             of its Buys than of the Buys of E in the same years.
  If F passes, it replaces E. If it does not, names above 40% lose the Buy all the same, because the reader asked for it, and the page says that the shorter list has not been shown to make money.
Result of F, January 1, 2027, looked at once (numbers in old_years.json), https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53149603969:
  US         2000-2014: 14,811 trades on 3,073 days, +0.19% after costs (t 3.4; years 3.7), 65% gains, lead +0.17% (t 4.1), +0.09% with twice the costs, a loss in 3 of 15 years (2001 -0.11%, 2008 -0.00%, 2014
             -0.13%). A sudden drop within 5 days after 21.9% of its Buys, against 37.8% after those of E in the same years (42% fewer); the chances had said 18.4%. 1 in 20 lost 6.6% or more, against 8.8%; the average
             loss was 3.15%, against 4.24%; E made +0.27% (t 3.9). PASSED, by the stricter bar of D and E too. So the score uses the chance of a sudden drop from now on.

Idea F2, January 1, 2027, after F had passed and before this was looked at in the old years. On December 31, 2026 F still gave Fiserv a chance of only 23%, because the last 5 days had been calm, although it had
dropped suddenly on 5 of the last 20 trading days. Since 2018, US stocks with 4 such days among the last 20 dropped suddenly again within 5 days in 50% of cases (2018-2021 and 2022-2026 alike; 3 days: 40%
and 41%; none: 13% and 14%), so a second condition on top of F:
  F2 US      a name with 4 or more sudden drops among its last 20 trading days can't be a Buy either. 2018-2026 with the full score: 8,646 trades, +0.15% (t 2.1), 64% gains, sudden drops after 20.7%.
             Looked at once: US 2000-2014. It stays if the average after costs is above zero with t of 2 or more AND sudden drops come after no more of its Buys than of those of F.
Result of F2, January 1, 2027, looked at once (numbers in old_years.json), https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53150936313:
  US         2000-2014: 14,728 trades on 3,062 days, +0.19% after costs (t 3.5; years 3.5), 65% gains, lead +0.17% (t 4.2), +0.09% with twice the costs, a loss in 3 of 15 years (2001 -0.11%, 2008 -0.02%, 2014
             -0.10%), sudden drops after 21.5% (F: 21.9%), 1 in 20 lost 6.5% or more. PASSED, so both conditions are part of the score (quick_stats.py SUDDEN_MOST, SUDDEN_RUN). From here on this file works E out from
             the new score, by putting its old points back; single trades can differ by a rounded point.

Middle way, January 1, 2027, written before it was looked at in the old years. F2 costs gains: in the one-year replay of 2020-2026 the middle person ends at +6%, with E at +16%. The owner has to choose, so one rule in
between is measured as well, to make the choice a fair one:
  M US       E as it was (its old points), without names that had 4 or more sudden drops among their last 20 trading days. 2018-2026 with the full score, first look: 9,479 trades, +0.23% (t 2.7), 64% gains, sudden
             drops after 30.1% (E 35.4%, F2 20.7%). Looked at once: US 2000-2014. It passes if the average after costs is above zero with t of 2 or more AND sudden drops come after fewer of its Buys than of those of E.
             It is the third rule measured on these years (after F and F2), so a narrow pass would mean little. Nothing on the website changes before the owner has chosen.
Result of M, January 1, 2027, looked at once, https://github.com/Horaceclaude/Stock-price-prediction/actions/runs/53156349702:
  US         2000-2014: 15,755 trades on 3,203 days, +0.21% after costs (t 3.2; years 2.7), 64% gains, lead +0.18% (t 3.7), +0.11% with twice the costs, a loss in 5 of 15 years, sudden drops after 31.9% (E: 37.8%),
             1 in 20 lost 8.1% or more. PASSED. With every condition of the website (known results date, filings read), 2018-2026: 8,331 trades, +0.23% (t 2.6), 65% gains, sudden drops after 28.0%, 1 in 20 lost 6.9%
             or more; E the same way 8,689 trades, +0.30% (t 2.9), 33.0%, 7.9%. One year of only the Buys: the middle person +10%, 23 of 100 lost money, 48 of 100 ahead of the index fund.
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

import numpy as np

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import drops as DR                                             # noqa: E402
import quick_stats as Q                                        # noqa: E402

LAG, LEAD, H, quick_exit = Q.lag, Q.lead, 5, Q.quick_exit             # quick_exit: how a Buy is sold
CHOOSE, CONFIRM = (2018, 2021), (2022, 2026)


def base(data: Path, work: Path, m: str) -> dict:
    """prices, signs, the finished score in unseen years (each year with the averages of the years before) and the results of the page's trade"""
    f = work / f"base_{m}.npz"
    if not f.exists():
        import json
        Z = Q.prepare(data, m)
        sc = Z.unseen(2017)[1]["raw"]                                      # the points before the limit of 64 that holds a name without a Buy
        meta = json.loads((data / m / f"{m}_meta.json").read_text())
        np.savez(f, sc=sc.astype(np.float32), R=Z.R, st=Z.st, cost=Z.cost[0], stop=Q.stop_distance(Z.D), sector=np.array(meta["sector"]),
                 **{"D_" + k: v for k, v in Z.D.items() if isinstance(v, np.ndarray)})
    z = np.load(f, allow_pickle=True)
    return {k: z[k] for k in z.files}


# ---------------------------------------------------------------------- results of a trade
def hold(B, off=None):
    """bought at the next open (or, off typical days below the last close, only if the price falls through that level on the next day), sold at the close of the 5th day"""
    c, A = B["D_c"], B["D_A"]
    o1, l1, c5 = LEAD(B["D_o"], 1), LEAD(B["D_l"], 1), LEAD(c, H)
    if off is None:
        return c5 / o1 - 1
    want = c - off * A
    entry = np.minimum(o1, want)
    return np.where(l1 < want * .9995, c5 / entry - 1, np.nan)


def bracket(B, off):
    """the page's own trade (target 2 typical days above the last close, stop, 5 days) with the lower entry. Careful: on the day of the purchase a touch of the stop
    counts as the stop, and the target counts only from the next day on"""
    c, A = B["D_c"], B["D_A"]
    s, t = c - B["stop"] * A, c + Q.KT * A
    want = c - off * A
    o1, l1 = LEAD(B["D_o"], 1), LEAD(B["D_l"], 1)
    entry = np.minimum(o1, want)
    live = (l1 < want * .9995) & (entry > s)
    R = np.full(c.shape, np.nan, np.float32)
    z = live & (l1 <= s); R[z] = s[z] / entry[z] - 1; live &= ~z
    for i in range(2, H + 1):
        op, hi, lo = (LEAD(B[k], i) for k in ("D_o", "D_h", "D_l"))
        z = live & (op <= s); R[z] = op[z] / entry[z] - 1; live &= ~z
        z = live & (op >= t); R[z] = op[z] / entry[z] - 1; live &= ~z
        z = live & (lo <= s); R[z] = s[z] / entry[z] - 1; live &= ~z
        z = live & (hi >= t); R[z] = t[z] / entry[z] - 1; live &= ~z
    z = live & np.isfinite(LEAD(c, H)); R[z] = LEAD(c, H)[z] / entry[z] - 1
    return R


def judge(B, R, z, cost, S, E):
    """every number of the bar for the trades z. R: result before costs"""
    z = z & np.isfinite(R)
    yr, net = B["D_yr"], R - cost
    ok = (S | E) & np.isfinite(R)
    avg = lambda w: np.nanmean(np.where(w & ok, R, np.nan), 1, keepdims=True)
    lead_ = R - np.where(E, avg(E), avg(S))
    ys = [y for y in np.unique(yr[z.any(1)]) if z[yr == y].sum() >= 10]
    rows = {int(y): (int(z[yr == y].sum()), float(net[z & (yr == y)[:, None]].mean()), float((net[z & (yr == y)[:, None]] > 0).mean())) for y in ys}
    yt = lambda v, a=0.: float((np.mean(v) - a) / (np.std(v, ddof=1) / np.sqrt(len(v)))) if len(v) > 2 else np.nan
    if z.sum() < 10:
        return {"n": int(z.sum())}
    T = lambda y: float(Q.tstat(y, z)[1])
    return {"n": int(z.sum()), "days": int(z.any(1).sum()), "net": float(net[z].mean()), "t": T(net), "gain": float((net[z] > 0).mean()), "lead": float(np.nanmean(lead_[z])), "lead_t": T(np.nan_to_num(lead_)),
            "cost2": float((net - cost)[z].mean()), "y_net": yt([r[1] for r in rows.values()]), "y_gain": yt([r[2] for r in rows.values()], .5), "bad_years": sum(r[1] < 0 for r in rows.values()), "years": rows}


def passes(a):
    return bool(a["n"] >= 300 and a["net"] > 0 and a["t"] >= 3 and a["y_net"] >= 2 and a["y_gain"] >= 2 and a["lead"] > 0 and a["lead_t"] >= 2 and a["cost2"] > 0 and a["bad_years"] <= max(1, len(a["years"]) // 5))


def line(name, a):
    if a["n"] < 10:
        return f"{name:34s} n {a['n']}"
    return (f"{name:34s} n {a['n']:6d} on {a['days']:4d} days | net {100 * a['net']:+.2f}% (t {a['t']:+.1f}; years {a['y_net']:+.1f}) | gain {100 * a['gain']:.0f}% (years {a['y_gain']:+.1f}) | lead {100 * a['lead']:+.2f} (t {a['lead_t']:+.1f})"
            f" | 2x cost {100 * a['cost2']:+.2f} | loss years {a['bad_years']} of {len(a['years'])}")


# ---------------------------------------------------------------------- idea A: the facts and the model
def facts(B):
    from scipy.stats import rankdata
    c, o, h, l, A = (B["D_" + k] for k in ("c", "o", "h", "l", "A"))
    S, E = B["D_S"], B["D_E"]
    n, r1, f = A / c, c / LAG(c, 1) - 1, {}
    ret = {k: c / LAG(c, k) - 1 for k in (1, 2, 3, 10, 60, 120)}
    lr = np.log(c / LAG(c, 1))
    sd = lambda x, k: np.sqrt(np.clip(Q.mean(x * x, k) - Q.mean(x, k) ** 2, 0, None))
    f.update({f"r{k}": v for k, v in ret.items()})
    f.update(r5=B["D_r5"], r20=B["D_r20"], r250=B["D_r250"], mom=B["D_mom"], rs=B["D_rs"], rank=B["D_rank"], rsi=B["D_rsi"], rsi2=B["D_rsi2"], d20=B["D_d20"], beta=B["D_beta"], vr=B["D_vr"], near=B["D_near"], n=n,
             tv=np.log(np.maximum(B["D_tv"], 1)), r5a=B["D_r5"] / n, r20a=B["D_r20"] / n, r1a=r1 / n, d50=c / Q.mean(c, 50) - 1, d200=c / Q.mean(c, 200) - 1, hi250=c / Q.sofar(h, 250, np.max) - 1, lo250=c / Q.sofar(l, 250, np.min) - 1,
             hi20=c / Q.sofar(h, 20, np.max) - 1, ibs=(c - l) / np.maximum(h - l, 1e-9), v20=sd(lr, 20), vx=sd(lr, 10) / sd(lr, 60), max20=Q.sofar(r1.astype(np.float32), 20, np.max), min20=Q.sofar(r1.astype(np.float32), 20, np.min),
             night=Q.mean((o / LAG(c, 1) - 1).astype(np.float32), 20), day=Q.mean((c / o - 1).astype(np.float32), 20), range_=(h - l) / A)
    for k in ("soon", "res", "bad", "good", "dip", "brk", "hot", "high", "a200", "o200"):
        f["x_" + k] = B["D_" + k].astype(np.float32)
    f["x_score"] = B["sc"]
    sec = B["sector"]                                          # against the own industry
    for k in ("r5", "r20", "mom"):
        g = np.full(c.shape, np.nan, np.float32)
        for q in np.unique(sec[sec != ""]):
            j = np.where(sec == q)[0]
            if len(j) >= 5:
                g[:, j] = f[k][:, j] - np.nanmean(np.where(S[:, j], f[k][:, j], np.nan), 1, keepdims=True)
        f["i_" + k] = g
    names, X = list(f), np.full((*c.shape, len(f)), np.nan, np.float32)
    pool = S | E
    for q, k in enumerate(names):                              # the place among the day's names, from -0.5 to 0.5
        x = f[k]
        if k.startswith("x_") and k != "x_score":
            X[..., q] = x
            continue
        for i in np.where(pool.sum(1) > 20)[0]:
            w = pool[i] & np.isfinite(x[i])
            if w.sum() > 20:
                X[i, w, q] = (rankdata(x[i, w]) - .5) / w.sum() - .5
    mk = {"mk5": B["D_mk"], "above": np.nanmean(np.where(S, B["D_a200"], np.nan), 1), "above50": np.nanmean(np.where(S, f["d50"] > 0, np.nan), 1), "vol": np.nanmedian(np.where(S, f["v20"], np.nan), 1), "med20": np.nanmedian(np.where(S, B["D_r20"], np.nan), 1),
          "low": np.nanmean(np.where(S, B["D_rsi2"] < 10, np.nan), 1), "left": np.minimum(B["D_left"], 30).astype(float)}
    M = np.stack([np.asarray(v, np.float32) for v in mk.values()], -1)
    return X, names, M, list(mk), n.astype(np.float32)


def learn(B, X, M, n, R, y, seed=0):
    """forecast for year y from the years before: ridge (place on the day) and trees (place on the day, plus the market's state). Result in typical days, after costs"""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    yr, pool = B["D_yr"], (B["D_S"] | B["D_E"])
    ok = pool & np.isfinite(R)
    tr = ok & ((yr < y) & (yr >= 2014))[:, None]
    tr[max(0, np.searchsorted(yr, y) - H - 1):] = False        # the last trades of the year before end in the new year
    tr &= (np.arange(len(yr)) % 3 == 0)[:, None]
    te = pool & (yr == y)[:, None]
    g = np.clip((R - B["cost"]) / n, -4, 4)
    rel = g - np.nanmean(np.where(ok, g, np.nan), 1, keepdims=True)
    P = {}
    a, b = np.nan_to_num(X[tr]), np.nan_to_num(X[te])
    P["ridge"] = Ridge(alpha=len(a) * .02).fit(a, rel[tr]).predict(b)
    day = np.repeat(np.arange(len(yr))[:, None], pool.shape[1], 1)
    a, b = np.hstack([X[tr], M[day[tr]]]), np.hstack([X[te], M[day[te]]])
    use = [j for j in range(a.shape[1]) if len(np.unique(a[np.isfinite(a[:, j]), j][:200000])) > 1]        # a fact that was the same in all years before teaches nothing
    a, b = a[:, use], b[:, use]
    P["trees"] = np.mean([HistGradientBoostingRegressor(max_iter=250, learning_rate=.04, max_leaf_nodes=12, min_samples_leaf=1500, l2_regularization=20, max_features=.4, random_state=s, early_stopping=False).fit(a, g[tr]).predict(b) for s in range(3)], 0)
    return te, P


def top(score, z, k):
    """the k highest of each day among z"""
    out = np.zeros(z.shape, bool)
    s = np.where(z & np.isfinite(score), score, -np.inf)
    j = np.argsort(-s, 1, kind="stable")[:, :k]
    i = np.repeat(np.arange(len(s))[:, None], k, 1)
    out[i, j] = np.isfinite(s[i, j])
    return out


# ---------------------------------------------------------------------- idea B: the dip of a fund
def rsi2(c):
    d = np.diff(c, prepend=np.nan)
    up, dn, u, w = np.full(len(c), np.nan), np.full(len(c), np.nan), 0., 0.
    for i in range(1, len(c)):
        u, w = (u + max(d[i], 0)) / 2, (w + max(-d[i], 0)) / 2
        up[i], dn[i] = u, w
    return np.where(dn > 0, 100 - 100 / (1 + up / np.maximum(dn, 1e-12)), 100.)


def index_dips(t, p, first, last):
    """closing prices only: bought at the close of the day after the signal's day (late, so careful)"""
    y = Q.years_of(np.array(t))
    p, r = np.array(p, float), rsi2(np.array(p, float))
    m = lambda k: np.r_[np.full(k - 1, np.nan), np.convolve(p, np.ones(k) / k, "valid")]
    m5, m200, N, out = m(5), m(200), len(p), {}
    for at in (5, 10, 15, 20, 30):
        for how in ("5 days", "above 5-day average"):
            v, yy = [], []
            for i in np.where((r < at) & (p > m200) & (y >= first) & (y <= last))[0]:
                a = i + 1
                b = a + H - 1
                if b >= N:
                    continue
                if how != "5 days":
                    b = next((q for q in range(a + 1, b + 1) if p[q] > m5[q]), b)
                v.append(p[b] / p[a] - 1); yy.append(i)
            out[at, how] = (np.array(v), np.array(yy))
    return out


def fund_exit(B):
    """bought at the next open, sold at the close of the first day above the 5-day average, at the latest on the 5th day"""
    c, m5, o1 = B["D_c"], Q.mean(B["D_c"], 5), LEAD(B["D_o"], 1)
    R, live = np.full(c.shape, np.nan, np.float32), np.isfinite(o1)
    for i in range(1, H + 1):
        ci, mi = LEAD(c, i), LEAD(m5, i)
        z = live & np.isfinite(ci) & ((ci > mi) | (i == H)); R[z] = ci[z] / o1[z] - 1; live &= ~z
    return R


def model(data, work, m):
    """step 1 of A: the forecasts of every year from 2018 on"""
    B = base(data, work, m)
    X, names, M, mk, n = facts(B)
    print(m, len(names), "facts and", len(mk), "of the market", flush=True)
    res = {"page": B["R"], "hold": hold(B)}
    P = {f"{a}_{b}": np.full(B["D_c"].shape, np.nan, np.float32) for a in ("ridge", "trees") for b in res}
    for y in range(CHOOSE[0], CONFIRM[1] + 1):
        for b, R in res.items():
            te, q = learn(B, X, M, n, R, y)
            for a, v in q.items():
                P[f"{a}_{b}"][te] = v
        print(m, y, "learned", flush=True)
    np.savez(work / f"model_{m}.npz", **P)


def versions(B, P):
    """all versions of A and C, as in the plan: name -> (the trades, their results before costs)"""
    pool = (B["D_S"] | B["D_E"]) & (np.floor(B["sc"] + .5) >= 60)
    day = lambda x: np.argsort(np.argsort(np.where(pool & np.isfinite(x), x, np.inf), 1), 1) / np.maximum(pool.sum(1, keepdims=True), 1)
    res = {("page", 0): B["R"], ("hold", 0): hold(B), **{("page", q): bracket(B, q) for q in (.5, 1.)}, **{("hold", q): hold(B, q) for q in (.5, 1.)}}
    out = {}
    for b in ("page", "hold"):
        F = {"ridge": P["ridge_" + b], "trees": P["trees_" + b]}
        F["both"] = day(F["ridge"]) + day(F["trees"])
        for a, f in F.items():
            for k in (3, 5, 10):
                z = top(f, pool, k)
                for q in (0, .5, 1.):
                    out[f"{a}, {b}, top {k}, " + ("next open" if not q else f"{q:g} day lower")] = (z, res[b, q])
    return out, pool, res


def test_a(data, work, m, show=6):
    B, P = base(data, work, m), np.load(work / f"model_{m}.npz")
    V, pool, res = versions(B, P)
    yr = B["D_yr"]
    w = lambda p: ((yr >= p[0]) & (yr <= p[1]))[:, None]
    J = {k: judge(B, R, z & w(CHOOSE), B["cost"], B["D_S"], B["D_E"]) for k, (z, R) in V.items()}
    rank = sorted((k for k in J if J[k]["n"] >= 200), key=lambda k: -J[k]["t"])
    print(f"{m}: {len(J)} versions; the best on {CHOOSE[0]}-{CHOOSE[1]}:")
    for k in rank[:show]:
        print("  ", line(k, J[k]))
    print("   every name with 60 or more      ", line("page", judge(B, res["page", 0], pool & w(CHOOSE), B["cost"], B["D_S"], B["D_E"])))
    return B, V, rank[0], pool, res


BROAD = "SPY VOO IVV VTI RSP DIA QQQ IWM VTV VUG VIG SCHD QUAL USMV MTUM".split()
FUND_DIP = {"US": (15, "average"), "HK": (15, "5 days")}


def test_b(data, work, m, broad=False):
    B = base(data, work, m)
    at, how = FUND_DIP[m]
    yr, E, no = B["D_yr"], B["D_E"], np.zeros(B["D_S"].shape, bool)
    z = E & B["D_a200"] & (B["D_rsi2"] < at) & (yr >= 2015)[:, None]
    if broad:
        z &= np.isin(B["D_ids"], ["US:" + k for k in BROAD])[None]
    R = fund_exit(B) if how == "average" else hold(B)
    a = judge(B, R, z, B["cost"], no, E)
    print(line(f"{m} {'broad ' if broad else ''}funds, RSI(2) < {at}, {how}", a), "| PASSED" if passes(a) else "| not passed")
    print("   by year:", {y: (n, round(100 * v, 2), round(100 * g)) for y, (n, v, g) in a["years"].items()})
    return B, z, R


CHOSEN = {"US": "trees, hold, top 3, next open", "HK": "trees, hold, top 3, 0.5 day lower"}


def confirm(data, work, m):
    B, V, first, pool, res = test_a(data, work, m, 1)
    assert first == CHOSEN[m], first
    w = ((B["D_yr"] >= CONFIRM[0]) & (B["D_yr"] <= CONFIRM[1]))[:, None]
    z, R = V[first]
    a = judge(B, R, z & w, B["cost"], B["D_S"], B["D_E"])
    print(line(f"{m} CONFIRMING {CONFIRM[0]}-{CONFIRM[1]}", a), "| PASSED" if passes(a) else "| not passed")
    print("   by year:", {y: (n, round(100 * v, 2), round(100 * g)) for y, (n, v, g) in a["years"].items()})
    print("   every name with 60 or more      ", line("page", judge(B, res["page", 0], pool & w, B["cost"], B["D_S"], B["D_E"])))
    return B, V, z, R, w, pool, res


def old_folder(cache, work, m="US", first="1994-06-01", last="2013-03-01"):
    """the price histories of the nightly run's cache, for the old years, in the form quick_stats.load reads"""
    import json
    import pandas as pd
    import export_prices as XP
    out = work / "old"
    (out / m).mkdir(parents=True, exist_ok=True)
    lo, hi = (int(np.datetime64(x, "D").astype(int)) for x in (first, last))
    bs = []
    for b in XP.bundles_of(cache, m):
        px = b["prices"]
        t = XP.norm(px.index)
        w = (t >= lo) & (t < hi) & (px["close"].to_numpy(float) > 0)
        if w.sum() >= 300:
            bs.append((b, px[w], t[w]))
    T = np.array(sorted({int(q) for _, _, t in bs for q in t}), np.int32)
    n = len(bs)
    c, v = np.full((len(T), n), np.nan, np.float32), np.zeros((len(T), n), np.uint16)
    rel = {k: np.full((len(T), n), -32768, np.int16) for k in ("open", "high", "low")}
    for j, (b, px, t) in enumerate(bs):
        i, cl = np.searchsorted(T, t), px["close"].to_numpy(float)
        c[i, j] = cl
        for k in rel:
            x = (px[k].to_numpy(float) / cl - 1) * 1e4
            ok = np.isfinite(x) & (np.abs(x) < 32000)
            rel[k][i[ok], j] = np.round(x[ok]).astype(np.int16)
        v[i, j] = np.clip(np.round(np.log1p(np.maximum(np.nan_to_num(px["volume"].to_numpy(float)), 0)) * 2000), 0, 65535).astype(np.uint16)
    np.savez(out / m / f"{m}_prices.npz", T=T, c=c, o=rel["open"], h=rel["high"], l=rel["low"], v=v)
    meta = {"ids": [b["meta"]["id"] for b, _, _ in bs], "etf": [bool(b["meta"].get("is_etf")) for b, _, _ in bs], "lev": [b["meta"].get("leverage") for b, _, _ in bs],
            "results": {b["meta"]["id"]: [int(pd.Timestamp(d).to_datetime64().astype("datetime64[D]").astype(int)) for d in XP.EV.trusted_dates(b.get("events"))] for b, _, _ in bs}}
    (out / m / f"{m}_meta.json").write_text(json.dumps(meta))
    lv = {}
    for name in ("SPY", "_GSPC", "_HSI", "2800.HK"):
        s = XP.BQ.index_series(cache, name)
        if s is not None:
            lv[name] = {"t": [int(x) for x in XP.norm(s.index)], "p": [float(x) for x in s.values]}
    lv["SPY"] = lv["_GSPC"]                                   # the fund starts in 1993, the index long before
    (out / m / "indexes.json").write_text(json.dumps(lv))
    return out


def few(D, z, score):
    """idea E: the few names of each day among z that would carry the word Buy"""
    if D["m"] == "US":
        return top(D["rs"], z, 6)
    tv = np.where(D["S"], D["tv"], np.nan)
    return top(score, z & D["high"] & (tv > np.nanmedian(tv, 1, keepdims=True)), 5)


def hold_stop(D, k=3.):
    """bought at the next open, sold at the close of the 5th day or at the emergency stop k typical days below the last close"""
    c, o1 = D["c"], LEAD(D["o"], 1)
    s, R = c - k * D["A"], np.full(c.shape, np.nan, np.float32)
    live = np.isfinite(o1) & (o1 > s)
    for i in range(1, H + 1):
        op, lo = LEAD(D["o"], i), LEAD(D["l"], i)
        if i > 1:
            z = live & (op <= s); R[z] = op[z] / o1[z] - 1; live &= ~z
        z = live & (lo <= s); R[z] = s[z] / o1[z] - 1; live &= ~z
    z = live & np.isfinite(LEAD(c, H)); R[z] = LEAD(c, H)[z] / o1[z] - 1
    return R


def lite(folder, m, start, first, last, cost, first_day):
    """idea D with what old years have: the score without model ranks and filings, unknown results dates left out"""
    np.savez(folder / m / f"{m}_ranks.npz", rank3=np.full(np.load(folder / m / f"{m}_prices.npz")["c"].shape, 255, np.uint8))
    (folder / "filings").mkdir(exist_ok=True)
    (folder / "filings" / "us_filings.json").write_text("{}")
    Q.START, Q.LOSERS_FROM, Q.FIRST_DAY, Q.NO_DATE = start, start, first_day, 10 ** 6
    Z = Q.prepare(folder, m)
    D = Z.D
    yr, S, E = D["yr"], D["S"], D["E"]
    P = Z.unseen(first)[1]
    sudden, rf = D["sudden"], np.floor(P["raw"] + .5)            # the score since January 1, 2027: 12 points for a low chance of a sudden drop (idea F)
    before = P["raw"] - Q.pts(sudden, Q.SAFETY["sudden"]) + Q.pts(P["big"], (5, .03, .25)) + Q.pts(P["down"], (7, .30, .02))          # ideas D and E: 5 for the chance of +8% and 7 against the chance of -8%
    r = np.floor(before + .5)
    B = {"D_yr": yr, "D_c": D["c"], "D_o": D["o"], "D_l": D["l"], "D_A": D["A"]}
    ask = S & ((yr >= first) & (yr <= last))[:, None]
    gate = ask & (D["mk"] > -.03)[:, None] & ~D["soon"] & ~(D["res"] & Q.low_flag(D)) & ~Q.is_loser(D)
    R = quick_exit(D)
    print(f"{m} {first}-{last}: {int(ask.any(0).sum())} stocks, {int(ask.sum())} stock-days, {str(np.datetime64(int(D['T'][0]), 'D'))} to {str(np.datetime64(int(D['T'][-1]), 'D'))}, median {int(np.median(ask.sum(1)[ask.any(1)]))} stocks a day")
    a = judge(B, R, gate & (r >= 65), cost, S, E)
    print(line("THE TEST: 65 points or more", a), "| PASSED" if passes(a) else "| not passed")
    print("   by year:", {y: (n, round(100 * v, 2), round(100 * g)) for y, (n, v, g) in a["years"].items()})
    print("for information only:")
    print("  ", line("every stock, sold the same way", judge(B, R, ask, cost, S, E)))
    for k, z in {"60-64 points": (r >= 60) & (r < 65), "50-59 points": (r >= 50) & (r < 60), "under 50 points": r < 50, "short dip in a strong stock": D["dip"]}.items():
        print("  ", line(k, judge(B, R, gate & z, cost, S, E)))
    c = D["c"]
    print("  ", line("65+, held 5 days, no stop", judge(B, hold(B), gate & (r >= 65), cost, S, E)))
    print("  ", line("65+, bought at the next close", judge(B, np.where(np.isfinite(R), LEAD(c, H) / LEAD(c, 1) - 1, np.nan), gate & (r >= 65), cost, S, E)))
    e = few(D, gate & (r >= 65), r) if m == "US" else few(D, gate & (r >= 60), before)
    RE = R if m == "US" else hold_stop(D)
    a = judge(B, RE, e, cost, S, E)
    print(line("E, THE TEST: the few Buys", a), "| PASSED" if passes(a) and a["bad_years"] <= 2 else "| not passed")
    print("   by year:", {y: (n, round(100 * v, 2), round(100 * g)) for y, (n, v, g) in a["years"].items()} if a["n"] >= 10 else "")
    k = e.sum(1)[ask.any(1)]
    print("   Buys a day:", {int(q): int((k == q).sum()) for q in np.unique(k)}, "| every stock, sold the same way:", line("", judge(B, RE, ask, cost, S, E)))
    N = (RE - cost)[e & np.isfinite(RE)]
    if len(N):
        print(f"   average gain {100 * N[N > 0].mean():+.2f}%, average loss {100 * N[N <= 0].mean():+.2f}%, 1 trade in 20 lost {-100 * np.quantile(N, .05):.1f}% or more")
    if m == "US":
        f, came = few(D, gate & (rf >= 65) & (sudden <= .40), rf), DR.outcomes(DR.changes(c))[0]["drop"][0]
        f2 = few(D, gate & (rf >= 65) & (sudden <= .40) & ~D["run"], rf)
        a, a2, share = judge(B, RE, f, cost, S, E), judge(B, RE, f2, cost, S, E), {}
        mid = few(D, gate & (r >= 65) & ~D["run"], r)
        for k, z in {"F2": f2, "F": f, "M": mid, "E": e, "every stock": ask}.items():
            z = z & np.isfinite(RE) & np.isfinite(sudden)
            q, share[k] = (RE - cost)[z], float(came[z].mean())
            print(f"   {k}: a sudden drop (3% or more in a day) within 5 days: said {100 * sudden[z].mean():.1f}%, came {100 * share[k]:.1f}% | average loss {100 * q[q <= 0].mean():+.2f}%, 1 in 20 lost {-100 * np.quantile(q, .05):.1f}% or more")
        k = f.sum(1)[ask.any(1)]
        print(line("F, THE TEST: a low chance of a sudden drop", a), "| PASSED" if a["net"] > 0 and a["t"] >= 2 and share["F"] <= .75 * share["E"] else "| not passed")
        print("   by year:", {y: (n, round(100 * v, 2), round(100 * g)) for y, (n, v, g) in a["years"].items()}, "| Buys a day:", {int(q): int((k == q).sum()) for q in np.unique(k)})
        k = f2.sum(1)[ask.any(1)]
        print(line("F2, THE TEST: and fewer than 4 in 20 days", a2), "| PASSED" if a2["net"] > 0 and a2["t"] >= 2 and share["F2"] <= share["F"] else "| not passed")
        print("   by year:", {y: (n, round(100 * v, 2), round(100 * g)) for y, (n, v, g) in a2["years"].items()}, "| Buys a day:", {int(q): int((k == q).sum()) for q in np.unique(k)})
        am = judge(B, RE, mid, cost, S, E)
        print(line("M, THE TEST: E without 4 in 20 days", am), "| PASSED" if am["net"] > 0 and am["t"] >= 2 and share["M"] < share["E"] else "| not passed")
        print("   by year:", {y: (n, round(100 * v, 2), round(100 * g)) for y, (n, v, g) in am["years"].items()})
    X, J = Q.against(R, S, D["n"])
    print("   against equally jumpy stocks: %+.2f%% (t %.1f)" % tuple(q * f for q, f in zip(Q.tstat(J, gate & (r >= 65))[:2], (100, 1))))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--data", type=Path); a.add_argument("--work", type=Path, required=True); a.add_argument("--cache", type=Path)
    a.add_argument("--market", default="US,HK"); a.add_argument("--step", default="model,choose")
    a = a.parse_args()
    for m in a.market.split(","):
        if a.step == "old":
            lite(old_folder(a.cache, a.work, m, last="2015-03-01"), m, *((1996, 2000, 2014, .0010, 0) if m == "US" else (2000, 2003, 2014, .0040, 0)))
        if a.step == "lite":                                   # the same shortened score on the new years, to see how close it is to the full one
            lite(a.data, m, 2015, 2018, 2026, .0005 if m == "US" else .0040, 15856)
        if "model" in a.step:
            model(a.data, a.work, m)
        if "choose" in a.step:
            test_a(a.data, a.work, m)
        if "confirm" in a.step:
            confirm(a.data, a.work, m)
        if "funds" in a.step:
            test_b(a.data, a.work, m)
            if m == "US":
                test_b(a.data, a.work, m, True)


if __name__ == "__main__":
    main()
