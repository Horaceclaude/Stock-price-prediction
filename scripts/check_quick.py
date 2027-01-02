"""Every number of the quick-trade scores, worked out a second time by a program of its own, and compared.

scripts/quick_grades.js (with site/quickgrade.js) writes quick_grades.json; this file starts again from the daily prices, the company facts,
the official filings and the measured averages (quick_stats.json), shares no code with it, and uses other methods where there are some
(the normal distribution from the error function, the chances by halving an interval, sums with exact rounding). It runs in every build of the
website, right after the scores (scripts/score_and_news.sh). For each security it compares: the chart facts, the plan (price, stop, targets),
the points of all five parts, the average result step by step, the chances, how fast it rises and drops and the chances of a sudden move,
what limits the score, the score, the label, its place in the market, and which names are the (at most six) Buys of the day. It also looks at the prices themselves: a last day that is missing, a jump that looks like a split nobody noted, a high below the low.

A security with a wrong number loses its row: the pages then say that it has no score, which is better than a wrong one. When more than 2% of
a market's securities are wrong, it isn't a single bad file but the program: then this market gets no scores at all, and the owner's alarm says
so (scripts/live_keeper.py). What was found is written to quick_check.json and stands above the list of quick trades.

While a market trades, the live job calls it after every update, before anything is saved: a name with a wrong number then shows the score of the
last close, and with more than 2% of them the last good scores stay (exit 3).

    python scripts/check_quick.py build/data [--only-look]                 the scores of the closing prices
    python scripts/check_quick.py build/data live US [--only-look]         those of this moment (folder and market of the live job)"""
from __future__ import annotations

import bisect
import json
import math
import multiprocessing
import os
import re
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DAY0 = date(1970, 1, 1)
FUND = {"US": "US:SPY", "HK": "HK:2800"}
ZONE = {"US": "America/New_York", "HK": "Asia/Hong_Kong"}
OTHER = 0.005                           # a closing price may be this far from the second source's
PICKS = 6                               # a market has at most this many Buys a day: the strongest over 12 months of those with enough points
MOST_WRONG = 0.02                       # above this share of a market the program itself is wrong
HK_STEPS = [(0.25, .001), (0.5, .005), (10, .005), (20, .01), (50, .02), (100, .05), (200, .1), (500, .2), (1000, .5), (2000, 1), (5000, 2), (1e99, 5)]
HK_FUND_STEPS = [(1, .001), (5, .002), (10, .005), (20, .01), (100, .02), (200, .05), (500, .1), (1000, .2), (2000, .5), (1e99, 1)]
SERIOUS = {"bankrupt", "restate", "delist", "default", "impair", "cyber", "late", "legal"}
NEW_SHARES = {"dilute", "offer"}
COSTS = [0, .0005, .001, .002, .003, .004, .006, .01, .015, .02, .03]


