"""The quick-trade score (site/quickgrade.js, scripts/quick_grades.js, scripts/research/quick_stats.py): "the price is very
low now, with good reason to believe it will rise soon, ideally by 8% or more, within a week".
- how low: every measure is worked out again here from the price bars, with dividends added back;
- the label comes only from the score (Buy 70-100, Watch 50-69, Avoid 0-49), so a higher score never has a worse label;
- the two caps: 69 when a Buy condition fails, 49 for a trade that loses money on average or can't be traded sensibly;
- the average result is a plain sum of measured steps, and the chances of every ending add up to that average;
- the targets and the stop sit on prices the exchange accepts, and the position size risks no more than the set share;
- official news: only the last 5 trading days count, a filing after 16:00 belongs to the next trading day;
- the nightly build stores rows from which a page gets exactly the same score;
- the browser and the research script (14 years of history) use the same rules.
Needs Node.js (present on GitHub's runners); skipped where it is missing."""
import datetime as dt
import importlib.util
import json
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pytest

from tests.test_site_js import NODE, js, ref_rsi

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
ROOT = Path(__file__).resolve().parents[1]
STATS = json.loads((ROOT / "scripts" / "quick_stats.json").read_text())
SEP = "\u2063"


def day(iso):
    return (dt.date.fromisoformat(iso) - dt.date(1970, 1, 1)).days


def iso(t):
    return (dt.date(1970, 1, 1) + dt.timedelta(days=int(t))).isoformat()


def trading_days(end, n, holidays=()):
    """the last n weekdays up to and including `end`, without the holidays"""
    out, q = [], day(end)
    while len(out) < n:
        if dt.date.fromisoformat(iso(q)).weekday() < 5 and iso(q) not in holidays:
            out.append(q)
        q -= 1
    return out[::-1]


def path(end="2026-12-22", n=320, start=100.0, year=0.0, week=0.0, noise=0.006, spread=0.012, vol=2_000_000, seed=1, step=None):
    """Daily bars: `year` is the change over the year, `week` the change over the last 5 days, plus noise."""
    rng = np.random.default_rng(seed)
    x = np.full(n - 1, math.log(1 + year) / 250) + rng.normal(0, noise, n - 1)
    x[-5:] = math.log(1 + week) / 5 + rng.normal(0, noise / 10, 5) if week else x[-5:]
    c = start * np.exp(np.r_[0, np.cumsum(x)])
    o = np.r_[c[0], c[:-1]] * np.exp(rng.normal(0, noise / 3, n))
    h, lo = np.maximum(o, c) * (1 + spread / 2 * rng.uniform(.5, 1.5, n)), np.minimum(o, c) * (1 - spread / 2 * rng.uniform(.5, 1.5, n))
    f = (lambda v: [round(round(float(q) / step) * step, 6) for q in v]) if step else (lambda v: [float(q) for q in v])
    return {"t": trading_days(end, n), "o": f(o), "h": f(h), "l": f(lo), "c": f(c), "v": [vol] * n}


def stock(d, market="US", spread=0.0001, fees=0.000014, sid="TEST", **kw):
    r = {"id": f"{market}:{sid}", "symbol": sid, "market": market, "currency": "USD" if market == "US" else "HKD",
         "price": d["c"][-1], "price_date": iso(d["t"][-1]), "board_lot": 1, "stale_days": 0, "is_etf": False,
         "short_term": {"spread": spread, "fees_per_side": fees, "quick_score": {"score": 60}}}
    r.update(kw)
    return r


def market(left=7, r5=0.0, day_="2026-12-22"):
    return {"day": day_, "r5": r5, "left": left, "state": "?"}


def call(tmp_path, *calls):
    return js("qgcall", {"calls": [{"fn": f, "args": a} for f, a in calls]}, tmp_path)


def grade(tmp_path, *cases):
    keys = ("r", "P", "ctx", "fees", "account", "gap")
    return js("quickgrade", {"cases": [dict(zip(keys, c)) for c in cases]}, tmp_path)


# ------------------------------------------------------------------ reference values, worked out independently
def ref_atr(h, l, c, n=14):
    tr = np.array([h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))])
    a = tr[:n].mean()
    b = tr[1:n + 1].mean()                                        # some textbooks start with the first full true range
    for i in range(n, len(c)):
        a = (a * (n - 1) + tr[i]) / n
        b = (b * (n - 1) + tr[i]) / n if i > n else b
    return a, b


def clip01(x):
    return min(1.0, max(0.0, x))


def ref_low(d):
    """the five parts of "low now" from the bars alone"""
    c, l = np.array(d["c"]), np.array(d["l"])
    atr = ref_atr(np.array(d["h"]), l, c)[0]
    gaps = [(c[-1] - l[-w:].min()) / atr for w in (10, 20, 60, 250)]
    near = min([g for g in gaps if g >= 0.25], default=None)
    r5, r20, d20, rsi = c[-1] / c[-6] - 1, c[-1] / c[-21] - 1, c[-1] / c[-20:].mean() - 1, ref_rsi(c)[-1]
    parts = {"drop5": 10 * clip01(-r5 / .10), "drop20": 5 * clip01(-r20 / .20), "avg20": 5 * clip01(-d20 / .10), "rsi": 5 * clip01((50 - rsi) / 25),
             "support": 5 * clip01((3 - near) / 2) if near is not None else 0.0}
    ks = min(2.0, max(1.0, near + .25 if near is not None and near <= 1.75 else 1.5))
    return dict(r5=r5, r20=r20, d20=d20, rsi=rsi, atr=atr, near=near, parts=parts, ks=ks)


