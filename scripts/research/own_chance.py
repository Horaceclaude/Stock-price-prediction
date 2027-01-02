"""Can each stock have its own honest chance, instead of one number for a whole group? (January 2, 2027; results: docs/QUICK_TRADE_GRADE.md)

Part 1, higher or lower 5 trading days later (bought at the next open): the group number of the site (G: average + what the score adds), one constant (C), the
name's own size of moves (V) and 16 signs at once (L), each year 2020-2026 with weights from the years before it. Judged by log loss against G, by
said > came in tenths and by the order within a day (rank correlation with what came, t with months as units).
Part 2, 3% or more higher, lower or in between: one formula that lets the 11 signs of drops.py choose the side (J), against the chance of a big move
times one share of rises for the whole market (week() of drops.py, used by the site). The check that decided: on days when J said "more drops than
rises" for the market, what came?

    python scripts/research/own_chance.py --data DIR --market US        (about 2 minutes; DIR as for quick_stats.py)"""
import argparse
import warnings
from pathlib import Path

import numpy as np

import drops as DR
import quick_stats as Q

warnings.filterwarnings("ignore")


def roll(x, n):
    s = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(np.nan_to_num(x), 0)])
    out = np.full(x.shape, np.nan)
    out[n - 1:] = s[n:] - s[:-n]
    return out


def monthly(T, t, x):
    """average and t value, each month one case"""
    m = (T[t] // 30.44).astype(int)
    v = np.array([x[m == k].mean() for k in np.unique(m)])
    return v.mean(), v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))


def tenths(p, y):
    e = np.quantile(p, np.linspace(0, 1, 11))
    g = np.clip(np.searchsorted(e, p, "right") - 1, 0, 9)
    return " ".join("%.1f>%.1f" % (100 * p[g == i].mean(), 100 * y[g == i].mean()) for i in range(10) if (g == i).any())


def higher(D, st, score, f, who):
    """part 1"""
    cols = np.where(who.any(0))[0]
    cut = lambda k: np.asarray(D[k], float)[:, cols]
    W, c, f, yr, T, N = who[:, cols], cut("c"), f[:, cols], D["yr"], D["T"], (len(D["T"]), len(cols))
    r = np.full(N, np.nan)
    r[1:] = c[1:] / c[:-1] - 1
    r[np.abs(r) > .6] = np.nan
    k, z = np.isfinite(r) * 1., np.nan_to_num(r)
    size = {n: np.log(np.maximum(roll(np.abs(r), n) / np.maximum(roll(k, n), 1), 1e-4)) for n in (5, 20, 60, 250)}
    s60, n250, clip = np.exp(size[60]), np.maximum(roll(k, 250), 1), lambda x, a=4: np.clip(x, -a, a)
    mr = np.repeat(np.array([np.nan_to_num(np.nanmean(np.where(W[t], r[t], np.nan))) if W[t].any() else 0. for t in range(N[0])])[:, None], N[1], 1) * k
    beta = (roll(z * mr, 250) / n250 - roll(z, 250) * roll(mr, 250) / n250 ** 2) / np.maximum(roll(mr * mr, 250) / n250 - (roll(mr, 250) / n250) ** 2, 1e-9)
    F = {"size5": size[5], "size20": size[20], "size60": size[60], "size250": size[250], "range": np.log(np.maximum(cut("n"), 1e-4)), "r1": clip(r / s60), "r5": clip(cut("r5") / s60 / 5 ** .5),
         "r20": clip(cut("r20") / s60 / 20 ** .5), "r250": clip(cut("r250") / s60 / 250 ** .5), "d200": clip((c / (roll(c, 200) / 200) - 1) / s60 / 10), "rsi2": cut("rsi2") / 100, "strength": np.nan_to_num(cut("rs"), nan=.5),
         "beta": np.clip(beta, -1, 4), "up250": roll((r > 0) * 1., 250) / n250, "results": cut("soon"), "skew": clip(roll(z ** 3, 250) / np.maximum(roll(z ** 2, 250), 1e-9) ** 1.5 * 250 ** .5, 8)}
    ok = W & np.isfinite(f) & np.isfinite(cut("n")) & np.all([np.isfinite(v) for v in F.values()], 0)
    ok &= (ok.sum(1) >= 8)[:, None]
    X, y, s, P, count = np.stack(list(F.values()), -1), (f > 0) * 1., np.floor(score[:, cols] + .5), {}, ok.sum(1)

    def group(end):
        w = ok.copy()
        w[end:] = False
        o, q = w & (st == 0)[:, None], w & np.isfinite(s) & (yr >= 2018)[:, None]
        day, at, add, ns = (y * q).sum(1) / np.maximum(q.sum(1), 1), [], [], []
        for a, b in Q.RANGES:
            x = q & (s >= a) & (s < b)
            if x.sum() >= 300:
                at, add, ns = at + [float(s[x].mean())], add + [Q.shrink(*Q.by_day(((y - day[:, None]) * x).sum(1), x.sum(1).astype(float)))], ns + [int(x.sum())]
        return Q.by_day((y * o).sum(1), o.sum(1).astype(float))[0], at, Q.level(add, ns)

    def within(end, use, ridge=.3):                             # a straight line in the signs, both sides against the same day's average; every other day, each counts once
        A = B = 0
        days = [t for t in range(0, end, 2) if count[t] >= 8]
        for t in days:
            q = ok[t]
            x, v = X[t, q][:, use], y[t, q] - y[t, q].mean()
            x = x - x.mean(0)
            A, B = A + x.T @ x / len(v), B + x.T @ v / len(v)
        sc = np.sqrt(np.maximum(np.diag(A / len(days)), 1e-12))
        return np.linalg.solve(A / len(days) / np.outer(sc, sc) + ridge * np.eye(len(sc)), B / len(days) / sc) / sc

    for y0 in range(2020, 2027):
        end, w = int(np.searchsorted(yr, y0)) - Q.H - 1, ok & (yr == y0)[:, None] & np.isfinite(s)
        up, at, add = group(end)
        new = {"G": up + Q.at_score(s[w], at, add), "C": np.full(w.sum(), up)}
        for name, use in (("V", [1, 2, 3]), ("L", list(range(len(F))))):
            v = np.einsum("tjk,k->tj", X[:, :, use], within(end, use))
            new[name] = np.clip(up + (v - np.array([v[t, ok[t]].mean() if ok[t].any() else 0. for t in range(N[0])])[:, None])[w], .02, .98)
        for name, p in new.items():
            P.setdefault(name, np.full(N, np.nan))[w] = p
    E = ok & np.isfinite(P["G"])
    t, Y = np.where(E)[0], y[E]
    loss = lambda p: -(Y * np.log(p) + (1 - Y) * np.log(1 - p))
    print(f"  higher or lower: {len(Y):,} cases, {100 * Y.mean():.1f}% ended higher")
    for name, p in P.items():
        order = [(d, np.corrcoef(p[d, E[d]].argsort().argsort(), y[d, E[d]])[0, 1]) for d in np.unique(t) if p[d, E[d]].std() > 1e-9 and 0 < y[d, E[d]].mean() < 1]
        o = "order within the day %+.4f (t %.1f)" % monthly(T, np.array([d for d, _ in order]), np.array([v for _, v in order])) if order else "no order"
        print("   ", name, "log loss against G, times 10,000: %+.2f (t %+.1f)" % monthly(T, t, 1e4 * (loss(p[E]) - loss(P["G"][E]))), "|", o, "|", tenths(p[E], Y))


