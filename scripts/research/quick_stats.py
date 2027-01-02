"""The history behind the quick-trade score: what happened in the 5 trading days after every similar day since 2015.

What a professional quick trade is (docs/QUICK_TRADE_GRADE.md): not "the price is low", but a good moment in a strong
stock, with odds that pay for the costs and a loss that is limited beforehand. The score asks five questions; every part
adds points and the most points add up to exactly 100:

  moment    0-30  is now a good moment? 10 is an ordinary day. A short dip in a strong rising stock, a breakout from a
                  quiet spell on heavy volume, good results (Hong Kong), the year-end rebound of the year's losers (US;
                  the bonus fades when the price has already run up); a price that has just run away gets less than 10
  strength  0-20  is it one of the strong ones? its 12-month return against all stocks of its market, and its trend
  odds      0-20  how likely and how big is the gain? chance of a gain after costs, average result
  news      0-10  is there a reason? 5 is neutral
  safety    0-20  what could go wrong? chance of a sudden drop (3% or more in a day, scripts/research/drops.py), support, results due, turnover

This script replays one fixed trade on 12 years of daily prices of every stock and fund on the site and writes
scripts/quick_stats.json, which site/quickgrade.js turns into chances:

  the trade   buy at the next day's open; sell at the target (2 typical days up), at the stop (just under the nearest
              support, 1 to 2 typical days down), or at the close of the 5th day. A typical day is ATR(14). Levels are
              measured from the last close; a gap through a level fills at the open; a day that touches both levels
              counts as the stop; no trade if the open is already beyond a level.
  tables      per market and situation: how often each result happened
  average     the index's usual next 5 days (by its own last 5 days and by the time of year; the smaller of two averages:
              its whole history, S&P 500 since 1970 and Hang Seng since 1986, and the years since 2003) plus the measured
              effect of each sign against equally jumpy stocks on the same day. Effects are measured in typical days (ATR) and
              so count more for jumpy stocks: this fitted calm, middle and jumpy stocks better than one percentage for all, in
              both markets. Every effect is shrunk by its own uncertainty: effect x t^2 / (1 + t^2); its standard error is not
              shrunk with it, so "95% sure" stays careful
  test        the finished score on every past stock-day, twice: "unseen years" (each year since 2020 is scored with averages
              and chances measured only on the years before it) and "all years" (measured on the same years: a description of
              the past, not a test). The points themselves were chosen after looking at all years, so the real future is
              likely to be somewhat worse than both
  moves       can it rise or drop? The share of stocks (and funds) that ended higher after 5 trading days, before costs and without
              target or stop, how much a score adds to it or takes away, and how far from its start the price usually ended
  kinds       a kind of moment earns the Buy label only on its own record. A Buy (65 points or more) is sold in another way than the trade
              above, because the fixed target and stop cost more than they saved (quick_exit): at the close of the first day that closes above
              its 5-day average, at the latest on the 5th day, or at an emergency stop 3 typical days below the last close. The kind must
              have passed the bar of scripts/research/buys.py on years nobody had looked at (2000-2012, old_years.json), and since 2018
              it must still have made money after costs and beaten the average stock of the same days, each with a t of at least 2. Until
              then its score stops at 64. "strict" counts every year as one case, because the trades of one year share most of their result

Only securities listed today are in the data (delisted ones are missing), so averages are a little too good; the effects
are measured between stocks on the same day, which removes most of that.

    python scripts/research/quick_stats.py --data DIR [--market US|HK] [--out scripts/quick_stats.json]

DIR holds the files of export_prices.py and export_filings.py (run on GitHub, where the nightly run's cache is) and,
for Hong Kong's announcements, hk_hist.json from export_hk_news.py (HKEXnews lists since 2022).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
OLD = Path(__file__).resolve().parent / "old_years.json"          # what buys.py found in 2000-2012, the years nobody had looked at
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import drops as DR                                              # noqa: E402
H, KT, KS = 5, 2.0, (1.0, 1.5, 2.0)
START = 2015
FIRST_DAY, LOSERS_FROM = 15856, 2013                            # the first day used (June 2013), the first year end used
GRID = np.round(np.arange(0, 8.01, .25), 2)                      # typical days, for "how far did it go"
EDGE = np.r_[-99, np.round(np.arange(-3.4, 3.41, .2), 2), 99]   # bins of the trade's result, in typical days
JUMPY = ((0, .015), (.015, .02), (.02, .03), (.03, .045), (.045, .065), (.065, .1))
SITS = ["due", "sell10", "sell", "results", "newshares", "good", "break", "dip", "own10", "own5", "slide", "none", "f_sell", "f_dip", "f_low", "f_none"]
STATES = ["normal", "fall3", "fall5", "yearend"]
# points: (most points, value that earns none, value that earns all)
MOMENT = {"most": 30, "usual": 10, "depth": (20, 5), "strong": (.5, .9), "rebound": 5, "break": (15, 5, 1.5, 3.0), "good": {"US": 10, "HK": 28}, "hot": (10, .05, .15, 70, 85)}
STRENGTH = {"rank": 14, "above200": 3, "50over200": 3}
ODDS = {"win": (10, .44, .56), "avg": (10, -.003, .004)}
NEWS = {"most": 10, "neutral": 5, "results": -2, "bad": -4, "market": 1, "event": -1}       # headlines and analysts (site/newsmath.js) have no past to test
# the chance of a sudden drop within the 5 days: 40% or more earns nothing and allows no Buy, 5% or less earns all. Until December 31, 2026 these 12 points were
# 5 for the chance of +8% and 7 against the chance of -8%: together they rewarded jumpy shares almost as much as they punished them (buys.py, idea F)
SAFETY = {"sudden": (12, .40, .05), "support": 2, "due": 3, "turnover": 3}
SUDDEN_MOST, SUDDEN_RUN = .40, (4, 20)                            # no Buy above this chance, nor after this many sudden drops in so many trading days (buys.py, idea F2)
COST = {"US": (.0005, .0003), "HK": (.0040, .0015)}            # round trip in the tests (stocks, funds): fees, stamp duty, spread and
                                                                # a little slippage, slightly more than the site's usual estimates
PLAN = {"US": -.0005, "HK": -.0010}                            # what using the stop costs on average (measured: plan minus holding)
GAP = {"US": 0.0, "HK": -.0005}                                # the average site stock against its index (trade_gap measures both together)
RECENT = 2003                                                   # the market's average is the smaller of its whole history and the years since then
NO_DATE = 270                                                   # no results for this many trading days: the next date is unknown
CALM = .6                                                       # the average result is never taken to be more than 0.6 of a typical day: what the calmest
                                                                # stocks really made in the market's best weeks (Hong Kong, turn of the year: 0.57)
# A Buy (65 or more) also needs: a kind of moment that has proven itself (see run); a known results date that is not within the week;
# official filings that could be read, without bad news or a fall on results; and a market that is not itself falling (index above -3%
# over 5 days). Otherwise the score stops at CAP. Where no kind has proven itself the page also says how sure we are that the average result is
# above zero (CONF is what would be needed). Until December 31, 2026 the line was 70; see scripts/research/buys.py, idea D, for why it is 65 now.
CONF = .95
BUY, WATCH, CAP, CAP_RISK = 65, 60, 64, 59
EXIT_STOP = 3.                                                  # a Buy's emergency stop: this many typical days (ATR) below the last close
PEOPLE, DRAWS, LOAN, CHASE = 250, 5, .06, .25                                         # people(): one year in trading days, people per start date, what borrowed money costs a year; chased(): a quarter of a typical day
RANGES = ((0, 30), (30, 40), (40, 50), (50, 60), (60, 65), (65, 101))


# ---------------------------------------------------------------------- small helpers
def lag(x, n): o = np.full(x.shape, np.nan, np.float32); o[n:] = x[:-n]; return o
def lead(x, n): o = np.full(x.shape, np.nan, np.float32); o[:-n] = x[n:]; return o
def clip01(x): return np.clip(np.nan_to_num(x, nan=0.0), 0, 1)
def pts(x, w): return w[0] * clip01((x - w[1]) / (w[2] - w[1]))
def shrink(b, se): t = b / se if se > 0 else 0; return b * t * t / (1 + t * t)


def sofar(x, n, f):
    from numpy.lib.stride_tricks import sliding_window_view as sw
    o = np.full(x.shape, np.nan, np.float32)
    o[n - 1:] = f(sw(x, n, axis=0), -1)
    return o


def mean(x, n):
    c = np.cumsum(np.where(np.isfinite(x), x, 0).astype(float), 0)
    k = np.cumsum(np.isfinite(x), 0)
    z = np.zeros((1, x.shape[1]))
    o = np.full(x.shape, np.nan, np.float32)
    o[n - 1:] = np.where(k[n - 1:] - np.vstack([z, k[:-n]]) == n, (c[n - 1:] - np.vstack([z, c[:-n]])) / n, np.nan)
    return o


def mean_known(x, n, least):
    """like mean, over the values that are known; at least `least` of the n must be."""
    ok, z = np.isfinite(x), np.zeros((1, x.shape[1]))
    c, k = np.vstack([z, np.cumsum(np.where(ok, x, 0).astype(float), 0)]), np.vstack([z, np.cumsum(ok, 0)])
    s, m, o = c[n:] - c[:-n], k[n:] - k[:-n], np.full(x.shape, np.nan, np.float32)
    o[n - 1:] = np.where(m >= least, s / np.maximum(m, 1), np.nan)
    return o


def wilder(x, n):
    o = np.full(x.shape, np.nan, np.float32)
    s, k = np.zeros(x.shape[1]), np.zeros(x.shape[1], int)
    for t in range(x.shape[0]):
        ok = np.isfinite(x[t])
        v = np.nan_to_num(x[t])
        k = np.where(ok, k + 1, 0)
        s = np.where(ok, np.where(k <= n, np.where(k == 1, 0, s) + v, (s * (n - 1) + v) / n), 0)
        s = np.where(ok & (k == n), s / n, s)
        o[t] = np.where(k >= n, s, np.nan)
    return o


def tstat(y, m, h=H):
    """pooled mean and its t: each day is one draw, overlapping weeks allowed for (Newey-West)."""
    m = m & np.isfinite(y)
    n = int(m.sum())
    if n < 30:
        return np.nan, np.nan, n
    mu = y[m].mean()
    x = np.where(m, y - mu, 0).sum(1)
    v = (x * x).sum()
    for q in range(1, h):
        v += 2 * (1 - q / h) * (x[q:] * x[:-q]).sum()
    return float(mu), float(mu / np.sqrt(max(v, 1e-18)) * n), n


def by_years(N, X, z, yr):
    """The strict count: every year is one case, however many trades it had. The trades of one year end share the same days and mostly rise or
    fall together, so 30 days of 6 years are 6 cases, not 30. Returns the years (trades, after costs, against the day's average stock, share
    with a gain), and for each of the last three its mean over the years and its t; for the gains the t is that of being above one half."""
    rows = {}
    for y in np.unique(yr[z.any(1)]):
        q = z & (yr == y)[:, None]
        if q.sum() >= 5:
            rows[str(int(y))] = [int(q.sum()), round(float(N[q].mean()), 4), round(float(np.nanmean(X[q])), 4), round(float((N[q] > 0).mean()), 4)]
    out = {"rows": rows}
    for i, (k, zero) in enumerate((("net", 0), ("extra", 0), ("gain", .5)), 1):
        v = np.array([r[i] for r in rows.values()])
        out[k] = [round(float(v.mean()), 4) if len(v) else None, round(float((v.mean() - zero) / max(v.std(ddof=1) / np.sqrt(len(v)), 1e-9)), 2) if len(v) > 2 else None]
    return out


def proven_by_years(a, t=2):
    """made money after costs, beat the average stock and rose more often than it fell, each beyond luck when every year counts once"""
    return all((a.get("strict") or {}).get(k, [None, None])[1] is not None and a["strict"][k][1] >= t for k in ("net", "extra", "gain"))


def last(a, k=5):
    o = a.copy()
    for i in range(1, k):
        o[i:] |= a[:-i]
    return o


def years_of(t): return np.array([np.datetime64(int(q), "D").astype(object).year for q in t])


def left_in_year(t, yr):
    """trading days left in the year after each day (0 on the last one); the current year from the calendar."""
    out, now = np.full(len(t), 99), yr.max()
    for y in np.unique(yr):
        k = np.where(yr == y)[0]
        out[k] = len(k) - 1 - np.arange(len(k)) if y < now else 99
    k = np.where(yr == now)[0]
    d = np.array([np.datetime64(int(q), "D") for q in t[k]])
    out[k] = np.busday_count(d, f"{now + 1}-01-01", holidays=[f"{now}-12-25"]) - 1
    return out


# ---------------------------------------------------------------------- data
def read_prices(folder: Path, m: str) -> tuple:
    """(rows used, T, o, h, l, c, v, bare) of the export. As in the full update (engine/data/prices.py, volume_check): days on which the
    exchange was closed are left out, and a volume that the source did not have is NaN, not 0. bare: only the close of the day is known
    (open = high = low = close stand in for it), as for nearly every name on past Hong Kong half days."""
    from engine.data.prices import volume_check
    z = np.load(folder / m / f"{m}_prices.npz")
    T, c = z["T"].astype(int), z["c"].astype(np.float32)
    o, h, l = (np.where(z[k] > -32768, c * (1 + z[k] / 1e4), np.nan).astype(np.float32) for k in "ohl")
    h, l = np.fmax(h, np.fmax(o, c)), np.fmin(l, np.fmin(o, c))
    v = np.expm1(z["v"] / 2000.).astype(np.float32)
    v[~np.isfinite(c)] = np.nan
    closed, unknown = volume_check(c, h, l, v, m)
    v[unknown] = np.nan
    bare = unknown & ~(h > l * (1 + 1e-6))
    return (~closed, *(x[~closed] for x in (T, o, h, l, c, v, bare)))


def load(folder: Path, m: str) -> dict:
    used, T, o, h, l, c, v, bare = read_prices(folder, m)
    meta = json.loads((folder / m / f"{m}_meta.json").read_text())
    x = np.log(c / lag(c, 1))                                  # a bad tick must not look like a fall and a rebound
    bad = (np.abs(x) > .6) & (np.abs(x + lead(x, 1)) < .15)
    for a in (o, h, l, c):
        a[bad] = np.nan
    ids = meta["ids"]
    ann = np.zeros(c.shape, bool)
    for j, i in enumerate(ids):
        for d in meta["results"].get(i, []):
            k = np.searchsorted(T, d)
            if k < len(T) and T[k] - d <= 6:
                ann[k, j] = True
    lev = np.array([1.0 if q in (None, 1, 1.0, 0) else float(q) for q in meta["lev"]])
    pc = lag(c, 1)
    atr = wilder(np.fmax(h - l, np.fmax(abs(h - pc), abs(l - pc))), 14)
    d = np.vstack([np.full((1, c.shape[1]), np.nan, np.float32), np.diff(c, axis=0)])
    up = wilder(np.where(np.isfinite(d), np.clip(d, 0, None), np.nan), 14)
    dn = wilder(np.where(np.isfinite(d), np.clip(-d, 0, None), np.nan), 14)
    rsi = np.where(dn > 0, 100 - 100 / (1 + up / dn), np.where(up > 0, 100, np.nan))
    lows = np.stack([sofar(l, n, np.min) for n in (10, 20, 60, 250)])
    gap = (c - lows) / atr
    near = np.where(gap >= .25, gap, np.inf).min(0)            # nearest support, in typical days
    tv = sofar(c * v, 20, np.nanmedian) / (1 if m == "US" else 7.8)            # the days with a known volume
    tv[~np.isfinite(sofar(c, 20, np.sum))] = np.nan
    since, k = np.full(c.shape, 999, np.int32), np.full(c.shape[1], 999)
    for t in range(len(c)):
        k = np.where(ann[t], 0, k + 1)
        since[t] = k
    soon = np.zeros(c.shape, bool)
    for q in range(1, H + 1):
        soon[:-q] |= ann[q:]
    n = atr / c
    from numpy.lib.stride_tricks import sliding_window_view as sw
    hi, lo = np.full(c.shape, np.nan, np.float32), np.full(c.shape, np.nan, np.float32)
    hi[:-H], lo[:-H] = np.max(sw(h[1:], H, axis=0), -1), np.min(sw(l[1:], H, axis=0), -1)
    yr = years_of(T)
    ok = np.isfinite(mean(c, 50)) & np.isfinite(rsi) & (v > 0) & (lev == 1)[None] & (tv >= 2e5) & (n <= .10) & (n >= .001) & (T >= FIRST_DAY)[:, None]
    etf = np.array(meta["etf"])
    idx = json.loads((folder / m / "indexes.json").read_text())
    I = idx["SPY" if m == "US" else "2800.HK"]
    it, ip = np.array(I["t"]), np.array(I["p"], float)
    i5 = np.r_[np.full(5, np.nan), ip[5:] / ip[:-5] - 1]
    at = np.clip(np.searchsorted(it, T, "right") - 1, 0, len(ip) - 1)
    ir = np.r_[np.nan, np.diff(np.log(ip[at]))]
    D = dict(m=m, ids=np.array(ids), T=T, yr=yr, left=left_in_year(T, yr), o=o, h=h, l=l, c=c, A=atr, n=n, near=near, tv=tv, rsi=rsi, r5=c / lag(c, 5) - 1,
             r20=c / lag(c, 20) - 1, d20=c / mean(c, 20) - 1, r250=c / lag(c, 250) - 1, mom=lag(c, 21) / lag(c, 252) - 1, soon=soon, etf=etf, lever=np.isfinite(atr) & (lev != 1)[None] & (n >= .001), S=ok & ~etf[None],
             E=ok & etf[None], mk=i5[at], up=hi / c - 1, dn=lo / c - 1, idx=idx, bare=bare)
    D["beta"] = beta(c, ir, etf)
    D["rank"] = np.where((q := np.load(folder / m / f"{m}_ranks.npz")["rank3"][used]) == 255, np.nan, q / 200.).astype(np.float32)
    flags = us_flags(folder, D) if m == "US" else hk_flags(folder, D)
    D.update(cov=flags["cov"] | (m == "HK"), nodate=(since > NO_DATE) & ~soon & ~etf[None], res=(since <= 4) | last(flags["results"]), bad=last(flags["bad"]) | last(flags["dilute"]), other=last(flags["other"]))
    setups(D, v)
    return D


def setups(D, v):
    """the moments professionals trade: trend, strength against all stocks, short dips, breakouts, good results."""
    c, h, S, E = D["c"], D["h"], D["S"], D["E"]
    d = np.vstack([np.full((1, c.shape[1]), np.nan, np.float32), np.diff(c, axis=0)])
    up, dn = (wilder(np.where(np.isfinite(d), np.clip(q * d, 0, None), np.nan), 2) for q in (1, -1))
    D["rsi2"] = np.where(dn > 0, 100 - 100 / (1 + up / dn), 100.)
    m20, m50, m200 = mean(c, 20), mean(c, 50), mean(c, 200)
    D["a200"], D["o200"] = c > m200, m50 > m200                # above the 200-day average; the 50-day average above it
    D["trend"] = D["a200"] & D["o200"]
    rs = np.full(c.shape, np.nan, np.float32)                  # share of the market's stocks with a lower 12-month return (last month left out)
    for t in range(len(c)):
        b = np.sort(D["mom"][t][S[t] & np.isfinite(D["mom"][t])])
        z = (S | E)[t] & np.isfinite(D["mom"][t])
        if len(b) >= 50 and z.any():
            rs[t, z] = (np.searchsorted(b, D["mom"][t, z], "left") + np.searchsorted(b, D["mom"][t, z], "right")) / 2 / len(b)
    D["rs"] = rs
    width = sofar(c, 20, np.std) / m20                         # a quiet spell: the 20-day spread of prices close to its tightest in 120 days
    quiet = width <= sofar(width, 120, np.min) * 1.25
    D["vr"] = v / lag(mean_known(v, 50, 40), 1)
    D["brk"] = (c >= lag(sofar(h, 50, np.max), 1)) & (np.nan_to_num(lag(quiet.astype(np.float32), 1)) > 0) & (D["vr"] >= MOMENT["break"][2])
    D["good"] = D["res"] & (D["r5"] >= .05) & ~D["bad"]
    D["dip"] = D["trend"] & (D["rsi2"] < 5) & (rs >= .7)
    D["f_dip"] = D["trend"] & (D["rsi2"] < 5) & (rs >= .5)
    D["hot"] = ((D["r5"] >= .08) | (rsi_up(D) > 75)) & ~D["good"] & ~D["brk"]
    D["high"] = (c >= .97 * sofar(h, 250, np.max)) & D["trend"] & ~D["brk"]


def beta(c, ir, etf, win=250):
    """a fund's sensitivity to its market's index over the last 250 days, held between 0 and 1."""
    e = np.where(etf)[0]
    B = np.full(c.shape, np.nan, np.float32)
    r = np.log(c / lag(c, 1))[:, e].astype(float)
    X = np.repeat(ir[:, None], len(e), 1)
    ok = np.isfinite(r) & np.isfinite(X)
    a, b = np.where(ok, r, 0), np.where(ok, X, 0)
    s = lambda q: (lambda k: k[win:] - k[:-win])(np.vstack([np.zeros((1, len(e))), np.cumsum(q, 0)]))
    N = np.maximum(s(ok * 1.), 1)
    cov, var = s(a * b) / N - s(a) * s(b) / N ** 2, s(b * b) / N - (s(b) / N) ** 2
    B[win - 1:, e] = np.where(s(ok * 1.) > 150, np.clip(cov / np.maximum(var, 1e-12), 0, 1), np.nan)
    return B


def us_flags(folder, D):
    """official news days from the SEC filing lists, dated by when the market could first trade on them."""
    F = json.loads((folder / "filings" / "us_filings.json").read_text())
    T, shape = D["T"], D["c"].shape
    Z = {k: np.zeros(shape, bool) for k in ("cov", "results", "bad", "dilute", "other")}
    bad = {"1.03", "4.02", "3.01", "2.04", "2.06", "1.05"}
    oth = {"1.01", "2.01", "5.02", "7.01", "8.01", "2.03", "2.05", "5.01", "1.02", "4.01"}
    ny, d0, cut = ZoneInfo("America/New_York"), dt.date(1970, 1, 1), (dt.date(2026, 12, 1) - dt.date(1970, 1, 1)).days
    for j, i in enumerate(D["ids"]):
        v = F.get(str(i))
        if not v or not v["rows"]:
            continue
        newest = max((dt.date.fromisoformat(r[0]) - d0).days for r in v["rows"])
        first = (dt.date.fromisoformat(v["first"]) - d0).days
        Z["cov"][(T >= first + 10) & (T <= min(cut, newest + 45)), j] = True
        for day, t, form, items in v["rows"]:
            late = bool(t) and dt.datetime.fromisoformat(f"{day}T{t}:00+00:00").astimezone(ny).hour >= 16
            q = (dt.date.fromisoformat(day) - d0).days
            k = np.searchsorted(T, q + (1 if late else 0))
            if k >= len(T) or T[k] - q > 6:
                continue
            its = set(items.split(","))
            if form.startswith("8-K"):
                Z["results"][k, j] |= "2.02" in its
                Z["bad"][k, j] |= bool(its & bad)
                Z["dilute"][k, j] |= "3.02" in its
                Z["other"][k, j] |= bool(its & oth) and "2.02" not in its
            elif form.startswith("6-K"):
                Z["other"][k, j] = True
            elif form in ("424B5", "424B4"):
                Z["dilute"][k, j] = True
            elif form.startswith("NT 10"):
                Z["bad"][k, j] = True
    return Z


def hk_flags(folder, D):
    """new-share announcements on HKEXnews since 2022 (placings, rights issues, convertibles)."""
    from engine.data.filings import classify_hk
    T, shape = D["T"], D["c"].shape
    Z = {k: np.zeros(shape, bool) for k in ("cov", "results", "bad", "dilute", "other")}
    p = folder / "hk_hist.json"
    if not p.exists():
        return Z
    pos = {str(i): k for k, i in enumerate(D["ids"])}
    later = re.compile(r"COMPLETION|SUPPLEMENTA|CLARIFICATION|LAPSE|TERMINAT|MONTHLY|POLL|ADJUSTMENT|PROGRESS")
    for code, t, _, cat, title, _ in json.loads(p.read_text()):
        if classify_hk(cat, title) != "dilute" or later.search(title.upper()):
            continue
        w = dt.datetime.strptime(t, "%d/%m/%Y %H:%M")
        k = np.searchsorted(T, (w.date() - dt.date(1970, 1, 1)).days + (1 if w.hour >= 16 else 0))
        for q in re.findall(r"\d{4,5}", str(code)):
            j = pos.get("HK:" + q.lstrip("0").zfill(4))
            if j is not None and k < len(T):
                Z["dilute"][k, j] = True
    return Z


# ---------------------------------------------------------------------- the score's rules
def low_flag(D, etf=False):
    return ((D["r5"] <= -.04) | (D["rsi"] < 30) | (D["r20"] <= -.10)) if etf else ((D["r5"] <= -.05) | (D["rsi"] < 30) | (D["r20"] <= -.15))


def low_points(D):
    s = np.where(np.isfinite(D["near"]), clip01((3 - D["near"]) / 2), 0)
    return 10 * clip01(-D["r5"] / .10) + 5 * clip01(-D["r20"] / .20) + 5 * clip01(-D["d20"] / .10) + 5 * clip01((50 - D["rsi"]) / 25) + 5 * s


def stop_distance(D): return np.clip(np.where(D["near"] <= 1.75, D["near"] + .25, 1.5), 1., 2.).astype(np.float32)


def market_state(D):
    k = np.zeros(len(D["T"]), np.int8)
    k[D["left"] <= 9] = 3
    k[D["mk"] <= -.03] = 1
    k[D["mk"] <= -.05] = 2
    return k


def is_loser(D):
    """one of the year's losers (US stocks down 20% or more over 12 months) in the last 5 trading days of the year"""
    return (D["left"] <= 4)[:, None] & (D["r250"] <= -.20) & D["S"]