# ------------------------------------------------------------------ how low
def test_how_low_matches_an_independent_calculation(tmp_path):
    cases = [path(seed=s, year=y, week=w, noise=v) for s, (y, w, v) in enumerate([(-.3, -.09, .012), (.2, -.03, .008), (0, .06, .02), (-.5, -.15, .03), (.1, 0, .004)])]
    F = call(tmp_path, *[("facts", [{"d": d}]) for d in cases])
    L = call(tmp_path, *[("lowPoints", [f]) for f in F])
    K = call(tmp_path, *[("stopDist", [f]) for f in F])
    for d, f, lo, ks in zip(cases, F, L, K):
        w = ref_low(d)
        assert f["atr"] == pytest.approx(w["atr"], rel=1e-3)          # (the first day's range has no previous close)
        for k in ("r5", "r20", "d20"):
            assert f[k] == pytest.approx(w[k], abs=1e-9)
        assert f["rsi"] == pytest.approx(w["rsi"], abs=1e-6)
        assert (f["support"] is None) == (w["near"] is None)
        if w["near"] is not None:
            assert f["support"]["gap"] == pytest.approx(w["near"], rel=2e-3) and f["support"]["gap"] >= .25
        for k, v in w["parts"].items():
            assert lo["parts"][k] == pytest.approx(v, abs=5e-3), k
        assert lo["score"] == pytest.approx(sum(lo["parts"].values())) and 0 <= lo["score"] <= 30
        assert ks == pytest.approx(w["ks"], abs=5e-3) and 1 <= ks <= 2


def test_a_dividend_day_does_not_look_like_a_fall(tmp_path):
    d = path(noise=.004)
    cut = {k: list(v) for k, v in d.items()}
    amt = d["c"][-4] * 0.12                                         # 12% paid out 3 trading days ago: the raw price drops by 12%
    for k in "ohlc":
        cut[k][-3:] = [v - amt for v in d[k][-3:]]
    raw, back, plain = call(tmp_path, ("facts", [{"d": cut}]), ("facts", [{"d": cut, "div": [[d["t"][-3], amt]]}]), ("facts", [{"d": d}]))
    assert raw["r5"] < -.10
    assert back["r5"] == pytest.approx(plain["r5"], abs=.004) and back["div20"] == pytest.approx(amt)
    assert back["close"] == cut["c"][-1]                               # the last price itself is untouched


def test_low_flag(tmp_path):
    base = {"r5": 0, "rsi": 50, "r20": 0}
    q = [({}, 0, False), ({"r5": -.05}, 0, True), ({"r5": -.049}, 0, False), ({"r5": -.04}, 1, True), ({"rsi": 29.9}, 0, True), ({"rsi": 30}, 0, False), ({"r20": -.15}, 0, True), ({"r20": -.10}, 0, False), ({"r20": -.10}, 1, True)]
    assert call(tmp_path, *[("isLow", [{**base, **x}, bool(f)]) for x, f, _ in q]) == [w for *_, w in q]


# ------------------------------------------------------------------ the calendar
def test_trading_days_left_in_the_year(tmp_path):
    q = [("2026-12-21", "US", 7), ("2026-12-22", "US", 6), ("2026-12-24", "US", 4), ("2026-12-31", "US", 0), ("2026-12-22", "HK", 6), ("2026-12-24", "HK", 4),
         ("2027-12-22", "US", 6), ("2022-12-23", "US", 4), ("2022-12-23", "HK", 3)]             # Christmas on a Saturday (2027) and on a Sunday (2022)
    assert call(tmp_path, *[("leftInYear", [day(a), m]) for a, m, _ in q]) == [w for *_, w in q]
    a, b = call(tmp_path, ("tradingDay", [day("2026-12-22"), 6, "US"]), ("tradingDay", [day("2026-12-24"), 1, "HK"]))
    assert iso(a) == "2026-12-31" and iso(b) == "2026-12-28"          # exit day of a trade signalled on 22 Dec; HK skips the holiday
    w = [(-.05, 3, "fall5"), (-.049, 3, "fall3"), (-.03, 20, "fall3"), (-.029, 9, "yearend"), (.01, 10, "normal")]
    assert call(tmp_path, *[("stateOf", [r, n]) for r, n, _ in w]) == [x for *_, x in w]


# ------------------------------------------------------------------ official news
def test_only_the_last_five_trading_days_of_official_news_count(tmp_path):
    t = trading_days("2026-12-22", 40)                              # 15, 16, 17, 18, 21, 22 December: news counts after the close of the 15th
    f = lambda d, k, h="10:00": {"d": d, "t": h, "k": k, "u": "x"}
    a, b, c, e, g, z = call(
        tmp_path,
        ("official", [[f("2026-12-16", "results")], t, True, []]), ("official", [[f("2026-12-15", "results")], t, True, []]),
        ("official", [[f("2026-12-15", "results", "16:05")], t, True, []]), ("official", [[f("2026-12-22", "results", "16:30")], t, True, []]),
        ("official", [[f("2026-12-18", "dilute"), f("2026-12-17", "legal"), f("2026-12-17", "people"), f("2026-11-02", "takeover")], t, False, []]),
        ("official", [[], t, True, [day("2026-12-17"), day("2026-12-02")]]))
    assert a["results"]["d"] == "2026-12-16" and a["pending"] is None
    assert b["results"] is None and b["older"]["d"] == "2026-12-15"      # too old for points, but part of the 20-day fall
    assert c["results"]["d"] == "2026-12-15"                             # after the close of the 15th: first traded on the 16th
    assert e["results"] is None and e["pending"]["d"] == "2026-12-22"    # after the last close: not in the price yet
    assert g["shares"]["k"] == "dilute" and g["bad"]["k"] == "legal" and g["other"][0]["k"] == "people" and g["takeover"]["k"] == "takeover" and not g["checked"]
    assert z["results"]["d"] == "2026-12-17" and z["older"]["d"] == "2026-12-02"        # results known only from the calendar


