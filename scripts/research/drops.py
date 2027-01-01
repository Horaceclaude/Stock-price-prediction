"""How fast does a name rise and drop, and how likely is a sudden move? (Research behind site/movepace.js and the sudden-drop part of the
quick-trade score.)

Four numbers for the next 5 trading days, known at the close:

  up      the average change of its rising days (rise speed, % a day)
  down    the average size of its falling days (drop speed, % a day)
  drop    the chance of at least one sudden drop: a close 3% or more below the close before
  rise    the chance of at least one sudden rise: a close 3% or more above the close before

All four use the same few signs: the usual size of the name's own moves (average size of a day's change over 5, 20, 60 and 250 days, and a
typical day's range, ATR), that of its whole market (average stock, over 5, 20 and 250 days), whether results are due within the 5 days, and
whether the market has just fallen 3% in 5 days. Each sign is a logarithm times a weight, plus the square of the name's own size, so that calm and jumpy names fit alike.

  speeds    exp(sum). Weights: smallest x/m + ln m, whose average is smallest at the true average whatever the distribution looks like
            (d/dm (E[x]/m + ln m) = 0 at m = E[x]), and which counts percentage errors, so calm and jumpy names count alike
  chances   1 / (1 + exp(-sum)). Weights: smallest log loss, whose average is smallest at the true chance

What was tried besides and did not help, or next to nothing (January 1, 2027): the number of sudden drops so far, the worst day of the year, the returns of 5, 20 and
250 days, the distance from the 200-day average, RSI, beta, turnover, official news of the last 5 days, and decision trees in place of the formula.
Whether rises were faster than drops, or a name had more rises, said nothing about the next 5 days' return: the page shows that as a fact, not as a signal.

    python scripts/research/drops.py --data DIR [--out scripts/move_stats.json]          (DIR: as for quick_stats.py)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
np.seterr(all="ignore")
H, SUDDEN, TINY = 5, .03, 1e-4
OWN, MARKET, LEAST = (5, 20, 60, 250), (5, 20, 250), 200          # windows in trading days; days with a price needed among the last 250
SIGNS = [f"own{n}" for n in OWN] + ["range", "square"] + [f"market{n}" for n in MARKET] + ["results", "fell"]
WHAT = ("up", "down", "drop", "rise")
KINDS = ("stock", "fund")


def rolled(x, n):
    """sum of the last n rows"""
    z = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(x, 0)])
    o = np.full(x.shape, np.nan)
    o[n - 1:] = z[n:] - z[:-n]
    return o


def ahead(x, h=H):
    """sum of the next h rows"""
    z = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(x, 0)])
    o = np.full(x.shape, np.nan)
    o[:-h] = z[h + 1:] - z[1:-h]
    return o


def changes(c):
    """a day's change; a day without a price gives none, and one beyond 60% is a split or a wrong price"""
    c = np.asarray(c, float)
    r = np.vstack([np.full((1, c.shape[1]), np.nan), c[1:] / c[:-1] - 1])
    r[np.abs(r) > .6] = np.nan
    return r


def log_size(x):
    return np.log(np.maximum(x, TINY) / SUDDEN)


def signs_of(D, r=None):
    """the 11 signs of every name on every day (days x names), in the order of SIGNS"""
    r = changes(D["c"]) if r is None else r
    ok = np.isfinite(r)
    a, N = np.where(ok, np.abs(r), 0.), r.shape
    own = [log_size(rolled(a, n) / np.maximum(rolled(ok * 1., n), 1)) for n in OWN] + [log_size(np.asarray(D["n"], float))]
    S = D["S"] & ok
    day = np.array([a[t][S[t]].mean() if S[t].sum() >= 20 else np.nan for t in range(N[0])])
    wide = lambda v: np.repeat(v[:, None], N[1], 1)
    mk = [wide(log_size(np.array([np.nanmean(day[max(0, t - n + 1):t + 1]) for t in range(N[0])]))) for n in MARKET]
    F = own + [np.mean(own, 0) ** 2] + mk + [D["soon"] * 1., wide((D["mk"] <= -.03) * 1.)]
    enough = (rolled(ok * 1., 250) >= LEAST) & (rolled(ok * 1., 60) >= 55)
    return F, enough & np.all([np.isfinite(f) for f in F], 0), r