def rsi_up(D):
    """RSI(14) as a sign of a run-up: only when the price is at least 2% higher than 20 days ago (rsiUp in site/quickgrade.js)"""
    return np.where(D["r20"] >= .02, D["rsi"], 0)


def ran_up(D):
    """how far the price has just run away: 0 (up to +5% in 5 days and RSI(14) 70) to 1 (from +15% or RSI 85)"""
    h = MOMENT["hot"]
    return np.maximum(clip01((D["r5"] - h[1]) / (h[2] - h[1])), clip01((rsi_up(D) - h[3]) / (h[4] - h[3])))


def situations(D):
    """one per security and day: the first that applies."""
    S, E, mk = D["S"], D["E"], D["mk"][:, None]
    sell, L, LE, r5 = mk <= -.03, low_flag(D), low_flag(D, True), D["r5"]
    o = np.full(S.shape, -1, np.int8)
    for name, z in (("due", S & D["soon"]), ("sell10", S & sell & (r5 <= -.10)), ("sell", S & sell), ("results", S & L & D["res"]), ("newshares", S & L & D["bad"]),
                    ("good", S & D["good"]), ("break", S & D["brk"]), ("dip", S & D["dip"]), ("own10", S & (r5 <= -.10)), ("own5", S & (r5 <= -.05)), ("slide", S & L), ("none", S),
                    ("f_sell", E & sell), ("f_dip", E & D["f_dip"]), ("f_low", E & LE), ("f_none", E)):
        o[(o < 0) & z] = SITS.index(name)
    return o