def test_kind_of_fall_first_match_wins(tmp_path):
    X = lambda r5=-.06, rsi=40, r20=-.08: {"r5": r5, "rsi": rsi, "r20": r20}
    N = lambda **k: {"results": None, "bad": None, "shares": None, **k}
    o = lambda x, state="normal", due=None, fund=False, news=None: ("situation", [{"x": x, "fund": fund, "state": state, "due": due, "news": news or N()}])
    want = ["due", "sell10", "sell", "results", "newshares", "newshares", "own10", "own5", "slide", "none", "f_sell", "f_low", "f_none"]
    got = call(tmp_path, o(X(-.12), "fall5", due={"date": "x"}), o(X(-.12), "fall3"), o(X(0), "fall3"), o(X(), news=N(results={}, bad={})), o(X(), news=N(bad={})), o(X(-.12), news=N(shares={})),
               o(X(-.10)), o(X(-.05)), o(X(-.01, 29)), o(X(-.01)), o(X(0), "fall5", fund=True), o(X(-.04), fund=True), o(X(-.03), fund=True))
    assert got == want


# ------------------------------------------------------------------ the average result and the chances
@pytest.mark.parametrize("m", ["US", "HK"])
def test_average_result_is_the_sum_of_measured_steps(m, tmp_path):
    S = STATS["markets"][m]
    x = {"r5": -.06, "rsi": 28, "r20": -.16, "r250": -.35}
    o = dict(x=x, fund=False, market=m, state="yearend", sit="own5", left=4, rank=.95, winner=True)
    e, low, mid, fund, nobeta = call(tmp_path, ("expected", [f"@{m}", o]), ("expected", [f"@{m}", {**o, "rank": .2, "left": 5, "winner": False}]), ("expected", [f"@{m}", {**o, "state": "normal", "rank": .6, "left": 60, "winner": False}]),
                                     ("expected", [f"@{m}", {**o, "fund": True, "beta": .4, "sit": "f_low"}]), ("expected", [f"@{m}", {**o, "fund": True, "beta": None, "sit": "f_low"}]))
    B, E = S["base"], S["effects"]
    extra = ["loser"] if m == "US" else ["winner", "rank_high"]
    want = B["yearend"][0] + S["gap"] + S["plan"] + E["own5"][0] + sum(E[k][0] for k in extra)
    assert e["gross"] == pytest.approx(want, abs=1e-12) and sum(v for _, v in e["steps"]) == pytest.approx(want, abs=1e-12)
    assert e["se"] == pytest.approx(math.sqrt(sum(q[1] ** 2 for q in [B["yearend"], E["own5"]] + [E[k] for k in extra])))
    assert low["gross"] == pytest.approx(B["yearend"][0] + S["gap"] + S["plan"] + E["own5"][0] + E["rank_low"][0])
    assert mid["gross"] == pytest.approx(B["normal"][0] + S["gap"] + S["plan"] + E["own5"][0])
    assert fund["gross"] == pytest.approx(.4 * B["yearend"][0] + S["plan"]) and fund["se"] == pytest.approx(.4 * B["yearend"][1])     # a fund moves with its index by its beta
    assert nobeta["gross"] == pytest.approx(S["plan"])               # unknown beta: nothing is assumed


@pytest.mark.parametrize("m,sit,ks,n,ev", [("US", "own5", 1.0, .03, .002), ("US", "slide", 1.5, .02, .010), ("US", "none", 1.27, .015, 0.0), ("HK", "own10", 2.0, .06, -.004), ("HK", "f_low", 1.8, .02, .004)])
def test_chances_add_up_to_the_average_result(m, sit, ks, n, ev, tmp_path):
    (o,) = call(tmp_path, ("odds", ["@stats", m, sit, ks, n, ev]))
    assert o["pt"] + o["ps"] + o["pn"] == pytest.approx(1)
    assert o["pt"] * o["rt"] + o["ps"] * o["rs"] + o["pn"] * o["rn"] == pytest.approx(ev, abs=2e-6)       # chance x average result of every ending
    assert o["p1"] >= o["pt"] and o["rt"] > 0 > o["rs"]
    assert all(a >= b - 1e-12 for a, b in zip(o["gain"], o["gain"][1:])) and 0 <= o["gain"][-1] and o["gain"][0] <= 1      # dearer trading, smaller chance
    t = STATS["markets"][m]["situations"][sit]
    assert o["up"] == pytest.approx(float(np.interp(.08 / n, STATS["grid"], t["up"], right=0)), abs=1e-9)
    assert o["down"] == pytest.approx(float(np.interp(.08 / n, STATS["grid"], t["dn"], right=0)), abs=1e-9)
    assert o["n"] == t["n"] and o["days"] == t["days"]


def test_chances_are_the_plain_history_when_the_average_is_the_historical_one(tmp_path):
    t, n = STATS["markets"]["US"]["situations"]["own5"], .03
    q = np.array(t["h"]["1.5"])
    ev = float((q[:, 0] * q[:, 1]).sum() / q[:, 0].sum() * n)         # the average result of those past trades
    (o,) = call(tmp_path, ("odds", ["@stats", "US", "own5", 1.5, n, ev]))
    w = q[:, 0] / q[:, 0].sum()
    assert o["p1"] == pytest.approx((w * q[:, 2]).sum(), abs=1e-6) and o["pt"] == pytest.approx((w * q[:, 3]).sum(), abs=1e-6) and o["ps"] == pytest.approx((w * q[:, 4]).sum(), abs=1e-6)
    better, worse = call(tmp_path, ("odds", ["@stats", "US", "own5", 1.5, n, ev + .005]), ("odds", ["@stats", "US", "own5", 1.5, n, ev - .005]))
    assert better["pt"] > o["pt"] > worse["pt"] and better["ps"] < o["ps"] < worse["ps"] and better["gain"][2] > o["gain"][2] > worse["gain"][2]


