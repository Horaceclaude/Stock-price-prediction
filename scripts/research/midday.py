"""Does the quick-trade score still work when it is worked out during the trading day? (Not the website: research behind it.)

scripts/live_grades.js works the score out again every 5 minutes while a market trades: the day so far counts as today's bar.
This script does the same with about three years of hourly prices of every stock and fund on the site. At every hour mark the
whole score is worked out from the day so far, with averages and chances measured only on the years before (unseen years);
a stock with enough points for a Buy (65; 70 until December 31, 2026) is bought at that hour's price and sold as the site says:
at the close of the first day that closes above its 5-day average (the day of the purchase counts), at the latest at the close
of the 5th day, or at the emergency stop. In the US at most 6 names are Buys at a time, as on the website: those with enough
points that rose most over 12 months; a name keeps its place until the close while it has enough points, free places go to the
strongest of the others, and the day begins with the list of the last close. Funds and the year's losers in its last days are left out, because they are no Buys. It writes scripts/quick_midday.json, which the website's method text shows:

  close     the usual way, for comparison: a Buy at the close, bought at the next opening
  first     bought at the first hour mark of the day at which the score is high enough (one trade per stock and day);
            kept: how many of these were still high enough at the close
  marks     every hour mark on its own: Buys, their result, how many were still a Buy at the close, how often the label is
            the same as at the close, and the average difference in points

Every result: n trades on that many days, net after costs, against the average stock of the day (extra) and against equally
jumpy ones (alike), each with its t value from daily averages, and the share of gains.

    python scripts/research/midday.py fetch US|HK --site DIR --hourly DIR        (on GitHub: one paced request per security to
                                                                                  Yahoo's public chart endpoint, hourly bars)
    python scripts/research/midday.py test US|HK --data DIR --hourly DIR [--out scripts/quick_midday.json]

--data is the folder of quick_stats.py. Limits: hourly prices reach back about 730 days, so there are only two complete year
ends; the first hour of trading is not tested; days on which the last hour's price is more than 3% away from the official
close are left out; only securities listed today are in the data."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
np.seterr(all="ignore")
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{}"
ZONE = {"US": "America/New_York", "HK": "Asia/Hong_Kong"}
START = [570, 630, 690, 750, 810, 870, 930]                               # hour bars begin at these minutes of the day
MARKS = {"US": [630, 690, 750, 810, 870, 930, 960], "HK": [630, 690, 720, 810, 870, 930, 960]}     # and are complete at these
DAYS = 5


def fetch(m: str, site: Path, out: Path) -> None:
    from engine.data.http import Http
    rows = [r for r in json.loads((site / "index.json").read_text()) if r["m"] == m]
    http, ids, start, T, C, V, missed = Http(cache_dir=Path("hourly_cache")), [], [0], [], [], [], []
    rel = {k: [] for k in ("open", "high", "low")}
    for r in rows:
        try:
            x = http.get_json(CHART.format(r.get("y") or r["s"].replace(".", "-")), {"interval": "60m", "range": "730d", "includePrePost": "false"}, cache=False, timeout=60, retries=2)["chart"]["result"][0]
            q, t = x["indicators"]["quote"][0], np.array([s or 0 for s in x["timestamp"]], np.int64)
            a = {k: np.array([np.nan if s is None else s for s in q[k]], float) for k in ("open", "high", "low", "close", "volume")}
        except (KeyError, IndexError, TypeError):
            missed.append(r["id"])
            continue
        ok = np.isfinite(a["close"]) & (a["close"] > 0) & (t > 0)
        c = a["close"][ok]
        ids.append(r["id"])
        T.append(t[ok].astype(np.int32))
        C.append(c.astype(np.float32))
        V.append(np.nan_to_num(a["volume"][ok]).astype(np.float32))
        for k in rel:                                                     # in hundredths of a percent of the bar's close
            rel[k].append(np.clip(np.round(np.nan_to_num((a[k][ok] / c - 1) * 1e4)), -32000, 32000).astype(np.int16))
        start.append(start[-1] + int(ok.sum()))
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / f"{m}_hourly.npz", ids=np.array(ids), start=np.array(start, np.int64), t=np.concatenate(T), c=np.concatenate(C), v=np.concatenate(V), **{k: np.concatenate(x) for k, x in rel.items()})
    print(f"{m}: {len(ids)} securities, {start[-1]} hours, missed {missed}")


def hour_bars(m: str, folder: Path, T, ids):
    """hourly bars placed on the daily grid: {o, h, l, c, v} of shape (marks, days, securities), the first day, and the columns"""
    z = np.load(folder / f"{m}_hourly.npz")
    t = z["t"].astype(np.int64)
    ud, inv = np.unique(t // 86400, return_inverse=True)
    off = np.array([int(dt.datetime.fromtimestamp(int(d) * 86400 + 54000, dt.timezone.utc).astimezone(ZoneInfo(ZONE[m])).utcoffset().total_seconds()) for d in ud])
    loc = t + off[inv]
    day, hour = loc // 86400, np.clip(np.searchsorted(START, (loc % 86400) // 60, "right") - 1, 0, len(START) - 1)
    i0, pos, hid = int(np.searchsorted(T, day.min())), {i: k for k, i in enumerate(ids)}, [str(i) for i in z["ids"]]
    use = [k for k, i in enumerate(hid) if i in pos]
    c = z["c"].astype(np.float64)
    o, h, lo = (c * (1 + z[k] / 1e4) for k in ("open", "high", "low"))
    h, lo = np.maximum(h, np.maximum(o, c)), np.minimum(lo, np.minimum(o, c))
    shape, col = (len(START), len(T) - i0, len(use)), np.full(len(hid), -1)
    col[use] = np.arange(len(use))
    who = col[np.repeat(np.arange(len(hid)), np.diff(z["start"]))]
    r = np.minimum(np.searchsorted(T, day), len(T) - 1)
    ok = (who >= 0) & (T[r] == day) & (r >= i0)
    w = np.ravel_multi_index((hour[ok], r[ok] - i0, who[ok]), shape)
    new = np.r_[True, w[1:] != w[:-1]]                                    # a security's bars are in time order: the first one of each hour
    at, n = np.flatnonzero(new), len(w)
    end = np.r_[at[1:], n] - 1
    B = {k: np.full(int(np.prod(shape)), np.nan, np.float32) for k in "ohlcv"}
    for k, x in (("o", o[ok][at]), ("c", c[ok][end]), ("h", np.maximum.reduceat(h[ok], at)), ("l", np.minimum.reduceat(lo[ok], at)), ("v", np.add.reduceat(z["v"][ok].astype(float), at))):
        B[k][w[at]] = x
    B = {k: x.reshape(shape) for k, x in B.items()}
    return B, i0, np.array([pos[hid[k]] for k in use])


class Replay:
    """the score at every hour mark, exactly as scripts/live_grades.js works it out, and what buying then would have brought"""

    def __init__(self, m: str, data: Path, hourly: Path):
        import quick_stats as Q
        self.Q, self.m = Q, m
        Z = self.Z = Q.prepare(data, m)
        D = self.D = Z.D
        self.B, i0, cols = hour_bars(m, hourly, D["T"], [str(i) for i in D["ids"]])
        nd, J = self.B["c"].shape[1:]
        self.nd, self.J, self.i0, self.cols, W = nd, J, i0, cols, slice(i0, i0 + self.B["c"].shape[1])
        self.W = W
        c, h, low, self.o = (D[k][:, cols] for k in "chlo")
        self.c, self.h, self.l = c, h, low
        v = Q.read_prices(data, m)[6][:, cols]
        v[~np.isfinite(c)] = np.nan
        before = self.before = lambda x: Q.lag(x.astype(np.float32), 1)[W]                          # known at the close of the day before
        self.okd = np.abs(self.B["c"][-1] / c[W] - 1) <= .03
        d = np.vstack([np.full((1, J), np.nan, np.float32), np.diff(c, axis=0)])
        self.U = {n: tuple(before(Q.wilder(np.where(np.isfinite(d), np.clip(q * d, 0, None), np.nan), n)) for q in (1, -1)) for n in (2, 14)}
        self.A1, self.c1 = before(D["A"][:, cols]), before(c)
        self.M = {n: before(Q.mean(c, n - 1)) for n in (20, 50, 200)}
        self.lows = {n: before(Q.sofar(low, n - 1, np.min)) for n in (10, 20, 60, 250)}
        self.hi250, self.hi50, self.v50 = before(Q.sofar(h, 249, np.max)), before(Q.sofar(h, 50, np.max)), before(Q.mean_known(v, 50, 40))
        width = Q.sofar(c, 20, np.std) / Q.mean(c, 20)
        self.quiet = np.nan_to_num(before((width <= Q.sofar(width, 120, np.min) * 1.25).astype(np.float32))) > 0
        self.past = {n: Q.lag(c, n)[W] for n in (5, 20, 250)}
        self.tv, self.rank = before(D["tv"][:, cols]), before(D["rank"][:, cols])
        idx = D["idx"]["SPY" if m == "US" else "2800.HK"]
        kd, ip = np.searchsorted(np.array(idx["t"]), D["T"][W]), np.array(idx["p"], float)
        self.index5 = np.where(kd >= 5, ip[np.maximum(kd - 5, 0)], np.nan)
        self.fund = [str(x) for x in np.array(D["ids"])[cols]].index("US:SPY" if m == "US" else "HK:2800")
        days = len(D["T"])
        self.base = {k: x[W][:, cols] if isinstance(x, np.ndarray) and x.ndim == 2 else x[W] if isinstance(x, np.ndarray) and x.ndim == 1 and len(x) == days else x for k, x in D.items()}
        self.base["ids"] = np.array(D["ids"])[cols]
        self.cost = Z.cost[:, cols]
        self.measured = {int(y): Z.measured(int(y) - 1) for y in np.unique(D["yr"][W])}             # only what the years before showed

    def signals(self, k: int) -> dict:
        """the day so far at mark k as one bar, and every signal with it"""
        Q, B, U, M = self.Q, self.B, self.U, self.M
        H, low, V = np.fmax.reduce(B["h"][:k + 1], 0), np.fmin.reduce(B["l"][:k + 1], 0), np.nansum(B["v"][:k + 1], 0)
        C = np.full((self.nd, self.J), np.nan, np.float32)
        for q in range(k + 1):
            C = np.where(np.isfinite(B["c"][q]), B["c"][q], C)
        C = np.where(self.okd, C, np.nan).astype(np.float32)
        H, low, P, move = np.fmax(H, C), np.fmin(low, C), dict(self.base), C - self.c1
        A = (13 * self.A1 + np.fmax(H - low, np.fmax(np.abs(H - self.c1), np.abs(low - self.c1)))) / 14

        def rsi(n):
            up, dn = ((U[n][i] * (n - 1) + np.clip(s * move, 0, None)) / n for i, s in ((0, 1), (1, -1)))
            return np.where(dn > 0, 100 - 100 / (1 + up / dn), 100.)
        sma = {n: ((n - 1) * M[n] + C) / n for n in M}
        gap = np.stack([(C - np.fmin(low, self.lows[n])) / A for n in self.lows])
        P.update(o=B["o"][0], h=H, l=low, c=C, A=A, n=A / C, rsi=rsi(14), rsi2=rsi(2), near=np.where(np.isfinite(gap).any(0), np.where(gap >= .25, gap, np.inf).min(0), np.nan),
                 r5=C / self.past[5] - 1, r20=C / self.past[20] - 1, r250=C / self.past[250] - 1, d20=C / sma[20] - 1, a200=C > sma[200], o200=sma[50] > sma[200], vr=V / self.v50, tv=self.tv, rank=self.rank)
        P["trend"] = P["a200"] & P["o200"]
        good = np.isfinite(C) & np.isfinite(A) & np.isfinite(P["rsi"]) & np.isfinite(sma[50]) & (P["n"] <= .10) & (P["n"] >= .001)
        P["S"], P["E"] = self.base["S"] & good, self.base["E"] & good
        P["brk"] = (C >= self.hi50) & self.quiet & (P["vr"] >= Q.MOMENT["break"][2])
        P["good"] = P["res"] & (P["r5"] >= .05) & ~P["bad"]
        P["dip"], P["f_dip"] = (P["trend"] & (P["rsi2"] < 5) & (P["rs"] >= x) for x in (.7, .5))
        P["hot"] = ((P["r5"] >= .08) | (Q.rsi_up(P) > 75)) & ~P["good"] & ~P["brk"]
        P["high"] = (C >= .97 * np.fmax(H, self.hi250)) & P["trend"] & ~P["brk"]
        P["mk"] = np.where(np.isfinite(C[:, self.fund]), C[:, self.fund] / self.index5 - 1, self.base["mk"])
        P["T"] = self.D["T"][self.W]
        return P

    def score(self, P: dict):
        """(score, is it one of the year's losers in the last days of the year)"""
        Q, nd = self.Q, self.nd
        ob, st, F, out = Q.situations(P), Q.market_state(P), None, np.full((nd, self.J), np.nan)
        F = Q.signs(P, ob)
        for y, Mx in self.measured.items():
            w = P["yr"] == y
            d, f, s = {k: x[w] if isinstance(x, np.ndarray) and x.ndim and len(x) == nd else x for k, x in P.items()}, {k: x[w] for k, x in F.items()}, st[w]
            ev, usual = (Q.expected(d, f, q, Mx.base, Mx.eff, Mx.gap[1]) for q in (s, np.zeros_like(s)))
            sc, _ = Q.score(d, ob[w], Mx.tab, *ev, self.cost, (*usual, s == Q.STATES.index("yearend")))
            out[w] = np.where(d["S"] | d["E"], sc, np.nan)
        return np.floor(out + .5), Q.is_loser(P) if "loser" in F else np.zeros((nd, self.J), bool)

    def trade(self, P: dict, k: int):
        """buy at mark k's price and sell by the rule of a Buy (quick_exit of quick_stats.py, with the rest of the first day hour by hour)"""
        B, E, Q, W = self.B, P["c"], self.Q, self.W
        stop, m5 = E - Q.EXIT_STOP * P["A"], Q.mean(self.c, 5)
        R, on = np.full(E.shape, np.nan, np.float32), np.isfinite(E) & np.isfinite(P["A"])

        def sell(w, px):
            nonlocal on
            w = on & w
            R[w] = px[w] / E[w] - 1
            on = on & ~w
        for q in range(k + 1, len(START)):
            sell(B["o"][q] <= stop, B["o"][q])                                             # a gap fills at the open
            sell(B["l"][q] <= stop, stop)
        for i in range(DAYS):                                                               # day 0 is the day of the purchase
            op, lo, cl, avg = (Q.lead(x, i)[W] if i else x[W] for x in (self.o, self.l, self.c, m5))
            if i:
                sell(op <= stop, op)
                sell(lo <= stop, stop)
            sell(np.isfinite(cl) & ((cl > avg) | (i == DAYS - 1)), cl)
        return np.clip(R, -.6, .6)


def result(Q, N, X, J, w) -> dict:
    w = w & np.isfinite(N)
    n = int(w.sum())
    if not n:
        return {"n": 0}
    t = [Q.tstat(q, w & np.isfinite(q))[1] for q in (N, X, J)]
    r = lambda x, d=5: None if x is None or not np.isfinite(x) else round(float(x), d)     # noqa: E731
    return {"n": n, "days": int(w.any(1).sum()), "net": r(N[w].mean()), "t": r(t[0], 2), "extra": r(np.nanmean(X[w])), "extra_t": r(t[1], 2), "alike": r(np.nanmean(J[w])), "alike_t": r(t[2], 2), "gain": r((N[w] > 0).mean(), 3)}


def test(m: str, data: Path, hourly: Path) -> dict:
    t0 = time.time()
    G = Replay(m, data, hourly)
    Q, D, W, cols, cost, yr = G.Q, G.D, G.W, G.cols, G.cost, G.D["yr"][G.W]
    print(f"{m}: ready in {time.time() - t0:.0f}s", flush=True)
    # the closing score of the same days: final daily bars, bought at the next opening
    sc = np.full(D["c"].shape, np.nan)
    for y, Mx in G.measured.items():
        w = D["yr"] == y
        sc[w] = np.where((D["S"] | D["E"])[w], G.Z.scored(Mx, w)[0], np.nan)
    close, S = np.floor(sc[W][:, cols] + .5), D["S"][W][:, cols]
    label = lambda s: (s >= Q.BUY) * 2 + ((s >= Q.WATCH) & (s < Q.BUY))     # noqa: E731
    few, rs = m == "US", G.base["rs"]
    full = (np.floor(sc + .5) >= Q.BUY) & D["S"] & ~(Q.is_loser(D) if few else np.zeros(D["c"].shape, bool))
    cb = (Q.strongest(D["rs"], full) if few else full)
    now, cb = Q.lag(cb.astype(np.float32), 1)[W][:, cols] > 0, cb[W][:, cols]

    def on_list(now, ok):
        """the Buys of this hour: those of the hour before that still have the points, and the strongest of the others on the free places"""
        keep = now & ok
        out = keep.copy()
        for k in range(1, Q.PICKS + 1):
            out |= Q.strongest(rs, ok & ~keep, k) & (keep.sum(1) + k <= Q.PICKS)[:, None]
        return out

    marks, first = [], np.full(close.shape, -1)
    N, X, J = (np.full(close.shape, np.nan) for _ in range(3))
    atr = None
    for k, name in enumerate(MARKS[m]):
        P = G.signals(k)
        s, lo = G.score(P)
        R = G.trade(P, k)
        x, j = Q.against(R, P["S"], P["n"])
        buy, both, atr = (s >= Q.BUY) & P["S"] & ~lo, np.isfinite(s) & np.isfinite(close), P["n"]
        if few:
            buy = now = on_list(now, buy)
        marks.append({"mark": f"{name // 60:02d}:{name % 60:02d}", **result(Q, R - cost, x, j, buy), "kept": round(float((close[buy & np.isfinite(close)] >= Q.BUY).mean()), 3),
                      "same_label": round(float((label(s) == label(close))[both].mean()), 4), "gap": round(float(np.abs(s - close)[both].mean()), 2)})
        if k < len(START) - 1:                                             # the last mark is the close itself
            w = (first < 0) & buy
            first[w] = k
            N[w], X[w], J[w] = (R - cost)[w], x[w], j[w]
        print(f"  {marks[-1]}", flush=True)
    b, Rc = first >= 0, Q.quick_exit(D)[W][:, cols]
    Xc, Jc = Q.against(Rc, S, atr)
    iso = lambda d: (dt.date(1970, 1, 1) + dt.timedelta(int(d))).isoformat()     # noqa: E731
    return {"first_day": iso(D["T"][W][0]), "last_day": iso(D["T"][W][-1]), "days": G.nd, "securities": G.J,
            "line": Q.BUY, "close": result(Q, Rc - cost, Xc, Jc, cb),
            "first": {**result(Q, N, X, J, b), "kept": round(float((close[b & np.isfinite(close)] >= Q.BUY).mean()), 3), "missed": int((cb & ~b).sum()),
                      "by_year": {str(int(y)): result(Q, N, X, J, b & (yr == y)[:, None]) for y in np.unique(yr)}},
            "marks": marks}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["fetch", "test"])
    ap.add_argument("market", choices=["US", "HK"])
    ap.add_argument("--site", type=Path)
    ap.add_argument("--data", type=Path)
    ap.add_argument("--hourly", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "scripts" / "quick_midday.json")
    a = ap.parse_args()
    if a.what == "fetch":
        return fetch(a.market, a.site, a.hourly)
    res = test(a.market, a.data, a.hourly)
    old = json.loads(a.out.read_text()) if a.out.exists() else {}
    a.out.write_text(json.dumps({"made": dt.date.today().isoformat(), "markets": {**old.get("markets", {}), a.market: res}}, separators=(",", ":")))


if __name__ == "__main__":
    main()