def signs(D, o):
    i = lambda *k: np.isin(o, [SITS.index(x) for x in k])
    S, L = D["S"], low_flag(D)
    F = {"own5": i("own5") & ~D["bad"], "own10": i("own10") & ~D["bad"], "slide": i("slide") & ~D["bad"], "results": i("results"), "sell10": i("sell10"), "newshares": S & L & D["bad"] & ~i("due"),
         "dip": S & D["dip"], "break": S & D["brk"], "good": S & D["good"], "hot": S & D["hot"], "high": S & D["high"], "strong": S & (D["rs"] >= .9), "weak": S & (D["rs"] <= .1),
         "rank_low": L & S & (D["rank"] < .5), "rank_high": S & (D["rank"] > .9)}
    if D["m"] == "US":
        F["loser"] = (is_loser(D) * (1 - ran_up(D))).astype(np.float32)        # a share from 0 to 1: a loser that has already run up has less of the rebound left
    return F


# ---------------------------------------------------------------------- the trade
def play(D, ks, kt=KT):
    """result (share of the entry price), how it ended (1 target, 2 stop, 3 after 5 days), and whether the first target
    (1 typical day up) was reached before the stop."""
    c, A = D["c"], D["A"]
    s, t, t1, O1 = c - ks * A, c + kt * A, c + A, lead(D["o"], 1)
    R, code = np.full(c.shape, np.nan, np.float32), np.zeros(c.shape, np.int8)
    live = np.isfinite(O1) & (O1 > s) & (O1 < t)
    near = live & (O1 >= t1)
    for i in range(1, H + 1):
        op, hi, lo, cl = (lead(D[k], i) for k in "ohlc")
        if i > 1:
            z = live & (op <= s); R[z] = op[z] / O1[z] - 1; code[z] = 2; live &= ~z
            near |= live & (op >= t1)
            z = live & (op >= t); R[z] = op[z] / O1[z] - 1; code[z] = 1; live &= ~z
        z = live & (lo <= s); R[z] = s[z] / O1[z] - 1; code[z] = 2; live &= ~z
        near |= live & (hi >= t1)
        z = live & (hi >= t); R[z] = t[z] / O1[z] - 1; code[z] = 1; live &= ~z
    z = live & np.isfinite(cl)
    R[z] = cl[z] / O1[z] - 1
    code[z] = 3
    return np.clip(R, -.6, .6), code, near