# ------------------------------------------------------------------ the score, its caps and its label
def test_score_labels_and_caps(tmp_path):
    ranges = call(tmp_path, *[("label", [s]) for s in (0, 49, 50, 69, 70, 100, None)])
    assert ranges == ["Avoid", "Avoid", "Watch", "Watch", "Buy", "Buy", None]
    grid = [0, 0.0005, 0.001, 0.002, 0.003, 0.004, 0.006, 0.01, 0.015, 0.02, 0.03]
    c = {"low": 24.0, "news": 14.0, "risk": 4.0, "gross": .010, "se": .003, "gain": [.62 - 4 * q for q in grid], "up": .20, "hard": [], "gates": []}
    good, gated, hard, unsure, loses, dear = call(
        tmp_path, ("finish", [c, {"roundTrip": .001}]), ("finish", [{**c, "gates": ["x"]}, {"roundTrip": .001}]), ("finish", [{**c, "hard": ["x"]}, {"roundTrip": .001}]),
        ("finish", [{**c, "se": .008}, {"roundTrip": .001}]), ("finish", [{**c, "gross": .0005}, {"roundTrip": .001}]), ("finish", [c, {"roundTrip": .004}]))
    win = .62 - 4 * .001
    rise = 20 * clip01((win - .44) / .14) + 15 * clip01((.20 - .03) / .22) + 15 * clip01(.009 / .006)
    assert good["points"]["rise"] == pytest.approx(rise, abs=.00501) and good["score"] == round(24 + rise + 14 - 4) and good["label"] == "Buy" and good["cap"] is None and not good["gates"]
    assert good["conf"] == pytest.approx(NormalDist().cdf(.009 / .003), abs=1e-6)
    assert gated["score"] == 69 and gated["raw"] == good["raw"] and gated["label"] == "Watch"                  # one Buy condition fails
    assert hard["score"] == 49 and hard["label"] == "Avoid"                                                    # can't be traded sensibly
    assert unsure["score"] == 69 and unsure["conf"] < .95 and len(unsure["gates"]) == 1                          # fewer than 95 in 100
    assert loses["score"] <= 49 and loses["label"] == "Avoid" and len(loses["hard"]) == 1                        # loses money on average
    assert dear["net"] == pytest.approx(.006) and dear["win"] == pytest.approx(.62 - 4 * .004) and dear["raw"] <= good["raw"]


def buyable(**kw):
    """a stock that lost 40% in a year and 8% in the last week, seen 4 trading days before the year ends"""
    d = path(end="2026-12-24", year=-.45, week=-.08, noise=.012, spread=.02, seed=4)
    return d, stock(d, **kw), {"market": market(4, .01, "2026-12-24"), "checked": True, "filings": []}


def test_a_buy_and_everything_that_stops_one(tmp_path):
    d, r, ctx = buyable()
    P = {"d": d}
    f = lambda k, day_="2026-12-22", **q: {**ctx, "filings": [{"d": day_, "t": "10:00", "k": k, "u": "x", **q}]}
    st = r["short_term"]
    cases = {
        "buy": (r, P, ctx), "market falls": (r, P, {**ctx, "market": market(4, -.035, "2026-12-24")}), "filings unread": (r, P, {**ctx, "checked": False}),
        "results due": ({**r, "short_term": {**st, "next_results_date": "2026-12-30", "results_in_trading_days": 3}}, P, ctx), "fell on results": (r, P, f("results")),
        "results after the close": (r, P, f("results", "2026-12-24", t="17:00")), "investigation": (r, P, f("legal")), "new shares": (r, P, f("dilute")), "takeover": (r, P, f("takeover", "2026-11-30")),
        "blocked by hand": (r, P, {**ctx, "web": {"block": ["pro", "plain"]}}), "lasting cause": (r, P, {**ctx, "web": {"cause": ["lasting", "pro", "plain", None]}}),
        "old price": ({**r, "stale_days": 3}, P, ctx), "leveraged": ({**r, "is_etf": True, "etf": {"leveraged_inverse": True}}, P, {**ctx, "beta": 1}),
        "thin": (r, {"d": {**d, "v": [2000] * len(d["v"])}}, ctx), "no trading": (r, {"d": {**d, "v": [0] * len(d["v"])}}, ctx),
        "rare trades": (r, {"d": {**d, "v": [0] * (len(d["v"]) - 7) + [900] * 7}}, ctx),
    }
    G = dict(zip(cases, [x["g"] for x in grade(tmp_path, *cases.values())]))
    assert G["buy"]["label"] == "Buy" and G["buy"]["score"] >= 70 and not G["buy"]["gates"] and not G["buy"]["hard"]
    assert G["buy"]["conf"] >= .95 and G["buy"]["points"]["low"] >= 12
    for k in ("market falls", "filings unread", "results due", "fell on results", "results after the close", "investigation", "new shares", "takeover", "blocked by hand", "lasting cause"):
        assert G[k]["score"] <= 69 and G[k]["label"] != "Buy" and G[k]["gates"], k
    for k in ("old price", "leveraged", "thin", "no trading", "rare trades"):
        assert G[k]["score"] <= 49 and G[k]["label"] == "Avoid" and G[k]["hard"], k
    # "nobody traded it" is said only when that is true of all 20 days
    assert "last 20 days" in G["no trading"]["hard"][0] and "13 of" not in G["no trading"]["hard"][0]
    assert all("on 13 of the last 20 days" in q for q in G["rare trades"]["hard"][0].split(SEP))
    # every reason is written in both wordings (a short one may be the same in both)
    for g in G.values():
        for t in g["gates"] + g["hard"] + [q[0] for q in g["core"]["news"]["pts"] + g["core"]["news"]["why"]] + ([g["core"]["news"]["cause"][1]] if g["core"]["news"]["cause"] else []):
            two = t.split(SEP)
            assert all(q.strip() for q in two) and (len(two) == 2 or len(two) == 1 and len(t) < 60), t