def num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def held(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return min(hi, max(lo, x))


def day(s) -> int | None:
    try:
        return (date.fromisoformat(str(s)[:10]) - DAY0).days
    except ValueError:
        return None


def text(t: int) -> str:
    return (DAY0 + timedelta(days=int(t))).isoformat()


# ---------------------------------------------------------------------------------------------------------------- the exchanges' days
class Days:
    """Trading days, from the exchanges' own lists in site/calendar.js."""

    def __init__(self) -> None:
        src = (ROOT / "site" / "calendar.js").read_text(encoding="utf-8")

        def lists(name):
            block = re.search(rf"const {name} = \{{(.*?)\}};", src, re.S)[1]
            return {m: frozenset(re.findall(r"\d{4}-\d\d-\d\d", x)) for m, x in re.findall(r"(HK|US): days\((.*?)\)", block, re.S)}
        self.off, self.half = lists("HOLIDAYS"), lists("HALF")

    def open(self, t: int, m: str) -> bool:
        d = DAY0 + timedelta(days=int(t))
        return d.weekday() < 5 and d.isoformat() not in self.off[m] and (d.month, d.day) not in ((12, 25), (1, 1))

    def after(self, t: int, k: int, m: str) -> int:
        while k:
            t += 1
            k -= self.open(t, m)
        return t

    def between(self, a: int, b: int, m: str) -> int:
        return sum(self.open(t, m) for t in range(a + 1, b + 1))

    def left(self, t: int, m: str) -> int:
        return self.between(t, day(f"{text(t)[:4]}-12-31"), m)

    def close(self, d: str, m: str) -> str:
        return ("12:00" if m == "HK" else "13:00") if d in self.half[m] else "16:00"


# ---------------------------------------------------------------------------------------------------------------- the chart facts
def lowered(P: dict, extra=()) -> dict:
    """The prices with dividends taken off the days before (as a share of the last price before the ex-dividend day)."""
    d, t = P["d"], P["d"]["t"]
    paid = [tuple(x[:2]) for x in P.get("div") or []]
    for q in extra:
        x = day(q.get("x"))
        if x is not None and x <= t[-1] and num(q.get("a")) and q["a"] > 0 and not any(abs(p[0] - x) <= 5 for p in paid):
            paid.append((x, q["a"]))
    cut = {}
    for x, amount in paid:
        i = next((i for i, u in enumerate(t) if u >= x), None)
        if i and amount and amount > 0 and num(d["c"][i - 1]) and d["c"][i - 1] > 0 and amount / d["c"][i - 1] <= 0.5:
            cut[i] = cut.get(i, 1.0) * (1 - amount / d["c"][i - 1])
    f, out = 1.0, [1.0] * len(t)
    for i in range(len(t) - 1, -1, -1):
        out[i] = f
        f *= cut.get(i, 1.0)
    low = lambda k: [v * g if num(v) else None for v, g in zip(d.get(k) or d["c"], out)]
    return {"t": t, "h": low("h"), "l": low("l"), "c": low("c"), "v": d.get("v") or [None] * len(t), "raw": d["c"], "paid": paid}


def wilder(xs: list[float], n: int) -> float:
    a = math.fsum(xs[:n]) / n
    for x in xs[n:]:
        a += (x - a) / n
    return a


def rsi(c: list[float], n: int) -> float | None:
    steps = [b - a for a, b in zip(c, c[1:])]
    if len(steps) < n:
        return None
    up, down = wilder([max(s, 0) for s in steps], n), wilder([max(-s, 0) for s in steps], n)
    return None if up + down == 0 else 100 * up / (up + down)


def facts(A: dict, partial: bool = False) -> dict | None:
    c, h, lo, v, n = A["c"], A["h"], A["l"], A["v"], len(A["c"])
    if n < 60:
        return None
    now = c[-1]
    ranges = [h[0] - lo[0]] + [max(h[i], c[i - 1]) - min(lo[i], c[i - 1]) for i in range(1, n)]
    atr = wilder(ranges, 14)
    mean = lambda w: math.fsum(c[-w:]) / w if n >= w else None
    ret = lambda w: now / c[-1 - w] - 1 if n > w and c[-1 - w] > 0 else None
    x = {"close": now, "atr": atr, "atrp": atr / now if now else 0, "rsi": rsi(c, 14), "rsi2": rsi(c, 2), "n": n, "day": A["t"][-1]}
    x.update({f"r{w}": ret(w) for w in (1, 5, 20, 250)})
    for w in (20, 50, 200):
        x[f"s{w}"] = mean(w)
        x[f"d{w}"] = now / x[f"s{w}"] - 1 if x[f"s{w}"] else None
    best = None
    for w in (10, 20, 60, 250):
        if n >= w and atr > 0:
            p = min(lo[-w:])
            gap = (now - p) / atr
            if gap >= 0.25 and (best is None or gap < best[1] - 1e-12):
                best = (p, gap, w)
    x["support"] = best
    x["high"] = max(h[-250:])
    x["dd"] = now / x["high"] - 1
    end = n - 1 if partial else n                                   # a day that is still trading has no full volume yet
    money = [a * b for a, b in zip(A["raw"][end - 20:end], v[end - 20:end]) if num(a) and num(b)]
    x["turnover"] = statistics.median(money) if money else None
    k = n - 2 if partial else n - 1                                 # who lost 20% in a year is settled at the last full close
    x["year"] = c[k] / c[k - 250] - 1 if k >= 250 else None
    x["mom"] = c[-22] / c[-253] - 1 if n > 252 else None
    x["above200"] = x["s200"] is not None and now > x["s200"]
    x["trend50"] = x["s50"] is not None and x["s200"] is not None and x["s50"] > x["s200"]
    x["closes"] = c[-5:]
    # its changes from close to close (none beyond 60%: a split or a wrong price), and how much it moves at the last full close; while today still trades, with today as well
    jumps = [(A["t"][i], c[i] / c[i - 1] - 1) for i in range(max(1, n - 251), n) if c[i] and c[i - 1] and abs(c[i] / c[i - 1] - 1) <= 0.6]
    x["jumps"], x["pace"], x["drops20"], x["days_known"] = jumps, [], 0, A["t"][-251:]
    for end in ((n - 1, n) if partial else (n,)):
        since = lambda w: [abs(s) for d, s in jumps if A["t"][max(0, end - w)] <= d <= A["t"][end - 1]]
        x["pace"].append(([statistics.fmean(since(w)) for w in (5, 20, 60, 250)] if len(since(250)) >= 200 and len(since(60)) >= 55 and since(5) else None, wilder(ranges[:end], 14) / c[end - 1]))
        x["drops20"] = max(x["drops20"], sum(s <= -0.03 for d, s in jumps if A["t"][max(0, end - 20)] <= d <= A["t"][end - 1]))
    x["top"] = n >= 250 and now >= 0.97 * x["high"]
    # the breakout: above the highs of 50 days, on 1.5 times their volume, out of a quiet spell
    before = [q for q in v[-51:-1] if num(q)]
    x["vr"] = v[-1] / (math.fsum(before) / len(before)) if n > 50 and num(v[-1]) and len(before) >= 40 and sum(before) > 0 else None
    x["brk"] = False
    if n >= 140 and x["vr"] is not None and x["vr"] >= 1.5 and now >= max(h[-51:-1]):
        width = lambda end: statistics.pstdev(c[end - 20:end]) / statistics.fmean(c[end - 20:end])        # the 20 closes before place `end`
        x["brk"] = width(n - 1) <= 1.25 * min(width(e) for e in range(n - 120, n))
    return x


def slope(A: dict, B: dict) -> float | None:
    """How much a fund moves with its market's index: least squares over 250 days, held between 0 and 1."""
    at, xs, ys = dict(zip(B["t"], B["c"])), [], []
    for i in range(max(1, len(A["t"]) - 250), len(A["t"])):
        a, b = at.get(A["t"][i - 1]), at.get(A["t"][i])
        if a and b and A["c"][i - 1] > 0:
            ys.append(math.log(A["c"][i] / A["c"][i - 1]))
            xs.append(math.log(b / a))
    if len(xs) < 60 or statistics.pvariance(xs) == 0:
        return None
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    return held(math.fsum((a - mx) * (b - my) for a, b in zip(xs, ys)) / math.fsum((a - mx) ** 2 for a in xs))


# ---------------------------------------------------------------------------------------------------------------- the steps of a price
def step(r: dict, price: float) -> float:
    """The exchange's own step at this price: an order at any other price is refused."""
    if r["market"] == "US":
        return 0.01 if price >= 1 else 0.0001
    return next(s for top, s in (HK_FUND_STEPS if r.get("is_etf") else HK_STEPS) if price < top)


def on_step(r: dict, x: float, up: bool = False) -> float:
    s = step(r, x)
    k = math.ceil(x / s - 1e-9) if up else math.floor(x / s + 1e-9)
    return round(k * s, 6)


def plan(r: dict, x: dict, off: float, said: float | None = None) -> dict:
    last, own = r["price"], r.get("price_step")
    s = min(own, step(r, last)) if num(own) and own > 0 and not (r["market"] == "US" and last >= 1) else step(r, last)      # finer closes were seen in the last 40 days
    k = last / s
    if abs(k % 1 - 0.5) < 1e-4 and num(said):                       # exactly between two steps (39.785): both are right, and the row says which one it took
        k = min((math.floor(k), math.ceil(k)), key=lambda q: abs(q * s - said))
    last = round(round(k) * s, 6)
    e = last - off if 0 < off < last / 2 else last
    s, a, sup = step(r, e), x["atr"], x["support"]
    ks = held(sup[1] + 0.25 if sup and sup[1] <= 1.75 else 1.5, 1, 2)
    stop = min(on_step(r, e - ks * a), on_step(r, e - s))
    t1 = max(on_step(r, e + a), on_step(r, e + s, True))
    t2 = max(on_step(r, e + 2 * a), on_step(r, t1 + s, True))
    return {"c": last, "e": e, "s": stop, "t1": t1, "t": t2, "ks": ks, "rr": (t2 - e) / (e - stop)}


# ---------------------------------------------------------------------------------------------------------------- the filings
def filings(rows, t: list[int], results, m: str, D: Days) -> dict:
    """What the official papers of the last five trading days say. A paper after the close belongs to the next day."""
    now, five = t[-1], t[max(0, len(t) - 6)]
    out = {"results": False, "bad": False, "shares": False, "pending": False, "takeover": False}
    for q in rows or []:
        d = day(q.get("d"))
        if d is None:
            continue
        seen, k = d + (str(q.get("t") or "") >= D.close(text(d), m)), q.get("k")
        if k == "takeover":
            out["takeover"] = True
        if seen <= five:
            continue
        if k == "results":
            out["pending" if seen > now or q.get("after") else "results"] = True
        elif k in SERIOUS:
            out["bad"] = True
        elif k in NEW_SHARES:
            out["shares"] = True
    if not out["results"]:
        out["results"] = any(five < d <= now for d in results or [])
    return out


def month_end(y: int, m: int) -> int:
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return (date(y + (m == 12), m % 12 + 1, 1) - DAY0).days - 1


def legal(r: dict, last: int, reported: int | None) -> bool:
    """Does the law ask for results within the next 7 days that nobody has seen yet?"""
    y = day(r.get("fiscal_year_end"))
    if r.get("is_etf") or y is None or reported is None:
        return False
    end = DAY0 + timedelta(days=y)
    first = end.year * 12 + end.month - 1 - (end.day <= 15)
    for k in range(1, 9):
        if r["market"] == "HK" and k % 2:
            continue
        wait = (60 if k % 4 == 0 else 40) if r["market"] == "US" else (90 if k % 4 == 0 else 61)
        mm = first + 3 * k
        closes = month_end(mm // 12, mm % 12 + 1)
        if last < closes + wait <= last + 7:
            return reported <= closes
    return False


# ---------------------------------------------------------------------------------------------------------------- the average and the chances
def tilted(rows, size: float, want: float) -> list[float]:
    """The weights of the result bands whose average is the wanted one: exponential weights, the strength found by halving."""
    def weights(th):
        z = [th * b[1] * size + (math.log(b[0]) if b[0] > 0 else -1e300) for b in rows]
        top = max(z)
        w = [math.exp(q - top) if q > -1e299 else 0.0 for q in z]
        s = math.fsum(w)
        return [q / s for q in w]
    mean = lambda w: math.fsum(a * b[1] * size for a, b in zip(w, rows))
    lo, hi = -1.0, 1.0
    while mean(weights(lo)) > want and lo > -1e7:
        lo *= 2
    while mean(weights(hi)) < want and hi < 1e7:
        hi *= 2
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if mean(weights(mid)) < want else (lo, mid)
    return weights((lo + hi) / 2)


def line(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])
    return ys[-1]


def chances(S: dict, T: dict, ks: float, size: float, want: float) -> dict:
    size = held(size, 1e-3, 1)
    near = [s for s in S["stops"] if s <= ks][-1:] or S["stops"][:1]
    a = min(near[0], S["stops"][-2])
    b = S["stops"][S["stops"].index(a) + 1]
    g = held((ks - a) / (b - a))
    o = dict.fromkeys(("p1", "pt", "ps", "pn"), 0.0)
    gain = [0.0] * len(COSTS)
    for s, share in ((a, 1 - g), (b, g)):
        if share <= 0:
            continue
        rows = T["h"][f"{s:.1f}"]
        for w, (_, y, first, second, stop) in zip(tilted(rows, size, want), rows):
            w *= share
            o["p1"] += w * first
            o["pt"] += w * second
            o["ps"] += w * stop
            o["pn"] += w * (1 - second - stop)
            floor = math.floor(y * 5 + 1e-9) / 5
            for i, c in enumerate(COSTS):
                gain[i] += w * (held((floor + 0.2 - c / size) * 5) if abs(y) < 3.4 else float(y * size > c))
    far = 0.08 / size
    o["gain"] = gain
    o["up"], o["dn"] = (0.0, 0.0) if far > S["grid"][-1] else (line(S["grid"], T["up"], far), line(S["grid"], T["dn"], far))
    return o


def market_moves(names: list[dict], days: list[int]) -> list[float] | None:
    """How much the average tradable stock moved a day, over the last 5, 20 and 250 full trading days (days with 20 stocks or more)."""
    by = {d: [] for d in days[-250:]}
    for x in names:
        for d, s in x["jumps"]:
            if d in by:
                by[d].append(abs(s))
    mean = [statistics.fmean(v) if len(v) >= 20 else None for v in by.values()]
    out = [[v for v in mean[-w:] if v is not None] for w in (5, 20, 250)]
    return [statistics.fmean(v) for v in out] if all(out) else None


def pace(B: dict, x: dict, market: list[float] | None, due: bool, fell: bool, W: dict | None = None) -> dict | None:
    """Expected for the next 5 trading days: the average rising and falling day, the chances of a sudden drop and a sudden rise (3% or more in a
    day). The speeds as a product of powers, the chances from the hyperbolic tangent; of two moments of a trading day the one with the higher chance of a drop."""
    out = []
    for own, size in x["pace"]:
        if not own or not market:
            continue
        ratio = [max(v, 1e-4) / 0.03 for v in (*own, size)]
        middle = math.log(math.prod(ratio)) / 5
        more = [max(v, 1e-4) / 0.03 for v in market]
        rest = lambda b: b[0] + b[6] * middle ** 2 + b[10] * due + b[11] * fell
        speed = lambda b: math.exp(rest(b)) * math.prod(v ** w for v, w in zip(ratio + more, b[1:6] + b[7:10]))
        chance = lambda b: (1 + math.tanh(math.log(speed(b)) / 2)) / 2
        # 5 days later: 3% or more higher, 3% or more lower. W: of stocks only, none for a fund
        week = {"week up": chance(W["b"]) * W["split"], "week down": chance(W["b"]) * (1 - W["split"])} if W else {"week up": None, "week down": None}
        out.append({**week, "up": speed(B["up"]), "down": speed(B["down"]), "drop": chance(B["drop"]), "rise": chance(B["rise"])})
    return max(out, key=lambda v: v["drop"]) if out else None


def average(M: dict, q: dict, state: str, calm: float) -> tuple[float, float]:
    """The average result before costs of this kind of moment, and its standard error."""
    b = (q["beta"] or 0) if q["fund"] else 1
    total, var = M["base"][state][0] * b, (M["base"][state][1] * b) ** 2 + M["gap_se"] ** 2
    if not q["fund"]:
        total += M["gap"]
        for name, weight in q["signs"].items():
            if weight > 0 and name in M["effects"]:
                e = M["effects"][name]
                total += weight * e[0] * q["atrp"]
                var += (weight * e[1] * q["atrp"]) ** 2
    return min(total + M["plan"], calm * q["atrp"]), math.sqrt(var)


# ---------------------------------------------------------------------------------------------------------------- one security
def points(x: dict, W: list) -> float:
    return W[0] * held((x - W[1]) / (W[2] - W[1])) if num(x) else 0.0


def two(x: float) -> float:
    return math.floor(100 * x + 0.5) / 100


def one(r: dict, x: dict, q: dict, M: dict, S: dict, D: Days, g: dict) -> dict:
    """q: { m, rs, beta, index (its change over 5 days), left, filings, checked, dividends, results }; g: the row to check, of which only the
    counted headlines and analysts' actions are taken (the word lists have tests of their own)."""
    m, fund = q["m"], bool(r.get("is_etf"))
    r5, r20 = x["r5"], x["r20"]
    state = "fall5" if q["index"] <= -0.05 else "fall3" if q["index"] <= -0.03 else "yearend" if q["left"] <= 9 else "normal"
    falling = state.startswith("fall")
    n, st = q["papers"], r.get("short_term") or {}
    low = (x["rsi"] is not None and x["rsi"] < 30) or (r5 <= -0.04 or r20 <= -0.10 if fund else r5 <= -0.05 or r20 <= -0.15)
    # results within the next five trading days?
    due, nxt, eq = False, day(st.get("next_results_date")), (g["nw"].get("eq") or {})
    if n["pending"]:
        due = True
    elif not fund and not n["results"]:
        reported = max([d for d in q["results"] if d <= x["day"]], default=None)
        early = day(st.get("next_notice_date"))
        due = any(d is not None and 1 <= D.between(x["day"], d, m) <= 5 for d in (nxt, early)) or legal(r, x["day"], reported) or "article" in q
    # the moment
    strong_up = x["above200"] and x["trend50"]
    rs, up_rsi = q["rs"], x["rsi"] if x["rsi"] is not None and r20 >= 0.02 else 0
    bad = not fund and (n["bad"] or n["shares"])
    good = not fund and n["results"] and r5 >= 0.05 and not bad
    brk = not fund and x["brk"]
    dip = strong_up and x["rsi2"] is not None and x["rsi2"] < 5 and rs is not None and rs >= (0.5 if fund else 0.7)
    loser = m == "US" and not fund and q["left"] <= 4 and (x["year"] if x["year"] is not None else x["r250"] or 0) <= -0.20
    ran = max(held((r5 - 0.05) / 0.10), held((up_rsi - 70) / 15))
    how_low = 10 * held(-r5 / 0.10) + 5 * held(-r20 / 0.20) + 5 * held(-(x["d20"] or 0) / 0.10) + (5 * held((50 - x["rsi"]) / 25) if x["rsi"] is not None else 0) \
        + (5 * held((3 - x["support"][1]) / 2) if x["support"] else 0)
    a = 20 * held((20 - x["rsi2"]) / 15) * held(((rs or 0) - 0.5) / 0.4) if strong_up and x["rsi2"] is not None else 0.0
    moment = 10 + max(a, how_low / 6) - (0 if brk or (good and m == "HK") else 10 * ran)
    if brk:
        moment = max(moment, 15 + 5 * held((x["vr"] - 1.5) / 1.5))
    if good and m == "HK":
        moment = max(moment, 28)
    if loser:
        moment = max(moment, 10 + 20 * (1 - ran))
    moment = held(moment, 0, 30)
    if fund:
        sit = "f_sell" if falling else "f_dip" if dip else "f_low" if low else "f_none"
    else:
        order = [(due, "due"), (falling, "sell10" if r5 <= -0.10 else "sell"), (low and n["results"], "results"), (low and bad, "newshares"), (good, "good"), (brk, "break"),
                 (dip, "dip"), (r5 <= -0.10, "own10"), (r5 <= -0.05, "own5"), (low, "slide"), (True, "none")]
        sit = next(name for yes, name in order if yes)
    # the average result
    rank = ((st.get("quick_score") or {}).get("score"))
    signs = {k: float(sit == k) for k in ("own5", "own10", "slide", "results", "sell10")}
    signs.update(newshares=float(bool(low and bad and sit != "due")), dip=float(dip), good=float(good), hot=float(not fund and (r5 >= 0.08 or up_rsi > 75) and not good and not brk),
                 high=float(not fund and x["top"] and strong_up and not brk), loser=(1 - ran) * loser, strong=float(rs is not None and rs >= 0.9), weak=float(rs is not None and rs <= 0.1),
                 rank_low=float(bool(low and num(rank) and rank < 50)), rank_high=float(num(rank) and rank > 90))
    signs["break"] = float(brk)
    how = {"fund": fund, "beta": q["beta"], "atrp": x["atrp"], "signs": signs}
    gross, se = average(M, how, state, S["calm"])
    usual = average(M, how, "normal", S["calm"]) if state == "yearend" else None
    # the next ex-dividend day
    first = x["day"] if q["today"] else D.after(x["day"], 1, m)       # who buys now, before the close, still gets tomorrow's dividend
    soon = [w for w in q["dividends"] if day(w.get("x")) is not None and x["day"] < day(w["x"]) <= first]
    off = math.fsum(w["a"] for w in soon if num(w.get("a")) and w["a"] > 0)
    # a rights issue, a split, a gift of shares: from that day on the price is on another scale
    change = next((w for w in sorted(q["changes"], key=lambda w: w["x"]) if day(w["x"]) <= D.after(x["day"], 5, m)
                   and (day(w["x"]) > x["day"] or (w.get("f") is None and w["k"] not in ("split", "merge")))), None)
    p = plan(r, x, off, (g["plan"].get("c") or g["plan"]["e"]))
    o = chances(S, M["situations"][sit], p["ks"], x["atrp"], gross)
    # costs, points and score
    spread, fee = st.get("spread"), st.get("fees_per_side")
    half = (spread if num(spread) else 0.001 if m == "HK" else 0.0005) / 2
    cost = 2 * (half + (fee if num(fee) else 0.0014 if m == "HK" else 0.00001))
    sure = lambda mean, err: 0.5 * math.erfc(-(mean - cost) / err / math.sqrt(2)) if err > 0 else float(mean > cost)
    conf = min(sure(gross, se), sure(*usual)) if usual else sure(gross, se)
    win, net = line(COSTS, o["gain"], cost), gross - cost
    usd = None if x["turnover"] is None else x["turnover"] / (7.8 if r.get("currency") == "HKD" else 1)
    known = fund or n["pending"] or n["results"] or bool(st.get("next_results_date")) or "article" in q
    strength = 14 * (rs or 0) + 3 * x["above200"] + 3 * x["trend50"]
    fast = pace(M["pace"]["b"]["fund" if fund else "stock"], x, q["moves"], due, q["index"] <= -0.03, None if fund else M.get("week"))
    safety = (12 * held((0.40 - fast["drop"]) / 0.35) if fast else 0) + 2 * bool(x["support"]) + 3 * (known and not due) + (3 * held(math.log(max(usd, 2e5) / 2e5) / math.log(25)) if usd else 0)
    odds = points(win, [10, .44, .56]) + points(net, [10, -.003, .004])
    flag = {"b": low and not fund and (n["bad"] or n["shares"]), "r": low and not fund and n["results"], "m": low and falling}
    z = lambda k: eq.get(k) or 0
    loud = 0.75 if eq.get("v") is None else held(0.5 + eq["v"] / 4, 0.5, 1)
    danger = bool(g.get("danger"))
    news = held(math.fsum(two(v) for v in (4 * (z("p") - z("n")) / (z("p") + z("n") + 2) * loud, 2 * (z("up") - z("down")) / (z("up") + z("down") + 1),
                                           (z("raised") - z("cut")) / (z("raised") + z("cut") + 1), z("k"), -1.0 * due, -4.0 * bool(flag["b"] or danger), -2.0 * bool(flag["r"]), 1.0 * flag["m"])) + 5, 0, 10)
    parts = {"moment": two(moment), "strength": two(strength), "odds": two(odds), "news": two(news), "safety": two(safety)}
    raw = math.floor(two(math.fsum(parts.values())) + 0.5)
    hard = ((r.get("stale_days") or 0) > 1 or not x["turnover"] or usd < 2e5 or x["atrp"] > 0.10 or not x["atrp"] >= 0.001 or bool((r.get("etf") or {}).get("leveraged_inverse"))
            or (n["takeover"] and x["atrp"] < 0.01) or change is not None)
    name = "yearend" if loser else "fund" if fund else "other"
    kind = (M.get("kinds") or {}).get(name) or {}
    mean = min(kind["now"]["gross"], kind["old"]["net"] + kind["old"]["cost"]) if kind.get("ok") else None         # what past Buys of this kind made before costs
    gate = (mean is None or mean <= cost or falling or due or not known or (low and not fund and n["results"]) or bad or (n["takeover"] and x["atrp"] >= 0.01) or (not fund and not q["checked"])
            or any(not (num(w.get("a")) and w["a"] > 0) for w in soon))
    risk = not fast or fast["drop"] > 0.40 or x["drops20"] >= 4                       # a sudden drop is too likely for a quick trade
    most = 49 if hard else 59 if risk or danger else 64 if gate else 100
    score = min(raw, most)
    return {"state": state, "sit": sit, "due": due, "low": low, "plan": p, "gross": gross, "se": se, "usual": usual, "o": o, "cost": cost, "net": net, "conf": conf, "win": win, "parts": parts, "lp": how_low, "fast": fast, "risk": risk,
            "raw": raw, "most": most, "score": score, "label": "Buy" if score >= 65 and mean is not None else "Watch" if score >= 60 else "Avoid", "usd": usd, "change": change and change["x"],
            "record": name, "buy": mean, "sell": None if fund or not ((M.get("kinds") or {}).get("other") or {}).get("ok") else selling(r, x, p)}


def selling(r: dict, x: dict, p: dict) -> dict:
    """How somebody who buys now sells: the emergency stop, and the prices above which a close is above its 5-day average (the last bar's day, the next day)."""
    e, c4 = p["e"], x["closes"]
    before = lambda k: math.fsum(c4[-5:-1] if k else c4[-4:]) / 4 if len(c4) == 5 else None
    s = step(r, e)
    return {"s": min(on_step(r, e - 3 * x["atr"]), on_step(r, e - s)), "today": before(1), "next": before(0) and before(0) * e / p["c"]}


# ---------------------------------------------------------------------------------------------------------------- the prices themselves
def odd_prices(P: dict, r: dict, base: int | None, D: Days) -> list[str]:
    """What can't be right in the daily prices behind a score."""
    d, out, m = P["d"], [], r["market"]
    n = len(d["t"])
    if any(not (num(d["c"][i]) and d["c"][i] > 0) for i in range(max(0, n - 260), n)):
        out.append("a closing price is missing or not above zero")
    if any(b <= a for a, b in zip(d["t"], d["t"][1:])):
        out.append("the days are not in order")
    for i in range(max(0, n - 260), n):
        h, lo, c, o = d["h"][i], d["l"][i], d["c"][i], (d.get("o") or d["c"])[i]
        if num(h) and num(lo) and (h < lo * (1 - 1e-6) or c > h * 1.0011 or c < lo * 0.9989 or (num(o) and (o > h * 1.0011 or o < lo * 0.9989))):
            out.append(f"{text(d['t'][i])}: the close or the open lies outside the day's range")
            break
    if not math.isclose(r["price"], d["c"][-1], rel_tol=2e-5):
        out.append(f"the price of the plan ({r['price']}) is not the last close ({d['c'][-1]})")
    if base is not None and D.between(d["t"][-1], base, m) > 1 and not (r.get("stale_days") or 0):
        out.append(f"its last price is of {text(d['t'][-1])}, the market's of {text(base)}, and nothing says so")
    # a split nobody noted: the day opens AND closes at the same simple fraction of the price before. (A real jump goes on moving: Moderna opened
    # 84% higher on August 19, 2026, after good results of a cancer vaccine, and closed 177% higher.)
    for i in range(max(1, n - 260), n):
        before, opened = d["c"][i - 1], (d.get("o") or d["c"])[i]
        if before and num(opened):
            near = lambda v, f: min(abs(v / before * f - 1), abs(v / before / f - 1)) < (0.04 if f == 2 else 0.08)
            if any(near(d["c"][i], f) and near(opened, f) for f in (2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 40, 50, 100)):
                out.append(f"{text(d['t'][i])}: the price changed by the factor {d['c'][i] / before:.3f}, like a split that is not in the older prices")
    if m == "HK":
        out += half_corrected(d, r)
    return out


def half_corrected(d: dict, r: dict) -> list[str]:
    """Hong Kong trades in fixed price steps, so a corrected price (after a rights issue) shows: it lies between two steps. When only some days before
    such a day are corrected and the older ones are not, the older prices are too high next to today's (China Resources Land, December 30, 2026)."""
    n, on = len(d["t"]), []
    for i in range(max(0, n - 260), n):
        v = [d[k][i] for k in "ohlc" if num((d.get(k) or d["c"])[i]) and d[k][i] > 0]
        on.append(None if not v else all(abs(p / (s := step(r, p)) - round(p / s)) <= max(0.03, 3e-6 * p / s) for p in v))
    k = len(on) - 1
    while k >= 0 and on[k] is not False:
        k -= 1                                              # the newest corrected day
    e = k
    while e >= 0 and on[e] is not True:
        e -= 1                                              # the days before it, back to one that is not corrected
    if e >= 4 and k - e >= 4 and all(on[j] for j in range(e - 4, e + 1)):
        first = len(d["t"]) - len(on)
        return [f"{text(d['t'][first + e + 1])} to {text(d['t'][first + k])}: these prices are corrected for a change of the share, and the older ones are not"]
    return []


# ---------------------------------------------------------------------------------------------------------------- all of them
def reader(dir_: Path):
    def read(p, else_=None):
        try:
            return json.loads((dir_ / p).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return else_
    return read


def with_today(P: dict, r: dict, q: list, lv: dict, today: int, over: bool) -> tuple[dict, dict]:
    """The day so far as the last bar: from the row of quotes.json [price, close before, time, regular price, session, open, high, low, volume ...]."""
    d, c = P["d"], q[3]
    o = q[5] or c
    more = {"t": today, "o": o, "h": max(o, c, q[6] or 0), "l": min(o, c, q[7] or 1e99), "c": c, "v": q[8] or None}
    d = {k: list(d[k]) + [more[k]] for k in more if d.get(k) is not None}
    div = list(P.get("div") or []) + ([[today, lv["dv"]]] if (lv.get("dv") or 0) > 0 else [])
    return {**P, "d": d, "div": div, "partial": not over}, {**r, "price": c, "stale_days": 0}


LOOK: dict = {}                      # what every worker needs: set once (measure_all)


def measure(i: str):
    """One security from its own two files: (its facts, its slope, what is odd in its prices, the days its papers are compared with, the file)."""
    read, m = LOOK["read"], i[:2]
    f = i.replace(":", "_")
    r, P = read(f"stocks/{f}.json"), read(f"prices/{f}.json")
    if not r or not P or not P.get("d"):
        return None
    paid = LOOK["divs"].get(i) or []
    r = {k: r.get(k) for k in ("id", "market", "currency", "price", "price_step", "stale_days", "is_etf", "etf", "short_term", "fiscal_year_end")}
    r["short_term"] = {k: v for k, v in (r["short_term"] or {}).items() if k in ("spread", "fees_per_side", "next_results_date", "next_notice_date", "quick_score")}
    base, odd = P["d"]["t"][-1], odd_prices(P, r, LOOK["base"].get(m), LOOK["days"])
    P["div"] = lowered(P, paid)["paid"]                                            # those of the exchange's forms, up to the last close
    bar = LOOK["bars"].get(i)
    if bar:
        P, r = with_today(P, r, *bar)
    A = lowered(P)
    x = facts(A, bool(P.get("partial")))
    if x is None:
        return None
    return {"r": r, "x": x, "beta": slope(A, LOOK["index"][m]) if r["is_etf"] and LOOK["index"].get(m) else None, "odd": odd, "days": P["d"]["t"][-6:], "results": P.get("results") or [], "base": base, "partial": bool(P.get("partial"))}


def measure_all(read, ids: list[str], divs: dict, D: Days, bars: dict) -> dict:
    LOOK.update(read=read, divs=divs, days=D, bars=bars, base={}, index={})
    for m, i in FUND.items():
        if i in ids:
            P = read(f"prices/{i.replace(':', '_')}.json")
            LOOK["base"][m] = P["d"]["t"][-1]
            P["div"] = lowered(P, divs.get(i) or [])["paid"]
            LOOK["index"][m] = lowered(with_today(P, {}, *bars[i])[0] if i in bars else P)
    if len(ids) < 200:
        return dict(zip(ids, map(measure, ids)))
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1), mp_context=multiprocessing.get_context("fork")) as pool:
        return dict(zip(ids, pool.map(measure, ids, chunksize=20)))