PICKS = 6                                                       # a day has at most this many Buys: the strongest of the names with enough points (idea E of buys.py)
KINDS = ("yearend", "other", "fund")                            # kinds of Buy with a record of their own: the year's losers in its last days, all other stocks, and funds


def against(R, S, n):
    """result minus the same day's average stock (X) and minus the same day's equally jumpy stocks (J)."""
    avg = lambda w: np.nanmean(np.where(w, R, np.nan), 1, keepdims=True)
    X, J = R - avg(S), np.full(R.shape, np.nan, np.float32)
    for a, b in JUMPY:
        w = S & (n > a) & (n <= b)
        J = np.where(w, R - avg(w), J)
    return X, J


def tables(D, o, per, plans):
    """per situation: how far prices went, and every result of the trade for three stop distances."""
    out, up, dn = {}, D["up"] / D["n"], -D["dn"] / D["n"]
    for i, k in enumerate(SITS):
        z = (o == i) & per[:, None] & np.isfinite(up)
        if z.sum() < 300:
            continue
        e = {"n": int(z.sum()), "days": int(z.any(1).sum()), "up": [round(float((up[z] >= x).mean()), 4) for x in GRID], "dn": [round(float((dn[z] >= x).mean()), 4) for x in GRID], "h": {}}
        for s, (R, code, near) in zip(KS, plans):
            q = z & np.isfinite(R)
            a, cd, nr = np.clip(R[q] / D["n"][q], -8.9, 8.9), code[q], near[q]
            b = np.digitize(a, EDGE) - 1
            N = np.bincount(b, minlength=len(EDGE) - 1).astype(float)
            f = lambda w: np.bincount(b, w, minlength=len(EDGE) - 1) / np.maximum(N, 1)
            keep = N > 0
            e["h"][str(s)] = [[round(float(x), 5) for x in row] for row in np.stack([N / N.sum(), f(a), f(nr * 1.), f((cd == 1) * 1.), f((cd == 2) * 1.)], 1)[keep]]
        out[k] = e
    return out


# ---------------------------------------------------------------------- the average result: market + signs
def market_average(D, y1=9999):
    """the index's next 5 days (from the next close) after its own last 5 days, and in the last 10 trading days of a year. Each is
    the smaller of two averages: the index's whole history and the years since 2003 (the Hang Seng's early boom would flatter it).
    What differs from an ordinary week is shrunk. [value used, standard error of the raw average, days or years, the raw average]"""
    I = D["idx"]["_GSPC" if D["m"] == "US" else "_HSI"]
    t, p = np.array(I["t"]), np.array(I["p"], float)
    yr = years_of(t)
    left = np.full(len(t), 99)
    for y in np.unique(yr)[:-1]:
        k = np.where(yr == y)[0]
        left[k] = len(k) - 1 - np.arange(len(k))
    r5 = np.r_[np.full(5, np.nan), p[5:] / p[:-5] - 1]
    f = np.full(len(p), np.nan)
    f[:-6] = p[6:] / p[1:-5] - 1
    v, yend = np.nan_to_num(f), left <= 9
    use = np.isfinite(r5) & np.isfinite(f) & (yr <= y1)

    def nw(z):
        mu = v[z].mean()
        e = np.where(z, v - mu, 0)
        s = (e * e).sum()
        for q in range(1, 5):
            s += 2 * (1 - q / 5) * (e[q:] * e[:-q]).sum()
        return float(mu), float(np.sqrt(max(s, 1e-12)) / z.sum()), int(z.sum())

    def per_year(lo):                                           # one number per year: the days of one December move together
        w = [v[q].mean() for y in np.unique(yr) if y >= lo and (q := use & yend & (yr == y)).sum() >= 8]
        return float(np.mean(w)), float(np.std(w, ddof=1) / np.sqrt(len(w))), len(w), int((np.array(w) > 0).sum())
    kinds, out = {"normal": r5 > -.03, "fall3": (r5 <= -.03) & (r5 > -.05), "fall5": r5 <= -.05}, {}
    for name, z in kinds.items():
        out[name] = min((nw(use & z & ~yend & (yr >= lo)) for lo in (0, RECENT)), key=lambda a: a[0])
    ends = {k: per_year(lo) + (nw(use & kinds["normal"] & ~yend & (yr >= lo))[0],) for k, lo in (("all", 0), ("since2003", RECENT))}
    out["yearend"] = min(ends.values(), key=lambda a: a[0])
    o = out["normal"]

    def rel(a):                                                 # the difference from an ordinary week, shrunk
        d, se = a[0] - o[0], np.hypot(a[1], o[1])
        return [float(o[0] + shrink(d, se)), max(a[1], o[1]), a[2], a[0]]
    return {"normal": [o[0], o[1], o[2], o[0]], **{k: rel(out[k]) for k in ("fall3", "fall5", "yearend")}, "yearend_raw": {k: list(a) for k, a in ends.items()}}


def trade_gap(D, R, y1=9999):
    """the average stock's trade against the index's next 5 days, one number per day since 2015: [average, standard error]. GAP and
    PLAN together stand for it (rounded, on the careful side); its uncertainty is part of every average's."""
    I = D["idx"]["_GSPC" if D["m"] == "US" else "_HSI"]
    t, p = np.array(I["t"]), np.array(I["p"], float)
    k = np.searchsorted(t, D["T"])
    ok = (k < len(t) - 6) & (t[np.minimum(k, len(t) - 1)] == D["T"]) & (D["yr"] >= START) & (D["yr"] <= y1)
    k = np.minimum(k, len(t) - 7)
    d = np.where(ok, np.nanmean(np.where(D["S"], R, np.nan), 1) - (p[k + 6] / p[k + 1] - 1), np.nan)[:, None]
    mu, tt, _ = tstat(d, np.isfinite(d))
    return [mu, abs(mu / tt)]


def sign_effects(D, J, F, per):
    """each sign's effect on the trade, in typical days, against equally jumpy stocks on the same day (one regression; months are
    the independent units). [value used, standard error of the raw effect, raw effect, t, stock-days]"""
    names = [k for k in F if k != "loser"]
    w = D["S"] & ~D["soon"] & per[:, None] & np.isfinite(J)
    ii = np.where(w)
    Y = (J[ii] / D["n"][ii]).astype(float)
    X = np.stack([F[k][ii] for k in names], 1).astype(float)
    _, g = np.unique(ii[0] * 8 + np.digitize(D["n"][ii], [b for _, b in JUMPY]), return_inverse=True)
    N = np.bincount(g)
    keep = X.sum(0) >= 60
    dm = lambda a: a - (np.bincount(g, a) / N)[g]
    Z, Y = np.stack([dm(X[:, k]) for k in np.where(keep)[0]], 1), dm(Y)
    G = np.linalg.inv(Z.T @ Z + 1e-9 * np.eye(Z.shape[1]))
    b = G @ (Z.T @ Y)
    e = Y - Z @ b
    dates = np.array([np.datetime64(int(q), "D").astype(object) for q in D["T"]])
    _, mi = np.unique(np.array([q.year * 12 + q.month for q in dates])[ii[0]], return_inverse=True)
    s = np.stack([np.bincount(mi, Z[:, k] * e) for k in range(Z.shape[1])], 1)
    V = G @ (s.T @ s) @ G
    out = {}
    for a, j in enumerate(np.where(keep)[0]):
        se = float(np.sqrt(V[a, a]))
        t = b[a] / se
        out[names[j]] = [float(shrink(b[a], se)), se, float(b[a]), float(t), int(X[:, j].sum())]
    return out


def loser_effect(D, J, F, y0, y1):
    """US stocks down 20%+ over 12 months, bought in the last 5 trading days of the year: one number per December against equally jumpy
    stocks on the same day, as every other effect, in typical days (the same in percent is only for the page: year, extra, stock-days). The rebound of a loser that has not run up; it is taken to
    fade in a straight line to nothing as the price runs up (least squares: result = effect x share)."""
    v, n = [], D["n"]
    for y in range(max(LOSERS_FROM, y0), min(2025, y1) + 1):
        q = (F["loser"] > 0) & ~D["soon"] & (D["yr"] == y)[:, None] & np.isfinite(J)
        if q.sum() >= 5:
            w = F["loser"][q].astype(float)
            v.append((y, *(float((w * J[q] / z).sum() / (w * w).sum()) for z in (1, n[q])), int(q.sum())))
    a, w = np.array([x[2] for x in v]), np.array([min(x[3], 50) for x in v], float)
    mu = (a * w).sum() / w.sum()
    se = np.sqrt((w ** 2 * (a - mu) ** 2).sum()) / w.sum() * np.sqrt(len(a) / (len(a) - 1))
    t = mu / se
    return [float(shrink(mu, se)), float(se), float(mu), float(t), int(sum(x[3] for x in v))], [(y, e, k) for y, e, _, k in v]