def test_a_price_that_is_not_low_is_never_a_buy(tmp_path):
    d = path(end="2026-12-24", year=.3, week=.05, seed=2)
    (x,) = grade(tmp_path, (stock(d), {"d": d}, {"market": market(4, .01, "2026-12-24"), "checked": True}))
    g = x["g"]
    assert g["points"]["low"] < 12 and g["label"] != "Buy" and any("not low enough" in t for t in g["gates"]) and g["core"]["news"]["cause"] is None


# ------------------------------------------------------------------ news and risk points
def test_news_points(tmp_path):
    d, r, ctx = buyable()
    P, F = {"d": d}, lambda *k: [{"d": "2026-12-22", "t": "10:00", "k": q, "u": "x"} for q in k]
    flat = path(end="2026-12-24", year=.1, week=0, seed=3)
    web = {"items": [{"date": "2026-12-22", "source": "X", "url": "u", "title": "t", "effect": 9, "why": "w"}, {"date": "2026-12-22", "source": "Y", "url": "u", "title": "t", "effect": -2, "why": "w"}],
           "cause": ["lasting", "pro cause", "plain cause", "https://x"], "why": [["pro why", "plain why", None]]}
    cases = [("clean", r, P, ctx, 3 + 4), ("other news", r, P, {**ctx, "filings": F("people")}, 4), ("results", r, P, {**ctx, "filings": F("results")}, 4 - 4), ("bad", r, P, {**ctx, "filings": F("legal", "results")}, 4 - 4 - 8),
             ("market", r, P, {**ctx, "market": market(4, -.04, "2026-12-24")}, 3 + 3 + 4), ("no window", r, P, {**ctx, "left": 5}, 3), ("not low", stock(flat), {"d": flat}, ctx, 0), ("by hand", r, P, {**ctx, "left": 60, "web": web}, 3 + 5 - 2)]
    got = grade(tmp_path, *[c[1:4] for c in cases])
    for (name, *_, want), x in zip(cases, got):
        n = x["g"]["core"]["news"]
        assert n["score"] == pytest.approx(10 + want) and sum(q[1] for q in n["pts"]) == pytest.approx(want), name
    causes = [x["g"]["core"]["news"]["cause"] for x in got]
    assert [c and c[0] for c in causes] == ["temporary", "unclear", "lasting", "lasting", "temporary", "temporary", None, "lasting"] and causes[-1][1] == f"pro cause{SEP}plain cause"


def test_checked_news_counts_five_points_at_most(tmp_path):
    d, r, ctx = buyable()
    one = lambda e: {"date": "2026-12-22", "source": "X", "url": "u", "title": "t", "effect": e, "why": f"w{e}"}
    for effects, want in (([-3, -2, -2], [-3, -2]), ([-4, -4], [-4, -1]), ([3, 3], [3, 2]), ([-2, 0], [-2])):
        (x,) = grade(tmp_path, (r, {"d": d}, {**ctx, "left": 60, "web": {"items": [one(e) for e in effects]}}))
        n = x["g"]["core"]["news"]
        assert [q[1] for q in n["pts"]][1:] == want and n["score"] == 10 + 3 + sum(want) and len(n["items"]) == len(effects)


def test_a_hong_kong_fall_without_news_is_not_called_temporary(tmp_path):
    """in the Hong Kong history, falls without official news did not bounce more than other stocks; in the US they did a little"""
    d = path(end="2026-12-24", year=-.1, week=-.12, seed=4, step=.01)
    (x,) = grade(tmp_path, (stock(d, market="HK"), {"d": d}, {"market": market(4, .01, "2026-12-24"), "checked": True}))
    c = x["g"]["core"]["news"]["cause"]
    assert c[0] == "unclear" and all("bounce" in t or "rebound" in t for t in c[1].split(SEP))


def test_checked_news_file(tmp_path):
    """scripts/news_checks.json: fixed points for each kind of news, one entry per security and per group, dropped after 7 days"""
    f = ROOT / "scripts" / "news_checks.json"
    D = json.loads(f.read_text())
    on = dt.date.fromisoformat(D["checked_on"])
    entries = list(D["securities"].items()) + [(g["name"], g) for g in D["groups"]]
    assert all(g["ids"] and len(set(g["ids"])) == len(g["ids"]) for g in D["groups"])
    for name, x in entries:
        for q in x.get("items", []):
            assert q["effect"] in (-4, -3, -2, 0, 3) and q["title"] and q["why"] and q["source"], name
            assert dt.timedelta(0) <= on - dt.date.fromisoformat(q["date"]) <= dt.timedelta(21), name
            assert q["url"].startswith("https://") or q["effect"] == 0, name                        # points only with a source
        if x.get("cause"):
            assert x["cause"][0] in ("temporary", "mixed", "lasting", "unclear") and all(x["cause"][1:3]), name
    day = lambda k: {"US": {"day": (on + dt.timedelta(k)).isoformat()}, "HK": {"day": on.isoformat()}}
    got = js("handchecked", {"market": day(0)}, tmp_path)
    group = next(g for g in D["groups"] if "HK:1128" in g["ids"])
    assert got["HK:1128"]["items"] == D["securities"]["HK:1128"]["items"] + group["items"] and got["HK:1128"]["cause"] == group["cause"]     # its own news first, then the sector's
    assert got["HK:0981"]["cause"][0] == "lasting" and set(got) == set(D["securities"]) | {i for g in D["groups"] for i in g["ids"]}
    assert js("handchecked", {"market": day(7)}, tmp_path) and js("handchecked", {"market": day(8)}, tmp_path) == {}


