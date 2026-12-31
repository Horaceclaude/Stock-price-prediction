"""How well can the next closing price be predicted? (Not the website: research behind site/tomorrow.js.)

What was tried, on daily prices of every stock and fund on the site since 2016, each forecast made only with the days before it:

  the last days of the name itself (its last day, week and month, where it closed in the day's range, its opening gap): nothing for US
  names and for funds; next to nothing for Hong Kong stocks (0.2% of the variance), so it is not used
  the other market's session: Hong Kong's stocks open after a whole trading day in New York. What US funds that hold Chinese
  shares (FXI, KWEB) and SPY did in that session says something about the next Hong Kong close, in every single year. A company
  that is listed in both cities also has its own US price
  (the other way round, Hong Kong's day is in the US pre-market price already: scripts/research/extended.py measures that one)

The Hong Kong rule, for each name a sum of 7 numbers times their weights:
  x   for each of the three US funds: first price of the US session to its last one, and the close before it to its first one; and the last
      day of the Hong Kong index fund (2800), because the US funds follow that day too
  w   least squares on the last 750 trading days, held toward beta x the index fund's own weights as strongly as by 4000 days (stocks) or
      300 days (funds, and names listed in both cities). beta: the name's moves against the index fund's in these 750 days
  own for names listed in both cities also the same two moves of the US share and the name's own last day
Two more funds added nothing: MCHI moves like FXI, and the two then got large weights with opposite signs, so that one late price would have
spoiled the forecast; EWH (Hong Kong shares) hardly trades before the opening. Fitted again every
21 trading days. The website fits once a day, with the same code in JavaScript (tests/test_tomorrow.py compares the two).

    python scripts/research/tomorrow.py --data DIR [--out scripts/tomorrow_stats.json]      (DIR: as for quick_stats.py)

Writes, for each market and group: right (direction), up (how often the price rose at all), miss and miss0 (average miss of the forecast
and of "the price stays as it is"), width (how much of the spread is left), chance (a, b: the chance of a higher close is
Phi(a + b x forecast / spread)), inside (how often the close was in the 80% range), open (how often the direction from the OPENING to the
close was right: what somebody who buys at the opening can still use), and the same by year. Only names listed today are in the data.
"ext" (US prices outside trading hours) is kept as it is: the last line that extended.py prints, with its check on the last year as "test"; "market"
is the weight of the whole market's move for a name nobody has traded yet, and "alone" how well that did (the same script, first part)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from math import erf, sqrt
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
np.seterr(all="ignore")
FUNDS, INDEX = ["US:SPY", "US:FXI", "US:KWEB"], "HK:2800"
DAYS, MIN_DAYS, STEP, FIRST = 750, 60, 21, 520
HOLD = {"stocks": 4000, "funds": 300, "both": 300}
HOLD_INDEX, HOLD_OWN, TINY = 20, 100, 1e-10
# US share, Hong Kong share of the same company
TWINS = {"BABA": "9988", "JD": "9618", "NTES": "9999", "HSBC": "0005", "HTHT": "1179", "ONC": "6160", "TCOM": "9961", "BIDU": "9888", "YUMC": "9987", "ZTO": "2057", "BEKE": "2423", "PUK": "2378",
         "MFC": "0945", "TME": "1698", "LI": "2015", "XPEV": "9868", "NIO": "9866", "EDU": "9901", "MNSO": "9896", "BILI": "9626", "ZLAB": "9688"}


def moves(ta, tb, o, c) -> np.ndarray:
    """for every Hong Kong day: the two log moves of one US price (session, night before it) in the sessions between that day's close and the
    next Hong Kong opening. ta, tb: the days of the two markets"""
    x = np.zeros((len(ta), 2))
    for t in range(len(ta) - 1):
        i, j = np.searchsorted(tb, ta[t]), np.searchsorted(tb, ta[t + 1])
        if j > i > 0:
            if np.isfinite(o[i]) and np.isfinite(c[j - 1]):
                x[t, 0] = np.log(c[j - 1] / o[i])
            if np.isfinite(o[i]) and np.isfinite(c[i - 1]):
                x[t, 1] = np.log(o[i] / c[i - 1])
    return x


def weights(X, R, ix, own, hold) -> np.ndarray:
    """X: days x 7; R: days x names, the next day's log move or NaN; own: {column: days x 3}; hold: per name. Returns names x 10"""
    K = X.shape[1]
    S = X.T @ X / len(X) + TINY * np.eye(K)
    w, R0 = np.isfinite(R), np.nan_to_num(R)
    y = R0[:, ix]
    index = np.linalg.solve(X.T @ X + HOLD_INDEX * S, X.T @ y)
    beta = (R0 * y[:, None]).sum(0) / np.maximum((w * y[:, None] ** 2).sum(0), 1e-9)
    XX, Xy = np.einsum("ti,tj,tn->nij", X, X, w.astype(float)), X.T @ R0
    out = np.full((R.shape[1], K + 3), np.nan)
    for j in np.where(w.sum(0) >= MIN_DAYS)[0]:
        b0 = beta[j] * index
        if j in own:
            Z = np.column_stack([X, own[j]])[w[:, j]]
            H = np.zeros((K + 3, K + 3))
            H[:K, :K] = hold[j] * S
            H[K:, K:] = np.diag(HOLD_OWN * ((Z[:, K:] ** 2).mean(0) + TINY))
            out[j] = np.linalg.solve(Z.T @ Z + H, Z.T @ R0[w[:, j], j] + H @ np.r_[b0, 0, 0, 0])
        else:
            out[j] = np.r_[np.linalg.solve(XX[j] + hold[j] * S, Xy[:, j] + hold[j] * S @ b0), 0, 0, 0]
    return out