def judge(rows: dict, X: dict, m: str, F: dict, S: dict, D: Days, able: dict | None = None) -> tuple[dict, int]:
    """The rows of one market against this program's own numbers: ({id: what differs}, how many numbers were compared).
    able: gets {id: (does it meet every condition of a Buy but the last one, its 12-month return)} for chosen()."""
    mine = [i for i in X if i.startswith(m) and X[i]]
    ix = X[FUND[m]]["x"]
    usd = lambda i: (X[i]["x"]["turnover"] or 0) / (7.8 if X[i]["r"].get("currency") == "HKD" else 1)
    peers = sorted(X[i]["x"]["mom"] for i in mine if X[i]["x"]["mom"] is not None and not X[i]["r"].get("is_etf") and (X[i]["r"].get("stale_days") or 0) <= 1 and usd(i) >= 2e5 and 0.001 <= X[i]["x"]["atrp"] <= 0.10)
    days = LOOK["index"][m]["t"]
    moves = market_moves([X[i]["x"] for i in mine if not X[i]["r"].get("is_etf") and (X[i]["r"].get("stale_days") or 0) <= 1 and usd(i) >= 2e5 and 0.001 <= X[i]["x"]["atrp"] <= 0.10], days[:-1] if X[FUND[m]]["partial"] else days)
    papers, checked, divs, wrong, numbers = F.get("securities") or {}, set(F.get("checked") or []), F.get("dividends") or {}, {}, 0
    for i in mine:
        if i not in rows:
            continue
        w, g = X[i], rows[i]
        r, x = w["r"], w["x"]
        q = {"m": m, "moves": moves, "index": ix["r5"], "left": D.left(ix["day"], m), "beta": w["beta"], "results": w["results"], "checked": i in checked, "dividends": divs.get(i) or [], "changes": (F.get("changes") or {}).get(i) or [], "today": w["partial"],
             "papers": filings(papers.get(i), w["days"], w["results"], m, D),
             "rs": (bisect.bisect_left(peers, x["mom"]) + bisect.bisect_right(peers, x["mom"])) / 2 / len(peers) if x["mom"] is not None and len(peers) >= 50 else None}
        if (g.get("due") or {}).get("said") or (g.get("nodate") is None and not (r.get("is_etf") or q["papers"]["pending"] or q["papers"]["results"] or (r["short_term"] or {}).get("next_results_date"))):
            q["article"] = True                            # a date named in a news article (read by scripts/news_rules.js)
        try:
            y = one(r, x, q, S["markets"][m], S, D, g)
            bad, k = compare(g, y, x, q)
            if able is not None:
                able[i] = (y["buy"] is not None and y["most"] == 100 and g["raw"] >= 65, x["mom"])
        except (KeyError, TypeError, ValueError, ZeroDivisionError, IndexError) as exc:
            bad, k = [f"could not be worked out a second time: {type(exc).__name__} {exc}"], 0
        numbers += k
        if bad:
            wrong[i] = bad
    return wrong, numbers