def test_risk_points(tmp_path):
    x = {"support": {"gap": 1}}
    q = [({"x": x, "down": .24, "due": None, "usd": 5e6}, 15 * .5), ({"x": {"support": None}, "down": .08, "due": None, "usd": 5e6}, 3), ({"x": x, "down": 0, "due": {"date": "x"}, "usd": 5e6}, 8),
         ({"x": x, "down": 0, "due": None, "usd": 1e6}, 4 * (1 - math.log(5) / math.log(25))), ({"x": x, "down": 0, "due": None, "usd": 2e5}, 4), ({"x": {"support": None}, "down": .9, "due": {"date": "x"}, "usd": 1}, 30)]
    for (o, want), got in zip(q, call(tmp_path, *[("riskPart", [o]) for o, _ in q])):
        assert got["score"] == pytest.approx(want)


# ------------------------------------------------------------------ the plan and the position size
@pytest.mark.parametrize("mk,start,etf", [("HK", 2.2, False), ("HK", 47.0, False), ("HK", 19.8, True), ("US", 128.0, False), ("US", 0.97, False)])
def test_levels_sit_on_prices_the_exchange_accepts(mk, start, etf, tmp_path):
    tick = lambda p: (.0001 if p < 1 else .01) if mk == "US" else (.002 if p < 5 else .005 if p < 10 else .01 if p < 20 else .02) if etf else (.001 if p < .25 else .005 if p < 10 else .01 if p < 20 else .02 if p < 50 else .05)
    d = path(start=start, week=-.06, noise=.015, step=tick(start), vol=50_000_000)
    r = stock(d, market=mk, is_etf=etf)
    (x,) = grade(tmp_path, (r, {"d": d}, {"market": market(), "checked": True, "beta": .8}))
    p, a = x["g"]["plan"], x["g"]["core"]["x"]
    for v, exact in ((p["stop"], p["entry"] - p["ks"] * a["atr"]), (p["t1"], p["entry"] + a["atr"]), (p["target"], p["entry"] + 2 * a["atr"])):
        t = tick(v)
        assert abs(v / t - round(v / t)) < 1e-6 and exact - 1.001 * t <= v <= exact + 1e-9, (v, exact)     # the next price below the exact level
    assert p["stop"] < p["entry"] < p["t1"] < p["target"] and p["rr"] == pytest.approx((p["target"] - p["entry"]) / (p["entry"] - p["stop"]))


def test_a_dividend_the_next_buyer_misses_lowers_the_levels(tmp_path):
    """1112.HK, 22 Dec 2026: ex-dividend on 23 Dec (HK$0.44). The price opens lower by about that much, so the targets and
    the stop are measured from the last close less the dividend; a later ex-date changes nothing but is reported."""
    P = {"d": path(start=19.0, week=-0.05, noise=0.01, spread=0.02, step=0.01), "div": []}
    r = stock(P["d"], "HK", sid="1112", spread=0.002, fees=0.0014)
    ctx = lambda *rows, end="2026-12-22": {"market": market(6, 0.0, end), "checked": True, "dividends": list(rows)}      # noqa: E731
    q = lambda x, a: {"x": x, "a": a, "raw": f"HKD {a}", "u": "https://www1.hkexnews.hk/x.pdf"}                            # noqa: E731
    g0, g1, g2, g3, g4 = [x["g"] for x in grade(tmp_path, (r, P, ctx()), (r, P, ctx(q("2026-12-23", 0.44))), (r, P, ctx(q("2026-12-29", 0.44))),
                                                (r, P, ctx(q("2026-12-22", 0.44), q("2027-01-15", 0.3))), (r, P, ctx(q("2026-12-23", None))))]
    p0, p1 = g0["plan"], g1["plan"]
    close = P["d"]["c"][-1]
    assert p0["entry"] == p0["close"] == p1["close"] == close and p1["entry"] == pytest.approx(close - 0.44)
    for k in ("t1", "target", "stop"):
        assert p1[k] == pytest.approx(p0[k] - 0.44, abs=0.041), k                      # two price steps of rounding at most
    assert p1["target"] / p1["entry"] == pytest.approx(p0["target"] / p0["entry"], abs=0.005)
    assert g1["core"]["ex"]["next"][0]["x"] == "2026-12-23" and g1["core"]["ex"]["off"] == 0.44
    assert g1["score"] == g0["score"] and g1["net"] == g0["net"]                       # the trade itself is the same
    assert g2["plan"] == p0 and g2["core"]["ex"]["later"][0]["x"] == "2026-12-29"      # held over the ex-date: the dividend is received
    assert g3["core"]["ex"] is None and g3["plan"] == p0                               # already gone, or after the trade
    assert g4["plan"] == p0 and any("amount not announced" in x for x in g4["gates"])  # levels not reliable: no Buy
    # Christmas in between: after Thursday 24 December the next trading day in Hong Kong is Monday 28 December
    e = call(tmp_path, ("exDividend", [[q("2026-12-28", 0.2), q("2026-12-29", 0.1)], day("2026-12-24"), "HK"]))[0]
    assert [x["x"] for x in e["next"]] == ["2026-12-28"] and [x["x"] for x in e["later"]] == ["2026-12-29"] and e["off"] == 0.2