def outcomes(r):
    """what happened in the next 5 days: sums and numbers of the rising and the falling days, and whether a sudden drop or rise came"""
    ok = np.isfinite(r)
    u, d = ok & (r > 0), ok & (r < 0)
    return {"up": (ahead(np.where(u, r, 0.)), ahead(u * 1.)), "down": (ahead(np.where(d, -r, 0.)), ahead(d * 1.)),
            "drop": (ahead((ok & (r <= -SUDDEN)) * 1.) > 0, None), "rise": (ahead((ok & (r >= SUDDEN)) * 1.) > 0, None)}, ahead(ok * 1.) >= 4


def fit(X, y, k, w, steps=40):
    """weights b. Speeds (k: number of days): smallest sum of w (y e^-Xb + k Xb); chances (k None): smallest log loss. Newton's method"""
    b = np.zeros(X.shape[1])
    b[0] = np.log((w * y).sum() / (w * k).sum()) if k is not None else 0.
    for _ in range(steps):
        e = np.clip(X @ b, -20, 20)
        if k is not None:
            g, W = X.T @ (w * (k - y * np.exp(-e))), w * k
        else:
            p = 1 / (1 + np.exp(-e))
            g, W = X.T @ (w * (p - y)), w * p * (1 - p) + 1e-12
        M = (X * W[:, None]).T @ X
        d = np.linalg.solve(M + 1e-6 * np.trace(M) / len(b) * np.eye(len(b)), g)
        b -= d
        if np.abs(d).max() < 1e-7:
            break
    return b


def value(what, e):
    return np.exp(e) if what in ("up", "down") else 1 / (1 + np.exp(-np.clip(e, -20, 20)))


def group_of(D, kind):
    """the names a formula is fitted on: tradable stocks; funds with the leveraged ones (their own size says how they move)"""
    return D["S"] if kind == "stock" else D["E"] | D.get("lever", np.zeros(D["E"].shape, bool))


def walk(D, first, what=WHAT, every=5, r=None, last_year=9999):
    """{what: chances or speeds (days x names)} for every day from the year `first` on, each year with weights fitted on the years before it only;
    and the weights of all years together {kind: {what: b}}"""
    F, fin, r = signs_of(D, r)
    Y, seen = outcomes(r)
    yr, N = D["yr"], r.shape
    out, final = {w: np.full(N, np.nan, np.float32) for w in what}, {}
    step = np.zeros(N[0], bool)
    step[::every] = True                                            # every fifth day: cases that don't overlap
    etf = np.broadcast_to(np.asarray(D["etf"], bool)[None], N)
    for kind in KINDS:
        base = fin & seen & group_of(D, kind) & step[:, None]
        mine = fin & (etf if kind == "fund" else ~etf)
        years = [y for y in np.unique(yr) if first <= y <= last_year]
        for y in years + [10 ** 4]:
            end = (np.searchsorted(yr, y) if y < 10 ** 4 else N[0]) - H - 1
            i = np.where(base & (np.arange(N[0]) < end)[:, None])
            if len(i[0]) < 2000:
                continue
            X = np.stack([np.ones(len(i[0]))] + [f[i] for f in F], 1)
            w = 1 / np.bincount(i[0], minlength=N[0])[i[0]]           # every day counts once, however many names it has
            j = np.where(mine & (yr == y)[:, None])
            Z = np.stack([np.ones(len(j[0]))] + [f[j] for f in F], 1)
            for q in what:
                t, k = Y[q]
                b = fit(X, t[i].astype(float), None if k is None else k[i], w / w.mean())
                if y == 10 ** 4:
                    final.setdefault(kind, {})[q] = b
                else:
                    out[q][j] = value(q, Z @ b)
    return out, final, Y, seen & fin