def chosen(rows: dict, able: dict, closing: bool) -> dict:
    """The day's Buys. At a close: the PICKS names with the highest 12-month return among all that meet the other conditions. During the day a
    Buy keeps its place, so only this is certain: never more than PICKS, and nobody is left out while a place is free."""
    out, can = {}, {i: mom for i, (ok, mom) in able.items() if ok}
    buys, known = sum(g["v"] == "Buy" for g in rows.values()), sorted((v for v in can.values() if v is not None), reverse=True)
    last = known[PICKS - 1] if len(known) >= PICKS else -math.inf
    for i in able:
        pk = rows[i].get("pk")
        if (pk is not None) != (i in can):
            out[i] = ["meets the conditions of a Buy, and the row says no" if i in can else "stands among those that can be a Buy, and doesn't meet the conditions"]
        elif pk and closing and (can[i] is None or abs(can[i] - last) > 2e-5) and bool(pk[0]) != (can[i] is not None and can[i] > last - 1e-9):
            out[i] = [f"{'is' if pk[0] else 'is not'} one of the day's Buys; its 12-month return is {can[i]}, the last place needs {last:g}"]
        elif pk and (buys > PICKS if pk[0] else can[i] is not None and buys < PICKS):
            out[i] = [f"{buys} Buys, and the most is {PICKS}" if pk[0] else f"left out, and only {buys} of {PICKS} places are taken"]
    return out