def test_position_size_risks_no_more_than_the_set_share(tmp_path):
    d = path(start=2.2, week=-.06, noise=.015, step=.005, vol=50_000_000)
    r = stock(d, market="HK", spread=.0023, fees=.001405, board_lot=2000)
    acc = {"amount": 10000, "currency": "USD", "riskPct": .01, "fx": 7.831}
    clean, gappy = grade(tmp_path, (r, {"d": d}, {"market": market(), "checked": True}, None, acc), (r, {"d": d}, {"market": market(), "checked": True}, None, acc, 1.2))
    g, z = clean["g"], clean["size"]
    side = .0023 / 2 + .001405
    assert g["cost"]["roundTrip"] == pytest.approx(2 * side)
    per = g["plan"]["entry"] * (1 + side) - g["plan"]["stop"] * (1 - side)
    budget, cash = 10000 * 7.831 * .01, 78310 / (g["plan"]["entry"] * (1 + side))
    assert z["shares"] == min(math.floor(budget / per / 2000), math.floor(cash / 2000)) * 2000 and z["risk"] <= budget + 1e-9
    assert gappy["size"]["shares"] == min(math.floor(budget / per / 1.2 / 2000), math.floor(cash / 2000)) * 2000 and gappy["size"]["risk"] <= budget + 1e-9


def test_a_readers_own_costs_change_the_result(tmp_path):
    d, r, ctx = buyable()
    site, broker = grade(tmp_path, (r, {"d": d}, ctx), (r, {"d": d}, ctx, {"exchange": .000003, "brokerage": .001, "minComm": 5, "value": 1000}))
    side = .0001 / 2 + .000003 + max(5, 1) / 1000
    assert broker["g"]["cost"]["roundTrip"] == pytest.approx(2 * side) and broker["g"]["net"] == pytest.approx(site["g"]["core"]["ev"]["gross"] - 2 * side)
    assert broker["g"]["score"] < site["g"]["score"]


# ------------------------------------------------------------------ the nightly build
def test_build_stores_rows_that_give_the_same_score(tmp_path):
    root = tmp_path / "data"
    for sub in ("stocks", "prices"):
        (root / sub).mkdir(parents=True)
    index, checked, filings = [], [], {}
    def add(sid, mk, d, etf=False, **kw):
        r = stock(d, market=mk, sid=sid, is_etf=etf, **kw)
        index.append({"id": r["id"]})
        (root / "stocks" / f"{mk}_{sid}.json").write_text(json.dumps(r))
        (root / "prices" / f"{mk}_{sid}.json").write_text(json.dumps({"d": d, "div": [], "results": []}))
        if not etf:
            checked.append(r["id"])
    end = "2026-12-22"
    add("SPY", "US", path(end, year=.1, noise=.007, seed=90), True)
    add("2800", "HK", path(end, year=.1, noise=.009, seed=91), True)
    for k in range(12):
        add(f"S{k}", "US", path(end, year=-.5 + .1 * k, week=-.12 + .02 * k, noise=.01 + .002 * k, seed=k + 1))
        add(f"0{k:03d}", "HK", path(end, year=-.5 + .1 * k, week=-.12 + .02 * k, noise=.01 + .002 * k, seed=k + 50, step=.01), spread=.002, fees=.0014)
    filings["US:S1"] = [{"d": "2026-12-18", "t": "08:00", "k": "results", "f": "8-K", "i": ["2.02"], "u": "https://www.sec.gov/x"}]
    (root / "index.json").write_text(json.dumps(index))
    (root / "filings.json").write_text(json.dumps({"checked": checked, "securities": filings, "read": {"US": 12, "HK": 12}}))
    out = js("qgbuild", {"dir": str(root)}, tmp_path)
    rows = {x["id"]: x for x in out["rows"] if x}
    assert len(rows) == 26 and out["monotonic"] == 0
    assert out["market"]["US"]["left"] == 6 and out["market"]["US"]["state"] in ("yearend", "fall3", "fall5")
    for x in rows.values():
        w = x["row"]
        assert w["v"] == ("Buy" if w["g"] >= 70 else "Watch" if w["g"] >= 50 else "Avoid")
        assert x["again"] == {"score": w["g"], "label": w["v"]} and abs(x["direct"] - w["g"]) <= 1          # a page gets exactly the stored score
        # the points shown add up to exactly the score shown (halves are rounded up)
        assert math.floor(round(w["pts"]["low"] + w["pts"]["rise"] + w["pts"]["news"] - w["pts"]["risk"], 2) + .5) == w["raw"]
        assert w["plan"]["s"] < w["plan"]["e"] < w["plan"]["t1"] < w["plan"]["t"]
        assert w["od"]["pt"] * w["od"]["rt"] + w["od"]["ps"] * w["od"]["rs"] + w["od"]["pn"] * w["od"]["rn"] == pytest.approx(w["ev"]["g"], abs=3e-5)
        assert w["ev"]["net"] == pytest.approx(w["ev"]["g"] - w["cost"]["rt"], abs=2e-5)
    assert rows["US:S1"]["row"]["od"]["sit"] in ("results", "sell", "sell10") and rows["US:S0"]["row"]["nw"]["ch"] == "official"
    assert rows["US:SPY"]["beta"] == pytest.approx(1) and rows["US:SPY"]["row"]["nw"]["ch"] == "fund"
    # the year's losers: how they would score once the year-end days start (24 December 2026)
    ahead = [x["row"]["ahead"] for i, x in rows.items() if i.startswith("US:") and x["row"]["f"]["r250"] <= -.20]
    assert ahead and all(a["day"] == "2026-12-24" for a in ahead) and not any("ahead" in x["row"] for i, x in rows.items() if i.startswith("HK:"))
    # last year's winners in Hong Kong: about a third
    assert 3 <= sum(x["winner"] for i, x in rows.items() if i.startswith("HK:0")) <= 5