def summary(r, p, sd, gap, k, year) -> dict:
    """k: which cases count"""
    y, x, d, g, yr = r[k], p[k], sd[k], gap[k], np.broadcast_to(year[:, None], r.shape)[k]
    moved, z = y != 0, x / d
    # probit by Newton steps: P(up) = Phi(a + b z)
    b, Z, up = np.zeros(2), np.column_stack([np.ones(moved.sum()), z[moved]]), (y[moved] > 0).astype(float)
    pdf, cdf = (lambda q: np.exp(-q * q / 2) / sqrt(2 * np.pi)), np.vectorize(lambda q: .5 * (1 + erf(q / sqrt(2))))
    some = slice(None, None, max(1, len(up) // 60000))
    for _ in range(8):
        e = Z[some] @ b
        f, q = pdf(e), np.clip(cdf(e), 1e-6, 1 - 1e-6)
        h = f * f / (q * (1 - q))
        b = b + np.linalg.solve((Z[some] * h[:, None]).T @ Z[some], Z[some].T @ (f * (up[some] - q) / (q * (1 - q))))
    u = (y - x) / d
    lo, hi = np.quantile(u, [.1, .9])
    one = lambda a: {"n": int(a.sum()), "right": round(float(np.mean((x[a & moved] > 0) == (y[a & moved] > 0))), 4), "up": round(float(np.mean(y[a & moved] > 0)), 4),          # noqa: E731
                     "miss": round(float(np.abs(y - x)[a].mean()), 5), "miss0": round(float(np.abs(y[a]).mean()), 5), "inside": round(float(np.mean((u[a] > lo) & (u[a] < hi))), 4)}
    rest = y - g
    ok = np.isfinite(rest) & (rest != 0)
    out = one(np.ones(len(y), bool))
    years = [dict(year=int(q), **one(yr == q)) for q in np.unique(yr)]
    share = np.array([q["right"] for q in years]) - .5
    out.update(width=round(float(sqrt(((y - x) ** 2).sum() / (y ** 2).sum())), 3), chance=[round(float(q), 3) for q in b], open=round(float(np.mean((x[ok] > 0) == (rest[ok] > 0))), 4),
               t_years=round(float(share.mean() / (share.std(ddof=1) / sqrt(len(share)))), 1), years=years)
    return out


def main() -> None:
    import quick_stats as Q
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "scripts" / "tomorrow_stats.json")
    a = ap.parse_args()
    M = {}
    for m in ("US", "HK"):
        _, T, o, _, _, c, v, _ = Q.read_prices(a.data, m)
        meta = json.loads((a.data / m / f"{m}_meta.json").read_text())
        x = np.log(c / Q.lag(c, 1))
        bad = (np.abs(x) > .6) & (np.abs(x + Q.lead(x, 1)) < .15)
        o[bad] = c[bad] = np.nan
        M[m] = (T, o.astype(float), c.astype(float), v, meta["ids"], np.array(meta["etf"]))
    stats = {}
    for m in ("US", "HK"):
        T, o, c, v, ids, etf = M[m]
        year = np.array(T, "datetime64[D]").astype("datetime64[Y]").astype(int) + 1970
        r, gap = np.full(c.shape, np.nan), np.full(c.shape, np.nan)
        r[:-1], gap[:-1] = np.log(c[1:] / c[:-1]), np.log(o[1:] / c[:-1])
        r[(np.abs(r) > .6) | ~(v > 0)] = np.nan
        both = np.zeros(len(ids), bool)
        if m == "HK":
            U, uo, uc, _, uid, _ = M["US"]
            past = np.nan_to_num(np.vstack([np.full((1, len(ids)), np.nan), r[:-1]]))
            ix = ids.index(INDEX)
            X = np.column_stack([moves(T, U, uo[:, uid.index(f)], uc[:, uid.index(f)]) for f in FUNDS] + [past[:, ix]])
            own = {ids.index("HK:" + h): np.column_stack([moves(T, U, uo[:, uid.index("US:" + u)], uc[:, uid.index("US:" + u)]), past[:, ids.index("HK:" + h)]])
                   for u, h in TWINS.items() if "US:" + u in uid and "HK:" + h in ids}
            both[list(own)] = True
            hold = np.where(both, HOLD["both"], np.where(etf, HOLD["funds"], HOLD["stocks"]))
            p = np.full(c.shape, np.nan)
            for s in range(FIRST, len(T), STEP):                    # the result of day s-1 is known only at the close of day s
                q, e = slice(max(0, s - DAYS), s - 1), slice(s, min(len(T), s + STEP))
                w = weights(X[q], r[q], ix, {j: z[q] for j, z in own.items()}, hold)
                p[e] = X[e] @ w[:, :-3].T
                for j, z in own.items():
                    p[e, j] += z[e] @ w[j, -3:]
        else:                                                       # US: the average move of the market's stocks on the days before
            mean = np.nanmean(np.where(etf, np.nan, r), axis=1)
            known = np.cumsum(np.nan_to_num(mean)) / np.arange(1, len(mean) + 1)
            p = np.broadcast_to(np.r_[np.nan, known[:-1]][:, None], c.shape).copy()
        s2, v2 = np.full(c.shape, np.nan), np.nanvar(r[260:380], axis=0)
        for t in range(381, len(T)):                                # the spread: its own squared misses, the newest counting most
            z = (r[t - 1] - np.nan_to_num(p[t - 1])) ** 2
            v2 = np.where(np.isfinite(z), np.where(np.isfinite(v2), .94 * v2 + .06 * z, z), v2)
            s2[t] = v2
        ok = np.isfinite(r) & np.isfinite(p) & (s2 > 1e-8) & (year >= 2016)[:, None]
        stats[m] = {k: summary(r, p, np.sqrt(s2), gap, ok & g[None], year) for k, g in (("stocks", ~etf & ~both), ("funds", etf), ("both", both)) if g.any()}
        for k, q in stats[m].items():
            print(m, k, {a_: b_ for a_, b_ in q.items() if a_ != "years"}, "\n   right by year", [y["right"] for y in q["years"]], "\n   inside by year", [y["inside"] for y in q["years"]])
    try:                                                            # the rule for US prices outside trading hours stays: it comes from scripts/research/extended.py
        stats["US"]["ext"] = json.loads(a.out.read_text())["markets"]["US"]["ext"]
    except (OSError, KeyError, ValueError):
        pass
    a.out.write_text(json.dumps({"made": dt.date.today().isoformat(), "from": 2016, "markets": stats}, separators=(",", ":")))


if __name__ == "__main__":
    main()