def places(rows: dict) -> dict:
    """The place of each row in its market: by the score, then the sum before a limit, then the average result (each compared above)."""
    order = sorted(rows, key=lambda i: -(rows[i]["g"] + rows[i]["raw"] / 1000 + rows[i]["ev"]["net"] / 10))
    return {i: [f"place {rows[i].get('rk')}, not {k + 1}"] for k, i in enumerate(order) if abs((rows[i].get("rk") or [0])[0] - k - 1) > 3}


def past(M: dict | None, x: dict, index: dict) -> tuple[list[str], int]:
    """The measured speeds of the card "Rise speed vs. drop speed" (data/score/ID.json): counted again from the closes, with the average day
    from the sum of all changes instead of from the rises and drops. (the differences, how many numbers were compared)"""
    if not M:
        return ["the measured speeds are missing"], 0
    bad, n, whole, of = [], 0, len(x["days_known"]), dict(index["jumps"])
    for w in (20, 60, 250):
        got = M["w"].get(str(w))
        if (got is not None) != (whole > w):
            bad.append(f"speeds over {w} days: {'there' if got else 'missing'} with {whole} days")
            continue
        if not got:
            continue
        some = [v for d, v in x["jumps"] if d >= x["days_known"][-w]]
        up, down = [v for v in some if v > 0], [v for v in some if v < 0]
        mine = [len(some), len(up), len(down), statistics.fmean(up) if up else None, -statistics.fmean(down) if down else None, sum(v <= -0.03 for v in some), sum(v >= 0.03 for v in some), math.fsum(some) / len(some)]
        for name, a, b in zip(("days", "rising days", "falling days", "average rising day", "average falling day", "sudden drops", "sudden rises", "average day"), got, mine):
            n += 1
            if (a is None) != (b is None) or (a is not None and abs(a - b) > 6e-8):
                bad.append(f"{name} over {w} days: {a}, not {b}")
    last = [(d, v) for d, v in x["jumps"] if abs(v) >= 0.03 and d >= x["days_known"][-min(250, whole)]][::-1][:12]
    if [text(d) for d, _ in last] != [q[0] for q in M["last"]]:
        bad.append("other days with a sudden move")
    else:
        for (d, v), q in zip(last, M["last"]):
            n += 2
            if abs(v - q[1]) > 6e-6 or (of.get(d) is None) != (q[2] is None) or (q[2] is not None and abs(of[d] - q[2]) > 6e-6):
                bad.append(f"sudden move of {q[0]}: {q[1:3]}, not {[v, of.get(d)]}")
    return bad, n