# ------------------------------------------------------------------ the history tables and the research script
def test_history_tables_are_complete():
    assert STATS["days"] == 5 and STATS["target"] == 2 and STATS["stops"] == [1.0, 1.5, 2.0]
    for m, S in STATS["markets"].items():
        for k, t in S["situations"].items():
            assert t["n"] >= 300 and min(t["up"][0], t["dn"][0]) > .7 and t["up"] == sorted(t["up"], reverse=True) and t["dn"] == sorted(t["dn"], reverse=True), (m, k)
            for h in t["h"].values():
                q = np.array(h)
                assert q[:, 0].sum() == pytest.approx(1, abs=1e-3) and (q[:, 2:] >= 0).all() and (q[:, 2:] <= 1).all() and (q[:, 3] + q[:, 4] <= 1 + 1e-4).all(), (m, k)
        for name in ("test_oos", "test_all"):
            assert [b["label"] for b in S[name]] == ["Buy", "Watch", "Avoid", "top10"]
        assert set(S["base"]) == {"normal", "fall3", "fall5", "yearend", "yearend_raw"}
    assert STATS["markets"]["HK"]["test_oos"][0]["n"] == 0                 # Hong Kong never reached a Buy
    assert len(STATS["markets"]["US"]["losers"]) == 13


@pytest.fixture(scope="module")
def research():
    spec = importlib.util.spec_from_file_location("quick_stats", ROOT / "scripts" / "research" / "quick_stats.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_browser_and_research_script_use_the_same_rules(research, tmp_path):
    d = [path(seed=s, year=-.6 + .1 * s, week=-.14 + .02 * s, noise=.008 + .002 * s) for s in range(10)]
    F = call(tmp_path, *[("facts", [{"d": x}]) for x in d])
    L, K, W = (call(tmp_path, *[(fn, [f] + a) for f in F]) for fn, a in (("lowPoints", []), ("stopDist", []), ("isLow", [False])))
    D = {k: np.array([[f[q] for f in F]], np.float64) for k, q in (("r5", "r5"), ("r20", "r20"), ("d20", "d20"), ("rsi", "rsi"))}
    D["near"] = np.array([[f["support"]["gap"] if f["support"] else np.inf for f in F]])
    assert research.low_points(D)[0] == pytest.approx([x["score"] for x in L], abs=1e-6)
    assert research.stop_distance(D)[0] == pytest.approx(K, abs=1e-6)
    assert research.low_flag(D)[0].tolist() == W
    text = (ROOT / "site" / "quickgrade.js").read_text()
    w = research.W
    assert f"PARTS = {{ low: {w['low']}, rise: {w['win'][0] + w['big'][0] + w['ev'][0]}, news: {w['news']}, risk: 30 }}" in text
    assert "win: [20, 0.44, 0.58], big: [15, 0.03, 0.25], avg: [15, 0, 0.006]" in text and (w["win"], w["big"], w["ev"], w["down"]) == ((20, .44, .58), (15, .03, .25), (15, 0.0, .006), (15, .08, .40))
    assert f"P_SURE = {research.CONF}" in text


def test_a_past_trade_is_played_out_as_stated(research):
    """last close 100, a typical day 2: stop 97 (1.5 days), first target 102, second 104; bought at the next open"""
    def trade(bars):
        n = len(bars) + 1
        a = np.array([[100, 100, 100, 100]] + bars + [[100, 100, 100, 100]] * (6 - n), np.float32)
        D = {k: a[:, [i]] for i, k in enumerate("ohlc")} | {"A": np.full((len(a), 1), 2, np.float32)}
        R, code, near = research.play(D, np.full((len(a), 1), 1.5, np.float32))
        return round(float(R[0, 0]), 6), int(code[0, 0]), bool(near[0, 0])
    quiet = [100, 101, 99, 100]
    r = lambda x, e=100: round(x / e - 1, 6)
    assert trade([quiet, [100, 104.5, 99, 104]] + [quiet] * 3) == (r(104), 1, True)              # target reached on day 2
    assert trade([quiet, [100, 101, 96, 98]] + [quiet] * 3) == (r(97), 2, False)                 # stop reached
    assert trade([quiet, [100, 105, 96, 100]] + [quiet] * 3) == (r(97), 2, False)                # both in one day: counted as the stop
    assert trade([quiet, [95, 99, 94, 98]] + [quiet] * 3) == (r(95), 2, False)                   # opens below the stop: sold at that open
    assert trade([quiet, [106, 107, 105, 106]] + [quiet] * 3) == (r(106), 1, True)               # opens above the target: sold at that open
    assert trade([[100, 102.5, 99, 101]] + [quiet] * 3 + [[100, 101, 99, 100.5]]) == (r(100.5), 3, True)     # neither: sold at the close of day 5
    assert trade([[101, 102, 100, 101]] + [quiet] * 4)[0] == r(100, 101)                         # the result counts from the price paid
    assert math.isnan(trade([[96, 97, 95, 96]] + [quiet] * 4)[0]) and math.isnan(trade([[105, 106, 104, 105]] + [quiet] * 4)[0])       # opens beyond a level: no trade


def test_model_rank_is_reported_by_its_own_test(tmp_path):
    passed = {"weights": {"1": 0, "3": 2.9, "5": 0}, "tests": {"3": {"top_decile": {"net_mean": .0035, "net_se": .0014}}}}
    failed = {"weights": {"1": 1.5, "3": 3.2, "5": 2.6}, "tests": {h: {"top_decile": {"net_mean": -.003, "net_se": .001}} for h in "135"}}
    ok, no, none = call(tmp_path, ("modelEvidence", [passed]), ("modelEvidence", [failed]), ("modelEvidence", [None]))
    assert ok["ok"] and ok["z"] == pytest.approx(2.5) and ok["confidence"] == pytest.approx(NormalDist().cdf(2.5), abs=1e-6)
    assert not no["ok"] and no["z"] == pytest.approx(-3.0) and not none["ok"] and none["z"] is None
