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

The weights are fitted by quick_stats.py (walk() below) and stored in scripts/quick_stats.json ("pace"); the website works the four numbers out in
site/movepace.js, and scripts/check_quick.py does it a second time. This file on its own counts the sudden moves of the past and their causes:

    python scripts/research/drops.py --data DIR --site DIR          (data: as for quick_stats.py; site: the website's data folder) -> scripts/sudden_moves.json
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


# ---------------------------------------------------------------------- where does it stand 5 trading days later: 3% higher, 3% lower, or in between?
FAR = .03


def week(D, f, first=2018, every=5):
    """Each stock's own chances, for site/movepace.js. f: the change from the next open to the 5th close. Two parts:
      far    the chance that it ends 3% or more away, up or down: the same 11 signs as above, every fifth day, every day counts once
      split  the share of the rises among those big moves: one number for the whole market. (A formula that let the signs choose the side said
             "more drops than rises" for nearly every stock on some days, and the past shows no connection with what came: docs/QUICK_TRADE_GRADE.md)
    b: the weights from all years. The check: each year from `first` on with the weights of the years before it only: [said, came] in ten groups
    from the lowest to the highest chance, and year by year. Funds did not pass the test and have no such chances"""
    F, fin, _ = signs_of(D)
    yr, N, base = D["yr"], f.shape, fin & D["S"] & np.isfinite(f)
    Y, step = {"up": f >= FAR, "down": f <= -FAR}, np.zeros(N[0], bool)
    step[::every] = True
    said = {q: np.full(N, np.nan) for q in Y}
    for y in [y for y in np.unique(yr) if y >= first] + [10 ** 4]:
        end = (np.searchsorted(yr, y) if y < 10 ** 4 else N[0]) - H - 1
        i = np.where(base & step[:, None] & (np.arange(N[0]) < end)[:, None])
        w = 1 / np.bincount(i[0], minlength=N[0])[i[0]]
        u, d = (Y[q][i] * 1. for q in Y)
        b = fit(np.stack([np.ones(len(i[0]))] + [x[i] for x in F], 1), u + d, None, w / w.mean())
        split = float((w * u).sum() / (w * (u + d)).sum())
        j = np.where(base & (yr == y)[:, None])
        if len(j[0]):
            p = value("far", np.stack([np.ones(len(j[0]))] + [x[j] for x in F], 1) @ b)
            said["up"][j], said["down"][j] = p * split, p * (1 - split)
    z, out = np.isfinite(said["up"]), {"far": FAR, "first": first, "b": [float(f"{x:.6g}") for x in b], "split": round(split, 5), "check": {}}
    r4 = lambda x: round(float(x), 4)
    for q in Y:
        p, t = said[q][z], Y[q][z]
        g = np.clip(np.searchsorted(np.quantile(p, np.linspace(0, 1, 11)), p, "right") - 1, 0, 9)
        out["check"][q] = {"n": len(p), "said": r4(p.mean()), "came": r4(t.mean()), "tenths": [[r4(p[g == k].mean()), r4(t[g == k].mean())] for k in range(10)]}
    ys = [y for y in np.unique(yr) if (z & (yr == y)[:, None]).any()]
    out["years"] = [[int(y)] + [r4(v[z & (yr == y)[:, None]].mean()) for q in Y for v in (said[q], Y[q])] for y in ys]
    return out


# ---------------------------------------------------------------------- what was behind the sudden moves of the past?
CAUSES = ("results", "bad", "market", "industry", "news", "jumpy", "back", "on", "none")


def causes(folder: Path, m: str, site: Path, first=2016) -> dict:
    """Every day since `first` on which a tradable name closed 3% or more below (above) the close before, put under the first cause that fits:
      results   its results came out on that day or the day before
      bad       bad official news or new shares on that day or the day before
      market    the index, times the name's usual share in its moves (beta), moved the same way by at least half as much as the name
      industry  the middle stock of its industry did (industries with 8 names or more)
      news      other official news on that day or the day before
      jumpy     the move was at most 1.5 typical days of this name (ATR at the close before): for it, 3% is nothing special
      back, on  it had moved 5% or more in 5 days the other way (and went back), or the same way (and went on)
      none      none of these. Newspapers' stories of past years aren't in our data, so some of these had a reason we can't see
    site: the website's data folder (industries in index.json, dividends in prices/, so that a dividend isn't taken for a drop)."""
    import quick_stats as Q
    D = Q.load(folder, m)
    meta, c, T, yr, etf = json.loads((folder / m / f"{m}_meta.json").read_text()), D["c"].astype(float), D["T"], D["yr"], D["etf"]
    N, no = c.shape, np.zeros((1, c.shape[1]), bool)
    r, lag = changes(c), lambda x: np.vstack([np.full((1, N[1]), np.nan), x[:-1]])
    industry = {x["id"]: x.get("sec") or "" for x in json.loads((site / "index.json").read_text())}
    for j, i in enumerate(meta["ids"]):
        p = site / "prices" / (i.replace(":", "_") + ".json")
        for t, a in (json.loads(p.read_text()).get("div") or []) if p.exists() else []:
            k = int(np.searchsorted(T, t))
            if 0 < k < len(T) and T[k] == t and c[k - 1, j] > a:
                r[k, j] = c[k, j] / (c[k - 1, j] - a) - 1
    fl, ann = Q.us_flags(folder, D) if m == "US" else Q.hk_flags(folder, D), np.zeros(N, bool)
    for j, i in enumerate(meta["ids"]):
        for d in meta["results"].get(i, []):
            k = int(np.searchsorted(T, d))
            if k < len(T) and T[k] - d <= 6:
                ann[k, j] = True
    two = lambda f: f | np.vstack([no, f[:-1]])
    known = np.vstack([no, (D["S"] | D["E"])[:-1]]) & np.isfinite(r) & (yr >= first)[:, None]          # tradable at the close before
    I = D["idx"]["SPY" if m == "US" else "2800.HK"]
    ip = np.array(I["p"], float)[np.clip(np.searchsorted(np.array(I["t"]), T, "right") - 1, 0, len(I["p"]) - 1)]
    b = lag(Q.beta(D["c"], np.r_[np.nan, np.diff(np.log(ip))], np.ones(N[1], bool)))
    index = np.where(np.isfinite(b), b, 1.) * np.r_[np.nan, ip[1:] / ip[:-1] - 1][:, None]
    sec, middle = np.array([industry.get(i, "") for i in meta["ids"]]), np.full(N, np.nan)
    for s in np.unique(sec[~etf]):
        j = np.where((sec == s) & ~etf)[0]
        if s and len(j) >= 8:
            middle[:, j] = np.nanmedian(np.where(known[:, j], r[:, j], np.nan), 1)[:, None]
    typ, r5 = lag(D["n"].astype(float)), lag(D["r5"].astype(float))
    out = {"first": str(np.datetime64(int(T[yr >= first][0]), "D")), "last": str(np.datetime64(int(T[-1]), "D"))}
    for kind, who in (("stock", ~etf), ("fund", etf)):
        for name, sign in (("drop", -1), ("rise", 1)):
            z, R = known & who[None], sign * r
            hit = z & (R >= SUDDEN)
            tests = {"results": two(ann | fl["results"]), "bad": two(fl["bad"] | fl["dilute"]), "market": sign * index >= .5 * R, "industry": sign * middle >= .5 * R, "news": two(fl["other"]),
                     "jumpy": R <= 1.5 * typ, "back": -sign * r5 >= .05, "on": sign * r5 >= .05, "none": np.ones(N, bool)}
            left, rows, size = hit.copy(), {}, float(hit.sum())
            for k in CAUSES:
                x = left & tests[k]
                left &= ~x
                rows[k] = [int(x.sum()), round(float(x.sum() / size), 4), round(float(r[x].mean()), 4) if x.any() else None]
            per = [float((hit[yr == y].sum(0) > 0)[z[yr == y].sum(0) > 150].mean()) for y in np.unique(yr) if y >= first and (z[yr == y].sum(0) > 150).any()]
            on = lambda f: round(float(hit[z & f].mean()), 4) if (z & f).any() else None
            out.setdefault(kind, {})[name] = {"n": int(size), "days": int(z.sum()), "share": round(float(size / z.sum()), 5), "names": round(float(np.mean(per)), 3), "middle": round(float(np.median(r[hit])), 4),
                                              "causes": rows, "on_results": on(tests["results"]), "on_bad": on(tests["bad"])}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--site", type=Path, required=True)
    ap.add_argument("--market", default="US,HK")
    ap.add_argument("--out", type=Path, default=ROOT / "scripts" / "sudden_moves.json")
    a = ap.parse_args()
    old = json.loads(a.out.read_text()) if a.out.exists() else {}
    mk = {**old.get("markets", {}), **{m: causes(a.data, m, a.site) for m in a.market.split(",")}}
    a.out.write_text(json.dumps({"made": dt.date.today().isoformat(), "sudden": SUDDEN, "markets": mk}, separators=(",", ":")) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