def closing(dir_: Path) -> tuple[dict, dict]:
    """The scores of the closing prices: (what was found, quick_grades.json)."""
    read, D = reader(dir_), Days()
    G, S, F = read("quick_grades.json"), json.loads((ROOT / "scripts" / "quick_stats.json").read_text(encoding="utf-8")), read("filings.json", {})
    other = read("second_prices.json", {})
    ids = [it["id"] for it in read("index.json")]
    X = measure_all(read, ids, F.get("dividends") or {}, D, {})
    out = {"scores": G["generated"], "second": {"read": other.get("read_utc"), "source": other.get("source")}, "markets": {}, "wrong": {}}
    for m in FUND:
        mine = {i: g for i, g in G["rows"].items() if i.startswith(m)}
        if not mine or not X.get(FUND[m]):
            continue
        able = {}
        wrong, numbers = judge(mine, X, m, F, S, D, able)
        for i, v in chosen(mine, able, True).items():
            wrong.setdefault(i, []).extend(v)
        same = 0
        for i in mine:
            for text_ in X[i]["odd"] if X.get(i) else []:
                wrong.setdefault(i, []).append(text_)
            q = (other.get("rows") or {}).get(i)
            if q and X.get(i):
                ours, theirs = X[i]["r"]["price"], q[0] if q[1] == text(X[i]["base"]) else q[2] if q[2] and day(q[1]) == D.after(X[i]["base"], 1, m) else None
                if theirs:
                    if abs(theirs / ours - 1) > OTHER and abs(theirs - ours) > 2 * step(X[i]["r"], ours):
                        wrong.setdefault(i, []).append(f"the closing price is {ours:g}, and {other['source']} says {theirs:g}")
                    same += 1
        for i, v in places(mine).items():
            wrong.setdefault(i, []).extend(v)
        for i in mine:
            if X.get(i):
                v, k = past(read(f"score/{i.replace(':', '_')}.json", {}).get("moves"), X[i]["x"], X[FUND[m]]["x"])
                numbers += k
                if v:
                    wrong.setdefault(i, []).extend(v)
        out["markets"][m] = {"day": text(X[FUND[m]]["x"]["day"]), "names": len(mine), "numbers": numbers, "second": same, "wrong": len(wrong)}
        out["wrong"].update(wrong)
    return out, G


