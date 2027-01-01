"""Can a quick trade win 90 times out of 100? (January 1, 2027, after a reader asked why a Buy has only a 54% chance to be higher a week later.)

Four looks at US stocks, each year judged only with what was known before it -> scripts/ninety.json, shown in the box "Our Buys":

  buys    the Buys of 2018 to today: higher after 5 trading days, and sold by their own rule, against all stocks
  search  (a) decision trees with 15 signs, fitted on the years before each year: how often did the cases rise that looked surest?
          (b) every sign cut at 10 levels, and pairs and triples of these conditions: which had the most risers in 2016-2021 (at least 30
          days in 3 years), and what did they do from 2022 on?
  plans   the usual way to a high share of gains: sell at a small goal, otherwise wait. Gains and average result of the Buys and of stocks
          drawn at random, against the fund SPY over the same days (t: months as independent units)
  index   the S&P 500 since 1970 (without dividends): how often was it higher after a week ... 15 years, from every possible start

    python scripts/research/ninety.py --data DIR          (data: as for quick_stats.py)

Costs 0.05% per trade. Goals are filled at the goal, or at the open when it opens above; a loss is taken at the last close. Companies that have left the market are missing,
so the real losses are larger.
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
COST, FIRST, SPLIT = .0005, 2018, 2022
PLANS = ((.0025, 5), (.005, 5), (.01, 20), (.02, 60), (.05, 250))
HOLD = (5, 21, 250, 1250, 2500, 3750)
r4 = lambda x: round(float(x), 4)      # noqa: E731


def sell_at(L, n, goal, o, h, c):
    """L: [(day, name)], bought at the next open; sold at the goal, otherwise at the close of day n. -> results before costs, days held"""
    t, j = L.T
    out, held, e, live = np.full(len(L), np.nan), np.full(len(L), n), o[t + 1, j], np.ones(len(L), bool)
    last = e.copy()
    for i in range(n):
        H, O, C = h[t + 1 + i, j], o[t + 1 + i, j], c[t + 1 + i, j]
        hit = live & (H >= e * (1 + goal))
        out[hit] = ((np.maximum(e * (1 + goal), O) if i else e * (1 + goal)) / e - 1)[hit]
        held[hit], live, last = i + 1, live & ~hit, np.where(np.isfinite(C), C, last)
    out[live] = (last / e - 1)[live]
    return out, held


def t_months(day, x):
    m = day // 30.44
    v, n = (np.array([f(x[m == k]) for k in np.unique(m)]) for f in (np.sum, len))
    return x.mean() / (np.sqrt(((v - n * x.mean()) ** 2).sum()) / len(x))


def plans(D, buys, some):
    """the small goals, for the Buys and for stocks drawn at random"""
    o, h, c, T, sp = D["o"], D["h"], D["c"], D["T"], list(D["ids"]).index("US:SPY")
    out = []
    for goal, n in PLANS:
        row = {"goal": goal, "days": n}
        for name, L in (("buys", buys), ("any", some)):
            L = L[L[:, 0] + n < len(T)]
            x, held = sell_at(L, n, goal, o, h, c)
            fund = c[L[:, 0] + held, sp] / o[L[:, 0] + 1, sp] - 1
            k = np.isfinite(x) & np.isfinite(fund)
            x, fund, day, held = x[k] - COST, fund[k], T[L[k, 0]], held[k]
            row[name] = {"n": len(x), "gain": r4((x > 0).mean()), "net": r4(x.mean()), "up": r4(x[x > 0].mean()), "down": r4(x[x <= 0].mean()), "held": round(float(held.mean()), 1),
                         "fund": r4(fund.mean()), "lead": r4((x - fund).mean()), "lead_t": round(float(t_months(day, x - fund)), 1)}
        out.append(row)
    return out


def trees(X, y, yr, t, start):
    from sklearn.ensemble import HistGradientBoostingClassifier as Trees
    rng, p = np.random.default_rng(1), np.full(len(y), np.nan)
    for q in range(FIRST, int(yr.max()) + 1):
        i, w = np.where(t < start[q] - 6)[0], yr == q
        i = rng.choice(i, min(len(i), 350_000), False)
        p[w] = Trees(max_iter=120, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=400, l2_regularization=10, random_state=0).fit(X[i], y[i]).predict_proba(X[w])[:, 1]
    k = np.isfinite(p)
    p, y, t = p[k], y[k], t[k]
    best = np.argsort(-p)[:len(p) // 100]
    return {"n": len(p), "came": r4(y.mean()), "most": r4(p.max()), "top": {"n": len(best), "days": len(np.unique(t[best])), "said": r4(p[best].mean()), "came": r4(y[best].mean())}}


def rules(X, y, yr, t):
    old, C = yr < SPLIT, []
    for x in X.T:
        q = np.nanquantile(x[old], [.02, .05, .1, .2, .5, .8, .9, .95, .98])
        C += [x <= v for v in q[:5]] + [x >= v for v in q[4:]]
    C = np.stack(C, 1)
    A, B, a, b, ta, ya = C[old].astype(np.float32), C[~old], y[old].astype(np.float32), y[~old], t[old], yr[old]
    both, up = A.T @ A, A.T @ (A * a[:, None])
    i, j = np.triu_indices(A.shape[1], 1)
    share = np.where(both[i, j] >= 300, up[i, j] / np.maximum(both[i, j], 1), 0)
    R, tried = {(q,): a[A[:, q] > 0].mean() for q in range(A.shape[1])}, int((share > 0).sum()) + A.shape[1]
    for q in np.argsort(-share)[:150]:                                 # the best 150 pairs, each with every third condition
        R[(i[q], j[q])] = share[q]
        m = (A[:, i[q]] > 0) & (A[:, j[q]] > 0)
        n, u = A[m].sum(0), A[m].T @ a[m]
        tried += int((n >= 300).sum())
        R.update({tuple(sorted({i[q], j[q], e})): u[e] / n[e] for e in np.where(n >= 300)[0]})
    L = sorted(R.items(), key=lambda v: -v[1])

    def look(r):
        m, k = np.all(A[:, list(r)] > 0, 1), np.all(B[:, list(r)], 1)
        return {"then": r4(a[m].mean()), "n": int(m.sum()), "days": len(np.unique(ta[m])), "years": len(np.unique(ya[m])), "later": r4(b[k].mean()) if k.any() else None, "later_n": int(k.sum())}
    top, good = look(L[0][0]), []
    for r, _ in L[:3000]:
        x = look(r)
        if x["days"] >= 30 and x["years"] >= 3:
            good.append(x)
        if len(good) == 60:
            break
    good = [x for x in good if x["later_n"] >= 100]
    return {"tried": tried, "over90": int(sum(v >= .9 for v in R.values())), "first": top, "best": {"n": len(good), "then": r4(np.mean([x["then"] for x in good])), "later": r4(np.mean([x["later"] for x in good])), "most": r4(max(x["later"] for x in good))}}


def index(f):
    q = json.loads(f.read_text())["_GSPC"]
    c, day = np.array(q["p"], float), lambda t: (dt.date(1970, 1, 1) + dt.timedelta(int(t))).isoformat()
    return {"first": day(q["t"][0]), "last": day(q["t"][-1]), "rows": [[n, r4((c[n:] > c[:-n]).mean()), len(c) - n, r4((c[n:] / c[:-n]).min() - 1)] for n in HOLD]}


def main():
    import buys as B
    import quick_stats as Q
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "scripts" / "ninety.json")
    a = ap.parse_args()
    Z = Q.prepare(a.data, "US")
    D, (sc, _) = Z.D, Z.unseen(FIRST)
    c, yr = D["c"], D["yr"]
    since = D["S"] & (yr >= FIRST)[:, None]
    f = B.top(D["rs"], since & (np.floor(sc + .5) >= 65) & ~Q.is_loser(D), 6)
    R, week = Q.quick_exit(D) - COST, Q.lead(c, 5) / Q.lead(D["o"], 1) - 1
    share = lambda x, g: r4((x[g & np.isfinite(x)] > 0).mean())      # noqa: E731
    x = R[f & np.isfinite(R)]
    own = {"n": int((f & np.isfinite(week)).sum()), "week": share(week, f), "any_week": share(week, since), "steps": share(R, f), "any_steps": share(R, since), "net": r4(x.mean()), "any_net": r4(np.nanmean(R[since])), "up": r4(x[x > 0].mean()), "down": r4(x[x <= 0].mean())}
    some = np.argwhere(since & np.isfinite(R))
    P = plans(D, np.argwhere(f & np.isfinite(R)), some[np.random.default_rng(3).choice(len(some), 40_000, False)])
    mean = lambda n: Q.mean(c, n)      # noqa: E731
    F = [c / Q.lag(c, 1) - 1, D["r5"], D["r20"], D["r250"], D["rsi"], D["rsi2"], D["d20"], c / mean(50) - 1, c / mean(200) - 1, D["A"] / c, D["vr"], D["rs"], D["mom"], np.repeat(D["mk"][:, None], c.shape[1], 1), D["sudden"]]
    ok = D["S"] & np.isfinite(week) & (yr >= 2016)[:, None]
    t = np.where(ok)[0]
    X, y = np.stack([np.asarray(v, np.float32)[ok] for v in F], 1), week[ok] > 0
    out = {"made": dt.date.today().isoformat(), "first": FIRST, "last": (dt.date(1970, 1, 1) + dt.timedelta(int(D["T"][-1]))).isoformat(), "cost": COST, "buys": own,
           "trees": trees(X, y, yr[t], t, {q: int(np.searchsorted(yr, q)) for q in range(FIRST, int(yr.max()) + 1)}), "rules": rules(X, y, yr[t], t), "plans": P, "index": index(a.data / "US" / "indexes.json")}
    a.out.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