def expected(D, F, st, base, eff, gap_se):
    b = np.where(D["E"], np.nan_to_num(D["beta"]), 1).astype(np.float32)
    ev = np.array([base[k][0] for k in STATES])[st][:, None] * b
    v2 = (np.array([base[k][1] for k in STATES])[st][:, None] * b) ** 2 + gap_se ** 2
    ev = ev + np.where(D["S"], GAP[D["m"]], 0) + PLAN[D["m"]]
    for k, e in eff.items():
        ev, v2 = ev + np.where(F[k] > 0, F[k] * e[0] * D["n"], 0), v2 + np.where(F[k] > 0, (F[k] * e[1] * D["n"]) ** 2, 0)
    return np.minimum(ev, CALM * D["n"]), np.sqrt(v2)


# ---------------------------------------------------------------------- the score on every past stock-day
def tilt(h, v, atr, ev):
    """the past results re-weighted (exponential tilting) so that their average equals the expected result."""
    r, th = v * atr, 0.0
    for _ in range(30):
        w = h * np.exp(th * r)
        w /= w.sum()
        mu = (w * r).sum()
        if abs(mu - ev) < 1e-7:
            break
        th += np.clip((ev - mu) / max((w * r * r).sum() - mu * mu, 1e-9), -60, 60)
    return w


def share_above(q, x):
    """how much of each result band lies above x (in typical days): the bands are 0.2 wide, evenly filled"""
    lo = np.floor(q[:, 1] * 5 + 1e-9) / 5
    return np.where(np.abs(q[:, 1]) < 3.4, np.clip((lo + .2 - x) / .2, 0, 1), q[:, 1] > x)


def score(D, o, tab, ev, se, cost, usual):
    from scipy.interpolate import RegularGridInterpolator as RG
    from scipy.stats import norm
    n, ks = D["n"], stop_distance(D)
    win, big, down = (np.full(n.shape, np.nan, np.float32) for _ in range(3))
    ag, eg = np.array([.001, .003, .005, .01, .015, .02, .025, .03, .04, .05, .065, .08, .10]), np.arange(-.02, .0301, .001)
    for i, k in enumerate(SITS):
        z = o == i
        if not z.any():
            continue
        t = tab.get(k) or (tab.get("f_none") if k[:2] == "f_" else None) or tab["none"]     # Hong Kong before 2003 had almost no funds: they borrow the stocks' chances
        big[z], down[z] = np.interp(.08 / n[z], GRID, t["up"], right=0), np.interp(.08 / n[z], GRID, t["dn"], right=0)
        P = np.zeros((len(KS), len(ag), len(eg)))
        for j, s in enumerate(KS):
            q = np.array(t["h"][str(s)])
            for a, at in enumerate(ag):
                for e, x in enumerate(eg):
                    P[j, a, e] = (tilt(q[:, 0], q[:, 1], at, x) * share_above(q, cost[0, np.where(z.any(0))[0][0]] / at)).sum()
        win[z] = RG((np.array(KS), ag, eg), P, bounds_error=False, fill_value=None)(np.stack([ks[z], np.clip(n[z], .001, .1), np.clip(ev[z], eg[0], eg[-1])], 1))
    net = ev - cost
    P = dict(win=win, big=big, down=down, net=net, conf=norm.cdf(net / np.maximum(se, 1e-9)))
    if usual[2].any():                                         # the turn of the year: we must be sure with an ordinary week's market average too (few year-ends exist)
        P["conf"] = np.minimum(P["conf"], np.where(usual[2][:, None], norm.cdf((usual[0] - cost) / np.maximum(usual[1], 1e-9)), 1))
    P.update(points(D, P))
    P["raw"] = raw = np.round(sum(np.round(P[k], 2) for k in PARTS), 2)
    L = np.where(D["E"], low_flag(D, True), low_flag(D))
    ok = (D["mk"] > -.03)[:, None] & ~D["soon"] & ~D["nodate"] & (D["cov"] | D["E"]) & ~(D["bad"] & D["S"]) & ~(D["res"] & L & D["S"])
    return np.where(~(D["sudden"] <= SUDDEN_MOST) | D["run"], np.minimum(raw, CAP_RISK), np.where(ok, raw, np.minimum(raw, CAP))), P


PARTS = ("moment", "strength", "odds", "news", "safety")


def points(D, P):
    """the five parts of the score; the most points are 30, 20, 20, 10 and 20"""
    M, S, E, us, L = MOMENT, D["S"], D["E"], D["m"] == "US", np.where(D["E"], low_flag(D, True), low_flag(D))
    rs = np.nan_to_num(D["rs"])
    depth, strong = clip01((M["depth"][0] - D["rsi2"]) / (M["depth"][0] - M["depth"][1])), clip01((rs - M["strong"][0]) / (M["strong"][1] - M["strong"][0]))
    run = ran_up(D)
    good, brk = D["good"] & S & (M["good"][D["m"]] > M["usual"]), D["brk"] & S
    mo = M["usual"] + np.maximum((M["most"] - M["usual"]) * depth * strong * D["trend"], M["rebound"] * low_points(D) / 30) - np.where(good | brk, 0, M["hot"][0] * run)
    mo = np.where(brk, np.maximum(mo, M["break"][0] + M["break"][1] * clip01((D["vr"] - M["break"][2]) / (M["break"][3] - M["break"][2]))), mo)
    mo = np.where(good, np.maximum(mo, M["good"][D["m"]]), mo)
    if us:
        mo = np.where(is_loser(D), np.maximum(mo, M["usual"] + (M["most"] - M["usual"]) * (1 - run)), mo)
    news = NEWS["neutral"] + NEWS["market"] * ((D["mk"] <= -.03)[:, None] & L) + NEWS["results"] * (L & D["res"] & S) + NEWS["bad"] * (L & D["bad"] & S) + NEWS["event"] * D["soon"]
    A = SAFETY
    return dict(moment=np.clip(mo, 0, M["most"]), strength=STRENGTH["rank"] * rs + STRENGTH["above200"] * D["a200"] + STRENGTH["50over200"] * D["o200"],
                odds=pts(P["win"], ODDS["win"]) + pts(P["net"], ODDS["avg"]), news=np.clip(news, 0, NEWS["most"]),
                safety=np.where(np.isfinite(D["sudden"]), pts(D["sudden"], A["sudden"]), 0) + A["support"] * np.isfinite(D["near"]) + A["due"] * ~(D["soon"] | D["nodate"]) + A["turnover"] * clip01(np.log(np.maximum(D["tv"], 2e5) / 2e5) / np.log(25)))


def quick_exit(D, k=EXIT_STOP):
    """How a Buy is sold: bought at the next open; sold at the close of the first day that closes above its 5-day average (the day of the purchase
    counts), at the latest at the close of the 5th day, or at the emergency stop k typical days below the last close. Result before costs."""
    c, o1 = D["c"], lead(D["o"], 1)
    s, m5, R = c - k * D["A"], mean(c, 5), np.full(c.shape, np.nan, np.float32)
    live = np.isfinite(o1) & (o1 > s)
    for i in range(1, H + 1):
        op, lo, cl = (lead(D[q], i) for q in "olc")
        if i > 1:
            z = live & (op <= s); R[z] = op[z] / o1[z] - 1; live &= ~z
        z = live & (lo <= s); R[z] = s[z] / o1[z] - 1; live &= ~z
        z = live & np.isfinite(cl) & ((i == H) | (cl > lead(m5, i))); R[z] = cl[z] / o1[z] - 1; live &= ~z
    return R