def joint(X, a, b, w):
    """J: two formulas at once, 3% higher and 3% lower against in between (Newton's method)"""
    k, B = X.shape[1], np.zeros(2 * X.shape[1])
    for _ in range(40):
        x, y = np.exp(np.clip(X @ B[:k], -20, 20)), np.exp(np.clip(X @ B[k:], -20, 20))
        p, q = x / (1 + x + y), y / (1 + x + y)
        h = lambda v: (X * (w * v)[:, None]).T @ X
        M = np.block([[h(p * (1 - p)), h(-p * q)], [h(-p * q), h(q * (1 - q))]])
        d = np.linalg.solve(M + 1e-6 * np.trace(M) / (2 * k) * np.eye(2 * k), np.concatenate([X.T @ (w * (p - a)), X.T @ (w * (q - b))]))
        B -= d
        if np.abs(d).max() < 1e-7:
            break
    return B[:k], B[k:]


def sides(D, f):
    """part 2: does J know on which days drops outnumber rises?"""
    F, fin, _ = DR.signs_of(D)
    yr, N = D["yr"], f.shape
    base, up, down, u, d = fin & D["S"] & np.isfinite(f), f >= DR.FAR, f <= -DR.FAR, np.full(N, np.nan), np.full(N, np.nan)
    for y0 in range(2016, 2027):
        early = np.zeros(N[0], bool)
        early[:int(np.searchsorted(yr, y0)) - Q.H - 1:5] = True
        i, j = np.where(base & early[:, None]), np.where(base & (yr == y0)[:, None])
        if len(i[0]) < 2000:
            continue
        w = 1 / np.bincount(i[0], minlength=N[0])[i[0]]
        Z = lambda q: np.stack([np.ones(len(q[0]))] + [x[q] for x in F], 1)
        a, b = joint(Z(i), up[i] * 1., down[i] * 1., w / w.mean())
        x, y = np.exp(Z(j) @ a), np.exp(Z(j) @ b)
        u[j], d[j] = x / (1 + x + y), y / (1 + x + y)
    E = np.isfinite(u)
    day = np.where(E.sum(1) > 50)[0]
    said, came = (np.array([(a[t, E[t]] * 1. - b[t, E[t]]).mean() for t in day]) for a, b in ((u, d), (up, down)))
    m = (D["T"][day] // 30.44).astype(int)
    by = lambda v: np.array([v[m == k].mean() for k in np.unique(m)])
    neg = said < 0
    print(f"  J, rises minus drops of the whole market: months' correlation of said and came {np.corrcoef(by(said), by(came))[0, 1]:+.2f}; "
          f"{neg.sum()} of {len(day)} days with more drops said: said {100 * said[neg].mean():+.1f}, came {100 * came[neg].mean():+.1f} points")
    W = DR.week(D, f)
    print(f"  used: a big move times one share of rises ({100 * W['split']:.1f}%):", {q: (c["said"], c["came"]) for q, c in W["check"].items()})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--market", default="US")
    a = ap.parse_args()
    Z = Q.prepare(Path(a.data), a.market)
    D = Z.D
    f = Q.lead(D["c"], Q.H) / Q.lead(D["o"], 1) - 1
    f = np.where(np.abs(f) < 1, f, np.nan)
    score = Z.unseen(2018)[0]
    for kind, who in (("stocks", D["S"]), ("funds", D["E"])):
        print(a.market, kind)
        higher(D, Z.st, score, f, who)
    print(a.market, "stocks")
    sides(D, f)