def live(dir_: Path, folder: Path, m: str) -> tuple[dict, dict]:
    """The scores of this moment (grades.json of the live job) from the same quotes.json: (what was found, grades.json)."""
    read, now, D = reader(dir_), reader(folder), Days()
    G, Q, N = now(f"{m}/grades.json"), now(f"{m}/quotes.json", {}), now(f"{m}/news.json", {})
    S, F = json.loads((ROOT / "scripts" / "quick_stats.json").read_text(encoding="utf-8")), read("filings.json", {})
    ids, rows, today = [it["id"] for it in read("index.json") if it["id"].startswith(m)], G["rows"], day(G["day"])
    # the papers of the day come on top of those of the last full update; without a complete reading nobody can say that there are none
    for i, more in (N.get("securities") or {}).items():
        have = {paper(q) for q in (F.setdefault("securities", {}).get(i) or [])}
        F["securities"][i] = [q for q in more if paper(q) not in have] + (F["securities"].get(i) or [])
    if not G["news"]["ok"]:
        F["checked"] = []
    if G["off"]:
        return {"numbers": 0, "names": 0, "wrong": {}}, G
    trading = {i: [Q["q"][i], g["lv"], today, G["over"]] for i, g in rows.items() if g["lv"]["s"] == "live"}
    for i, (q, *_rest) in trading.items():                          # a paper that came out after the last trade isn't in its price yet
        hm = datetime.fromtimestamp(q[2], timezone.utc).astimezone(ZoneInfo(ZONE[m])).strftime("%H:%M")
        if i in (F.get("securities") or {}):
            F["securities"][i] = [{**x, "after": 1} if x.get("d") == G["day"] and str(x.get("t") or "") > hm else x for x in F["securities"][i]]
    wrong, numbers, names, able = {}, 0, 0, {}
    for bars, kinds in ((trading, ("live",)), ({}, ("wait", "done"))):
        some = {i: g for i, g in rows.items() if g["lv"]["s"] in kinds}
        if some:
            w, n = judge(some, measure_all(read, ids, F.get("dividends") or {}, D, bars), m, F, S, D, able)
            wrong.update(w)
            numbers, names = numbers + n, names + len(some)
    for i, v in chosen(rows, able, False).items():
        wrong.setdefault(i, []).extend(v)
    for i, (q, lv, *_rest) in trading.items():                      # the source's close before today is ours, or lower by a dividend
        ours = LOOK["read"](f"prices/{i.replace(':', '_')}.json")["d"]["c"][-1] if lv.get("dv") else None
        if ours and abs(ours - q[1] - lv["dv"]) > 0.001 * ours:
            wrong.setdefault(i, []).append(f"a dividend of {lv['dv']} was taken off, and the closes are {ours:g} and {q[1]:g}")
    return {"numbers": numbers, "names": names, "wrong": wrong}, G


def paper(q: dict) -> str:
    k = re.search(r"/data/\d+/(\d{18})/", q.get("u") or "")
    return k[1] if k else q.get("u") or f"{q.get('d')} {q.get('t')} {q.get('k')}"