def bar(q):
    """the bar a kind of Buy has to pass on years nobody has looked at before (scripts/research/buys.py: written down before the first result)"""
    return bool(q["n"] >= 300 and q["net"] > 0 and q["net_t"] >= 3 and q["year_t"] >= 2 and q["year_gain_t"] >= 2 and q["extra"] > 0 and q["extra_t"] >= 2 and q["net"] > q["cost"] and q["bad_years"] <= max(1, len(q["by_year"]) // 5))


def strongest(rs, z, k=PICKS):
    """each day's k names of z with the highest 12-month strength"""
    s, out = np.where(z & np.isfinite(rs), rs, -np.inf), np.zeros(z.shape, bool)
    j = np.argpartition(-s, k, axis=1)[:, :k]
    i = np.repeat(np.arange(len(s))[:, None], k, 1)
    out[i, j] = np.isfinite(s[i, j])
    return out


def record(D, R, P, test, cost):
    """what happened to a group of past trades: a function of the group's name and its mask."""
    N = np.where(D["S"] | D["E"], R - cost, np.nan)            # after costs
    g = np.isfinite(N) & test[:, None]
    X, J = against(R, D["S"], D["n"])                           # against the day's average stock, and against its equally jumpy stocks
    st = np.broadcast_to(market_state(D)[:, None], N.shape)

    def one(name, z, by_year=False):
        z = z & g
        if not z.any():
            return {"label": name, "n": 0}
        t1, t2, t3 = tstat(N, z), tstat(X, z), tstat(J, z & np.isfinite(J))
        yr = {str(int(y)): [int(q.sum()), round(float(N[q].mean()), 4)] for y in np.unique(D["yr"]) if (q := z & (D["yr"] == y)[:, None]).any()} if by_year else None
        # by the market's phase on the day: trades, days, result after costs, its t, share with a gain, share the score had said
        ph = {k: [int(q.sum()), int(q.any(1).sum()), round((t := tstat(N, q))[0], 7), round(t[1], 2), round(float((N[q] > 0).mean()), 4), round(float(np.nanmean(P["win"][q])), 4)]
              for i, k in enumerate(STATES) if (q := z & (st == i)).sum() >= 30} if by_year else None
        return {"label": name, "n": int(z.sum()), "days": int(z.any(1).sum()), "of_days": int(g.any(1).sum()), "years": int(len(np.unique(D["yr"][z.any(1)]))), "net": float(N[z].mean()), "net_t": t1[1] if t1[2] >= 30 else None,
                "extra": float(np.nanmean(X[z])), "extra_t": t2[1] if t2[2] >= 30 else None, "alike": t3[0] if t3[2] >= 30 else None, "alike_t": t3[1] if t3[2] >= 30 else None, "gain": float((N[z] > 0).mean()), "said_gain": float(np.nanmean(P["win"][z])), "up8": float((D["up"][z] >= .08).mean()),
                "said_up8": float(np.nanmean(P["big"][z])), "dn8": float((D["dn"][z] <= -.08).mean()), "sudden": float(D["pace"][2]["drop"][0][z].mean()), "said_sudden": float(np.nanmean(D["sudden"][z])), "said_net": float(P["net"][z].mean()), "gross": float(R[z].mean()),
                "up": float(N[z & (N > 0)].mean()), "down": float(N[z & (N <= 0)].mean()), "worst20": float(np.quantile(N[z], .05)), "by_year": yr, **({"by_state": ph, "strict": by_years(N, X, z, D["yr"])} if by_year else {})}
    return one, g


def bands(D, R, sc, P, test, cost):
    """the record after each score: per label, after buying each day's 10 highest scores, and per range of points."""
    one, g = record(D, R, P, test, cost)
    order, sc = np.argsort(np.argsort(-np.where(g, sc, -1.), 1), 1), np.floor(sc + .5)
    return [one(*x) for x in [("Buy", sc >= BUY, True), ("Watch", (sc >= WATCH) & (sc < BUY), True), ("Avoid", sc < WATCH), ("top10", order < 10, True), ("all", g)] + [(f"{a}-{b - 1}", (sc >= a) & (sc < b)) for a, b in RANGES]]


def tested(D, R, X, J, cost):
    """every professional setup that was tried, good or bad: the same trade (plan), after costs, in two periods."""
    c, S, hi = D["c"], D["S"], sofar(D["h"], 250, np.max)
    m20, sd = mean(c, 20), sofar(c, 20, np.std)
    calm = ~D["soon"]
    T = {"all": S, "fell5": (D["r5"] <= -.05) & calm, "rsi30": (D["rsi"] < 30) & calm, "band": (c < m20 - 2 * sd) & calm, "dip": D["dip"] & calm, "dip_weak": ~D["trend"] & (D["rsi2"] < 5) & calm,
         "break": D["brk"] & calm, "break3": D["brk"] & (D["vr"] >= 3) & calm, "year_high": (c >= lag(hi, 1)) & calm, "winners": (D["rs"] >= .9) & calm, "jumped8": (D["r5"] >= .08) & calm,
         "good": D["res"] & (D["r5"] >= .05) & calm, "bad": D["res"] & (D["r5"] <= -.05) & calm, "due": D["soon"]}
    if D["m"] == "US":
        T["loser"] = is_loser(D) & calm
        T["loser_up"] = T["loser"] & (ran_up(D) > 0)
    out, N = {}, np.where(S, R - cost, np.nan)
    f = lambda y, w: (lambda q: [round(q[0], 5), round(q[1], 1)] if q[2] >= 30 else None)(tstat(y, w))
    for k, w in T.items():
        w = w & S & np.isfinite(N)
        row = {}
        for name, a, b in (("early", START, 2019), ("late", 2020, 9999), ("all", START, 9999)):
            z = w & ((D["yr"] >= a) & (D["yr"] <= b))[:, None]
            row[name] = {"n": int(z.sum()), "net": f(N, z), "extra": f(X, z), "alike": f(J, z)}
            if name == "all" and z.any():
                row[name].update(per_day=round(float(z.sum() / ((D["yr"] >= a) & (D["yr"] <= b)).sum()), 1), gain=round(float((N[z] > 0).mean()), 3), up8=round(float((D["up"][z] >= .08).mean()), 3), dn8=round(float((D["dn"][z] <= -.08).mean()), 3))
        out[k] = row
    return out


def people(D, R, X, sc, cost, first=2020, who=None):
    """What became of people who followed the page for one year (250 trading days): one starts every 5th trading day since `first`, buys
    at the next open, once a week, and sells by the plan (target, stop, 5th close). Everything is put back in each week. sc: the score as
    the page would have shown it (unseen years, held at CAP where the kind of moment has not earned the Buy label). Names from the list
    "60 or more" are drawn at random (seed = the start date and the person), because nobody can buy them all: DRAWS people per start. The
    fund that follows the index is held for the same days, with no trading; no dividends on either side. Hindsight that stays: the points and the rule
    which kinds of moment may say Buy were made after looking at these years. who: also returns that row's people."""
    m, T, C, s, ok = D["m"], D["T"], D["c"], np.floor(sc + .5), np.isfinite(R) & np.isfinite(sc) & (D["S"] | D["E"])
    N, O1, days = R - cost, lead(D["o"], 1), len(T)
    ix = list(D["ids"]).index("US:SPY" if m == "US" else "HK:2800")
    starts = [i for i in range(int(np.argmax(D["yr"] >= first)), days - PEOPLE - 6)][::H]
    held = C[:, ix].copy()                                      # a day without a price in the fund: its last one
    for i in range(1, days):
        held[i] = held[i] if np.isfinite(held[i]) else held[i - 1]
    paid = np.where(np.isfinite(O1[:, ix]), O1[:, ix], held)
    fund, week = np.array([held[i + PEOPLE] / paid[i] - 1 for i in starts]), np.r_[held[H:], np.full(H, np.nan)] / paid - 1

    lives = []

    def one(least, n, best=False, borrow=1, idle=False, Y=N):
        lives.clear()
        out = []
        for i0, one_of in ((i, q) for i in starts for q in range(1 if best else DRAWS)):
            rng, v, k, log = np.random.default_rng([int(T[i0]), one_of]), 1.0, 0, []
            for i in range(i0, i0 + PEOPLE, H):
                a = np.where(ok[i] & (s[i] >= least))[0]
                a = (a[np.argsort(-sc[i, a], kind="stable")] if best else rng.permutation(a))[:n]
                g = float(Y[i, a].sum()) / n * borrow - (borrow - 1) * LOAN * H / PEOPLE * (len(a) > 0)
                if idle and np.isfinite(week[i]):
                    g += (1 - len(a) / n) * float(week[i])
                v, k = v * max(0.0, 1 + g), k + len(a)
                log.append((i, a))
            out.append((v - 1, k))
            lives.append((i0, v - 1, log))
        return np.array(out)

    def row(key, q, free=None):
        v = q[:, 0]
        return {"k": key, "trades": round(float(q[:, 1].mean())), "lost": round(float((v < -1e-9).mean()), 3), "mid": round(float(np.median(v)), 4), "bad": round(float(np.quantile(v, .1)), 4),
                "under": round(float((v < np.repeat(fund, len(v) // len(fund))).mean()), 3), **({} if free is None else {"free": [round(float((free[:, 0] < -1e-9).mean()), 3), round(float(np.median(free[:, 0])), 4)]})}
    if who:
        one(*who)
        return lives, fund
    order = np.argsort(np.argsort(-np.where(ok, sc, -1.), 1), 1)
    lead5 = tstat(X, ok & np.isfinite(X) & (order < 5) & (D["yr"] >= first)[:, None])                              # the five highest scores against the average security of the day: a real lead, or luck?
    rows = [row("list1", one(WATCH, 1), one(WATCH, 1, Y=R)), row("list1x2", one(WATCH, 1, borrow=2)), row("list5", one(WATCH, 5), one(WATCH, 5, Y=R)), row("best5", one(0, 5, best=True), one(0, 5, best=True, Y=R)),
            row("buy5", one(BUY, 5, best=True)), row("buy5fund", one(BUY, 5, best=True, idle=True)), row("fund", np.c_[fund, np.ones(len(fund))])]
    day = lambda i: str(np.datetime64(int(T[i]), "D"))
    return {"n": len(starts) * DRAWS, "starts": len(starts), "best5_lead": [round(float(lead5[0]), 5), round(float(lead5[1]), 2)], "from": day(starts[0] + 1), "last": day(starts[-1] + 1), "to": day(starts[-1] + PEOPLE), "loan": LOAN, "rows": rows}


def chased(D, R, sc, cost, late):
    """the price paid: names scoring 60 or more that opened more than a quarter of a typical day above the last close, against the other
    names scoring 60 or more bought the same morning. Five neighboring days share most of their 5-day results, so they count as one."""
    s, N, up = np.floor(sc + .5), np.where(D["S"] | D["E"], R - cost, np.nan), (lead(D["o"], 1) - D["c"]) / D["A"] >= CHASE
    g = np.isfinite(N) & (s >= WATCH) & late[:, None]
    a, b = g & up, g & ~up
    d = np.array([N[i, a[i]].mean() - N[i, b[i]].mean() for i in np.where(a.any(1) & b.any(1))[0]])
    return {"n": int(a.sum()), "net": round(float(N[a].mean()), 5), "others": round(float(N[b].mean()), 5), "days": len(d), "diff": round(float(d.mean()), 5), "t": round(float(d.mean() / (d.std() / np.sqrt(len(d) / H))), 2)}


# ---------------------------------------------------------------------- can it rise or drop?
def by_day(v, k, h=H):
    """a mean and its standard error from daily sums v and counts k: each day is one draw, overlapping weeks allowed for (Newey-West)."""
    mu = v.sum() / k.sum()
    x = v - mu * k
    q = (x * x).sum() + sum(2 * (1 - j / h) * (x[j:] * x[:-j]).sum() for j in range(1, h))
    return float(mu), float(np.sqrt(max(q, 1e-12)) / k.sum())


def level(p, w):
    """the means p (weights w) as steps that never go down (pool adjacent violators): a higher score never gets a lower chance."""
    b = []
    for x, k in zip(p, w):
        b.append([x, k, 1])
        while len(b) > 1 and b[-2][0] > b[-1][0]:
            x1, k1, n1 = b.pop()
            b[-1] = [(b[-1][0] * b[-1][1] + x1 * k1) / (b[-1][1] + k1), b[-1][1] + k1, b[-1][2] + n1]
    return [x for x, _, n in b for _ in range(n)]


def at_score(s, at, y):
    """y at the scores s: on a straight line between two groups, flat beyond the first and the last one. A score of BUY or more takes the value
    of the Buys and nothing below it borrows from them: a name held at CAP has not earned the word."""
    low = [i for i, a in enumerate(at) if a < BUY]
    v = np.interp(s, [at[i] for i in low], [y[i] for i in low])
    return np.where(s >= BUY, y[-1], v) if len(low) < len(at) else v


def fallen(D):
    """Does a fall go on? Stocks that lost 10% or more in the last 20 trading days: the share that ended higher 5 trading days later (as in moves),
    against all stocks on the same days. t: months are the independent units."""
    with np.errstate(all="ignore"):
        f = lead(D["c"], H) / lead(D["o"], 1) - 1
        z = D["S"] & (np.abs(f) < 1) & (D["yr"] >= START)[:, None]
        q = z & (D["r20"] <= -.10)
    y = f > 0
    day = (y & z).sum(1) / np.maximum(z.sum(1), 1)
    month = np.array([str(np.datetime64(int(t), "D"))[:7] for t in D["T"]])
    d = np.where(q, y - day[:, None], 0.).sum(1)
    m = np.array([[d[month == u].sum(), q[month == u].sum()] for u in np.unique(month)])
    m = m[m[:, 1] >= 20]
    v = m[:, 0] / m[:, 1]
    return {"fall": -.10, "days": 20, "n": int(q.sum()), "first": START, "up": round(float(y[q].mean()), 4), "same_days": round(float((day[:, None] * q).sum() / q.sum()), 4),
            "t": round(float(v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))), 1)}


def moves(D, sc, st):
    """Does it end higher or lower 5 trading days later, and how far away? Before costs, without target or stop: bought at the next open,
    looked at on the 5th day's close. sc: finished scores with the labels' limits, each year scored with what the years before it showed
    (2018 on); st: the market's phase of each day. For stocks and for funds:
      up, se    the share of all of them that ended higher in ordinary weeks (all years in the data), and its standard error
      at, add   by score: how many more or fewer ended higher than the average one of the same day; each shrunk by its own uncertainty,
                then made to rise with the score. The chance shown for a score is up + add (at_score)
      lo, hi    8 of 10 results lay between these two, in typical days' moves (ATR)
      said      the check: for each year from 2020 on only the years before it are used; [chance said, what came true, cases] by size
                of the chance; inside: the share of those results that ended between lo and hi"""
    with np.errstate(all="ignore"):
        f = lead(D["c"], H) / lead(D["o"], 1) - 1
    f, s, yr = np.where(np.abs(f) < 1, f, np.nan), np.floor(sc + .5), D["yr"]
    y, u, out = f > 0, f / D["n"], {}

    def measured(A, last):
        w = A.copy()
        w[last:] = False
        o = w & (st == 0)[:, None]
        up, se = by_day((y & o).sum(1).astype(float), o.sum(1).astype(float))
        z = w & np.isfinite(s) & (yr >= 2018)[:, None]
        day = (y & z).sum(1) / np.maximum(z.sum(1), 1)
        at, add, es, ns = [], [], [], []
        for a, b in RANGES:
            q = z & (s >= a) & (s < b)
            if q.sum() < 300:
                continue
            d, e = by_day(((y - day[:, None]) * q).sum(1), q.sum(1).astype(float))
            at, add, es, ns = at + [float(s[q].mean())], add + [shrink(d, e)], es + [e], ns + [int(q.sum())]
        lo, hi = np.quantile(u[w & (yr >= START)[:, None]], [.1, .9])
        return up, se, at, level(add, ns), es, ns, float(lo), float(hi)

    for k, who in (("stock", D["S"]), ("fund", D["E"])):
        A = who & np.isfinite(f) & np.isfinite(D["n"])
        up, se, at, add, es, ns, lo, hi = measured(A, len(yr))
        p, inside, seen = np.full(f.shape, np.nan), 0, A & np.isfinite(s) & (yr >= 2020)[:, None]
        for q in np.unique(yr[yr >= 2020]):
            M, z = measured(A, int(np.searchsorted(yr, q)) - H - 1), seen & (yr == q)[:, None]
            p[z] = M[0] + at_score(s[z], M[2], M[3])
            inside += int(((u[z] >= M[6]) & (u[z] <= M[7])).sum())
        e = np.quantile(p[seen], [0, .1, .3, .5, .7, .9, 1])
        said = [[round(float(p[z].mean()), 4), round(float(y[z].mean()), 4), int(z.sum())] for a, b in zip(e[:-1], e[1:]) if (z := seen & (p >= a) & ((p < b) | (b == e[-1]))).any()]
        out[k] = {"up": round(up, 4), "se": round(se, 4), "n": int(A.sum()), "days": int(A.any(1).sum()), "first": str(np.datetime64(int(D["T"][A.any(1)][0]), "D")), "at": [round(x, 1) for x in at],
                  "add": [round(x, 4) for x in add], "add_se": [round(x, 4) for x in es], "cases": ns, "lo": round(lo, 3), "hi": round(hi, 3), "inside": round(inside / int(seen.sum()), 4), "said": said}
    return out


def pace(D, first=2018):
    """for site/movepace.js: the weights from all years, and the check: for each year from `first` on, what the weights of the years before it said
    and what came, in ten groups from the lowest to the highest. up, down: average size of a rising and of a falling day; drop, rise: the chance
    of at least one sudden drop (rise) in 5 days"""
    said, b, Y, seen = D["pace"]
    out = {"signs": DR.SIGNS, "b": {k: {q: [float(f"{x:.6g}") for x in w] for q, w in v.items()} for k, v in b.items()}, "first": first, "check": {}}
    for kind, who in (("stock", D["S"]), ("fund", D["E"] | D["lever"])):
        for q in DR.WHAT:
            z = seen & who & (D["yr"] >= first)[:, None] & np.isfinite(said[q])
            p, (t, k) = said[q][z].astype(float), Y[q]
            t, k = t[z].astype(float), np.ones(len(p)) if k is None else k[z]
            g = np.clip(np.searchsorted(np.quantile(p, np.linspace(0, 1, 11)), p, "right") - 1, 0, 9)
            n = np.bincount(g, k, 10)
            out["check"].setdefault(kind, {})[q] = {"n": len(p), "said": round(float((p * k).sum() / k.sum()), 5), "came": round(float(t.sum() / k.sum()), 5),
                                                    "tenths": [[round(float(x), 4), round(float(y), 4)] for x, y in zip(np.bincount(g, p * k, 10) / n, np.bincount(g, t, 10) / n)]}
    return out


def prepare(folder: Path, m: str) -> SimpleNamespace:
    """everything the tests need: the data, the trade's results, and the two steps "measure the averages" and "score the days"."""
    D = load(folder, m)
    D["pace"] = DR.walk(D, START)                               # how fast it rises and drops, and the chances of sudden moves: each year with weights fitted on the years before it
    D["sudden"] = D["pace"][0]["drop"]
    D["run"] = DR.rolled((DR.changes(D["c"]) <= -DR.SUDDEN) * 1., SUDDEN_RUN[1]) >= SUDDEN_RUN[0]
    o, st = situations(D), market_state(D)
    F = signs(D, o)
    R, code, _ = play(D, stop_distance(D))
    X, J = against(R, D["S"], D["n"])
    plans = [play(D, np.full(D["c"].shape, s, np.float32)) for s in KS]
    full, days, yend = D["yr"] >= START, len(D["T"]), STATES.index("yearend")
    cost = np.where(D["E"].any(0), COST[m][1], COST[m][0])[None, :].astype(np.float32)

    def measured(y1=9999):                                      # every average and chance, from the years up to y1
        per = full & (D["yr"] <= y1)
        base, eff, tab, years = market_average(D, y1), sign_effects(D, J, F, per), tables(D, o, per, plans), None
        if m == "US":
            eff["loser"], years = loser_effect(D, J, F, LOSERS_FROM, y1)
        return SimpleNamespace(base=base, eff=eff, tab=tab, gap=trade_gap(D, R, y1), years=years)

    def scored(M, z):                                           # the finished score on the days z, with the averages M
        part = lambda x: x[z] if isinstance(x, np.ndarray) and x.ndim and len(x) == days else x
        d, f, s = {k: part(x) for k, x in D.items()}, {k: x[z] for k, x in F.items()}, st[z]
        ev, usual = (expected(d, f, q, M.base, M.eff, M.gap[1]) for q in (s, np.zeros_like(s)))
        return score(d, o[z], M.tab, *ev, cost, (*usual, s == yend))

    def unseen(first=2020):                                     # each year with what the years before it showed
        sc, P = np.full(D["c"].shape, np.nan), {}
        for y in np.unique(D["yr"][D["yr"] >= first]):
            z = D["yr"] == y
            sc[z], p = scored(measured(y - 1), z)
            for k, x in p.items():
                P.setdefault(k, np.full(sc.shape, np.nan, np.float32))[z] = x
        return sc, P
    return SimpleNamespace(D=D, o=o, st=st, F=F, R=R, code=code, X=X, J=J, full=full, late=D["yr"] >= 2020, cost=cost, measured=measured, scored=scored, unseen=unseen)


def run(folder: Path, m: str) -> dict:
    Z = prepare(folder, m)
    D, R, full = Z.D, Z.R, Z.full
    out = {"first": str(np.datetime64(int(D["T"][full][0]), "D")), "last": str(np.datetime64(int(D["T"][-1]), "D")), "stocks": int(D["S"][full].any(0).sum()), "funds": int(D["E"][full].any(0).sum()),
           "stock_days": int((D["S"] | D["E"])[full].sum()), "gap": GAP[m], "plan": PLAN[m], "cost": COST[m]}
    M, loser = Z.measured(), is_loser(D) if m == "US" else np.zeros(D["S"].shape, bool)
    tests = {"oos": (*Z.unseen(), Z.late), "all": (*Z.scored(M, np.ones(len(D["T"]), bool)), full)}
    # Each kind of moment has to earn the word Buy. Its trades (65 points or more) are sold by quick_exit. Two things are needed: it passed the bar on
    # years nobody had looked at before (old_years.json, looked at once), and since 2018 it still made money after costs, more than the average stock
    # of the same days, both with a t of 2 or more. Each year is scored with the averages of the years before it. A kind that was tested as "the
    # strongest few of the day" is judged on those few; wide: the same for every name with enough points, for comparison.
    RB, since = quick_exit(D), Z.unseen(2018)
    old, now = json.loads(OLD.read_text()).get(m, {}), record(D, RB, since[1], D["yr"] >= 2018, Z.cost)[0]
    out["kinds"], proven = {}, np.zeros(D["S"].shape, bool)
    for k, w in zip(KINDS, (loser, D["S"] & ~loser, D["E"])):
        z = (np.floor(since[0] + .5) >= BUY) & w
        q = now("Buy", strongest(D["rs"], z) if k in old else z, True)
        ok = k in old and bar(old[k]) and q["n"] >= 300 and q["net"] > 0 and (q["net_t"] or 0) >= 2 and (q["extra_t"] or 0) >= 2
        wide = {"wide": {x: v for x, v in now("Buy", z).items() if x in ("n", "net", "net_t", "gain")}} if k in old else {}
        out["kinds"][k], proven = {"ok": ok, "now": q, **({"old": old[k]} if k in old else {}), **wide}, proven | (w & ok)
    out["any"] = {"now": now("all", D["S"]), **({"old": old["any"]} if "any" in old else {})}          # every stock on every day, sold the same way: what the way of selling does alone
    if "tried" in old:
        out["tried"] = old["tried"]                                                                    # the best rule for a market without a proven one, and why it isn't enough
    held = lambda sc: np.where(strongest(D["rs"], proven & (np.floor(sc + .5) >= BUY)), sc, np.minimum(sc, CAP))
    sold = lambda sc: np.where(np.floor(held(sc) + .5) >= BUY, RB, R)                                  # a Buy is sold by quick_exit, the others by the target, the stop or on the 5th day
    for t, (sc, P, test) in tests.items():
        rows, buys = (bands(D, r, held(sc), P, test, Z.cost) for r in (R, RB))
        out["test_" + t] = [b if a["label"] in ("Buy", f"{BUY}-100") else a for a, b in zip(rows, buys)]
    out["people"] = people(D, sold(tests["oos"][0]), Z.X, held(tests["oos"][0]), Z.cost)
    out["chased"] = chased(D, sold(tests["oos"][0]), tests["oos"][0], Z.cost, Z.late)
    out["buy_ok"] = bool(proven.any())
    out["moves"] = moves(D, held(since[0]), Z.st)
    out["fallen"] = fallen(D)
    out["pace"] = pace(D)
    with np.errstate(all="ignore"):
        f = lead(D["c"], H) / lead(D["o"], 1) - 1
    out["week"] = DR.week(D, np.where(np.abs(f) < 1, f, np.nan))        # each stock's own chances to stand 3% higher, 3% lower or in between after 5 days
    sc, P, _ = tests["all"]
    sc = held(sc)
    out["tested"] = tested(D, R, Z.X, Z.J, Z.cost)
    out.update(base=M.base, effects=M.eff, situations=M.tab, gap_measured=M.gap[0], gap_se=M.gap[1])
    if M.years:
        q = (Z.F["loser"] > 0) & ~D["soon"] & np.isfinite(R)
        out["losers"] = [{"year": y, "n": n, "extra": round(e, 4), "avg": round(float(R[q & (D["yr"] == y)[:, None]].mean()), 4), "up8": round(float((D["up"][q & (D["yr"] == y)[:, None]] >= .08).mean()), 3)} for y, e, n in M.years]
    k = np.where((D["S"] | D["E"])[-1])[0]
    out["_today"] = {str(D["ids"][j]): [round(float(P[q][-1, j]), 4) for q in (*PARTS, "net", "win", "big", "down", "conf")] + [round(float(sc[-1, j]), 2), SITS[Z.o[-1, j]]] for j in k}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--market")
    ap.add_argument("--out", default=str(ROOT / "scripts" / "quick_stats.json"))
    a = ap.parse_args()
    part = lambda m: Path(a.out).with_suffix(f".{m}.part")
    if a.market:                                                # one market (run both at once), joined by a last call without --market
        part(a.market).write_text(json.dumps(run(Path(a.data), a.market)))
        return 0
    mk = {}
    for m in ("US", "HK"):
        mk[m] = json.loads(part(m).read_text()) if part(m).exists() else run(Path(a.data), m)
        part(m).unlink(missing_ok=True)
    today = {m: v.pop("_today") for m, v in mk.items()}
    Path(a.out).write_text(json.dumps({"made": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "days": H, "target": KT, "stops": KS, "grid": [float(x) for x in GRID], "columns": ["share", "result", "first_target", "target", "stop"],
                                       "points": {"moment": MOMENT, "strength": STRENGTH, "odds": ODDS, "news": NEWS, "safety": SAFETY}, "labels": {"buy": BUY, "watch": WATCH}, "sure": CONF, "calm": CALM, "states": STATES, "markets": mk}, separators=(",", ":")))
    Path(a.out).with_suffix(".today.json").write_text(json.dumps(today))
    for m, v in mk.items():
        print("==", m, v["first"], "to", v["last"], v["stocks"], "stocks", v["funds"], "funds", v["stock_days"], "days")
        print("  market", {k: [round(100 * q, 2) for q in (x[0], x[1], x[3])] for k, x in v["base"].items() if k != "yearend_raw"})
        print("  the trade against its index %.3f (se %.3f), used %.3f" % (100 * v["gap_measured"], 100 * v["gap_se"], 100 * (v["gap"] + v["plan"])))
        for k, q in v["kinds"].items():
            print("  Buys, kind %-8s label on: %s" % (k, q["ok"]), " | ".join("%s: n %d%s" % (t, q[t]["n"], "" if not q[t]["n"] else ", after costs %+.2f%% (t %.1f), gains %.0f%%" % (100 * q[t]["net"], q[t]["net_t"] or 0, 100 * q[t]["gain"])) for t in ("now", "wide", "old") if t in q))
        for k, x in v["tested"].items():
            print("  tested %-9s" % k, " | ".join("%s n %d after costs %s extra %s alike %s" % (q, x[q]["n"], *["-" if x[q][z] is None else "%+.2f (t %.1f)" % (100 * x[q][z][0], x[q][z][1]) for z in ("net", "extra", "alike")]) for q in ("early", "late", "all")))
        print("  signs, in typical days", {k: "%.3f (raw %.3f, t %.1f, n %d)" % (x[0], x[2], x[3], x[4]) for k, x in v["effects"].items()})
        for k, x in v["moves"].items():
            print("  %s: ended higher %.1f%% (se %.1f) in ordinary weeks, by score" % (k, 100 * x["up"], 100 * x["se"]), [(round(q), round(100 * (x["up"] + w), 1)) for q, w in zip(x["at"], x["add"])],
                  "| 8 of 10 between %.2f and %.2f ATR (unseen years: %.0f%% inside) | said > came" % (x["lo"], x["hi"], 100 * x["inside"]), ["%.1f>%.1f" % (100 * q[0], 100 * q[1]) for q in x["said"]])
        for t in ("test_oos", "test_all"):
            for b in v[t]:
                if b["n"]:
                    print("  %s %-6s n %7d on %4d days | after costs %5.2f%% (t %s) extra %5.2f (t %s) | gain %2.0f%% (said %2.0f) +8 %2.0f%% (said %2.0f) -8 %2.0f%%" % (t[5:], b["label"], b["n"], b["days"], 100 * b["net"], b["net_t"] and round(b["net_t"], 1), 100 * b["extra"], b["extra_t"] and round(b["extra_t"], 1), 100 * b["gain"], 100 * b["said_gain"], 100 * b["up8"], 100 * b["said_up8"], 100 * b["dn8"]), b.get("by_year") or "")
                else:
                    print("  %s %-6s none" % (t[5:], b["label"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