def compare(g: dict, y: dict, x: dict, q: dict) -> tuple[list[str], int]:
    """What the row says against what this program found: (the differences, how many numbers were compared)."""
    bad, n = [], 0

    def same(name, a, b, tol=0.0, rel=2e-5):
        nonlocal n
        n += 1
        if a is None or b is None:
            if (a is None) != (b is None):
                bad.append(f"{name}: {a}, not {b}")
        elif isinstance(b, (str, bool)) or isinstance(a, (str, bool)):
            if a != b:
                bad.append(f"{name}: {a}, not {b}")
        elif abs(a - b) > tol + rel * abs(b):
            bad.append(f"{name}: {a}, not {b:.6g}")
    f, p, o, e = g["f"], g["plan"], g["od"], g["ev"]
    for a, b, tol in (("atr", "atr", 1e-6), ("atrp", "atrp", 6e-6), ("r1", "r1", 6e-6), ("r5", "r5", 6e-6), ("r20", "r20", 6e-6), ("r250", "r250", 6e-6), ("s20", "s20", 1e-6), ("s50", "s50", 1e-6), ("s200", "s200", 1e-6),
                      ("d20", "d20", 6e-6), ("d50", "d50", 6e-6), ("d200", "d200", 6e-6), ("rsi", "rsi", .051), ("rsi2", "rsi2", .051), ("mom", "mom", 6e-6), ("vr", "vr", .0051), ("hi", "high", 1e-6), ("dd", "dd", 6e-6), ("to", "turnover", .51)):
        same("fact " + a, f.get(a), x[b], tol)
    same("strength against the others", f.get("rs"), q["rs"], 6e-5)
    same("above its 200-day average", bool(f.get("a200")), bool(x["above200"]))
    same("50-day above 200-day average", bool(f.get("o200")), bool(x["trend50"]))
    same("support", (f.get("sup") or [None])[0], x["support"][0] if x["support"] else None, 1e-6)
    same("turnover in US dollars", f.get("usd"), y["usd"], .51)
    for a, b in (("e", "price"), ("s", "stop"), ("t1", "first target"), ("t", "target")):
        same(b, p[a], y["plan"][a], 1e-6, 1e-5)
    same("stop distance", p["ks"], y["plan"]["ks"], 6e-5)
    same("reward to risk", p["rr"], y["plan"]["rr"], .0051)
    same("kind of moment", o["sit"], y["sit"])
    same("market", g["state"], y["state"])
    same("results due", bool(g.get("due")), bool(y["due"]))
    same("rights issue, split or gift", ((g.get("change") or {}).get("q") or {}).get("x"), y["change"])
    same("low", bool(g["isLow"]), bool(y["low"]))
    same("how low", g["lp"], y["lp"], .0051)
    for a in ("p1", "pt", "ps", "pn", "up", "dn"):
        same("chance " + a, o[a], y["o"][a], 1.1e-4, 0)
    same("sudden drops in the last 20 days", f.get("sd"), x["drops20"])
    for k, (a, tol) in enumerate((("up", 6e-6), ("down", 6e-6), ("drop", 6e-5), ("rise", 6e-5))):
        same("rise and drop: " + a, (g.get("mv") or [None] * 4)[k], y["fast"] and y["fast"][a], tol, 0)
    for k, a in enumerate(("week up", "week down")):
        same("its own chances: " + a, (g.get("wk") or [None] * 2)[k], y["fast"] and y["fast"][a], 6e-5, 0)
    same("a sudden drop is too likely", bool(g.get("risk")), bool(y["risk"]))
    same("average before costs", e["g"], y["gross"], 6e-6, 0)
    same("its standard error", e["se"], y["se"], 6e-6, 0)
    if y["usual"]:
        same("average in an ordinary week", e["u"][0], y["usual"][0], 6e-6, 0)
    same("costs", g["cost"]["rt"], y["cost"], 1e-8)
    same("average after costs", e["net"], y["net"], 6e-6, 0)
    same("how sure", e["conf"], y["conf"], 6e-4, 0)
    same("chance of a gain", e["win"], y["win"], 2e-4, 0)
    for a, v in y["parts"].items():
        same("points: " + a, g["pts"][a], v, .0151, 0)                 # the row's points come from its rounded numbers
    same("sum of the points", g["raw"], sum(g["pts"].values()), .5001, 0)
    same("sum before a limit", g["raw"], y["raw"], 0 if abs(sum(y["parts"].values()) % 1 - .5) > .02 else 1, 0)
    same("limit", g["g"], min(g["raw"], y["most"], 64 if g.get("pk") and not g["pk"][0] else 100), 0, 0)          # who is one of the day's Buys: chosen()
    same("label", g["v"], "Avoid" if g["g"] < 60 else "Watch" if g["g"] < 65 or y["label"] != "Buy" else "Buy")
    same("record it belongs to", g.get("rec"), y["record"])
    same("what past Buys made", g.get("buy"), y["buy"], 1e-6, 0)
    w = g.get("sell") or {}
    same("emergency stop of a Buy", w.get("s"), y["sell"] and y["sell"]["s"], 1e-6, 1e-5)
    for i, a in enumerate(("today", "next")):
        same(f"selling line, {a}", (w.get("line") or [None, None])[i], y["sell"] and y["sell"][a], 1e-6)
    return bad, n


def main() -> int:
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    look, dir_ = "--only-look" in sys.argv, Path(a[0] if a else "build/data")
    if len(a) == 3:
        folder, m = Path(a[1]), a[2]
        out, G = live(dir_, folder, m)
        n, bad = max(1, out["names"]), out["wrong"]
        print(json.dumps({"checked": out["names"], "numbers": out["numbers"], "wrong": {i: v[:4] for i, v in list(bad.items())[:10]}, "n_wrong": len(bad)}))
        if look:
            return 0
        if len(bad) > MOST_WRONG * n:
            return 3                                                # the program is wrong, not a name: the live job keeps its last scores
        shut = reader(dir_)("quick_grades.json", {}).get("rows") or {}
        for i in bad:                                               # these names show the score of the last close, which passed the same check
            lv = G["rows"][i]["lv"]
            if i in shut:
                G["rows"][i] = {**shut[i], "lv": {"s": "off", "why": "check", "cl": lv["cl"], "cp": lv["cp"]}}
            else:
                del G["rows"][i]
        G["check"] = {"numbers": out["numbers"], "names": out["names"], "wrong": len(bad)}
        f = folder / m / "grades.json"
        f.with_suffix(".tmp").write_text(json.dumps(G, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        f.with_suffix(".tmp").replace(f)
        return 0
    out, G = closing(dir_)
    for m, q in out["markets"].items():
        print(f"{m}: {q['numbers']} numbers of {q['names']} securities worked out a second time ({q['day']}), {q['second']} closing prices compared with a second source: {q['wrong']} securities with something wrong")
    for i, v in list(out["wrong"].items())[:40]:
        print(f"  {i}: " + "; ".join(v[:6]))
    if look:
        return 0
    out["held"] = [m for m, q in out["markets"].items() if q["wrong"] > MOST_WRONG * q["names"]]
    gone = {i for i in G["rows"] if i in out["wrong"] or i[:2] in out["held"]}
    for i in gone:
        del G["rows"][i]
        (dir_ / "score" / f"{i.replace(':', '_')}.json").unlink(missing_ok=True)
    out["wrong"] = {i: v[:3] for i, v in list(out["wrong"].items())[:60]}
    for f in ("quick_grades.json", "score/about.json"):                 # the pages show what was checked, and why a name has no score
        doc = G if f == "quick_grades.json" else reader(dir_)(f)
        if doc:
            (dir_ / f).write_text(json.dumps({**doc, "check": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (dir_ / "quick_check.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("no score is published for:", ", ".join(sorted(gone)) if len(gone) < 40 else f"{len(gone)} securities") if gone else print("every score is published")
    return 0


if __name__ == "__main__":
    sys.exit(main())
