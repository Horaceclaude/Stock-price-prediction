"""The quick-trade score (site/quickgrade.js, scripts/quick_grades.js, scripts/research/quick_stats.py): "is now a good moment
for a trade of up to one week?"
- five parts that only add points: moment 30, strength 20, odds 25, news 10, safety 15, together exactly 100;
- every measure is worked out again here from the price bars, with dividends added back;
- the label comes only from the score (Buy 65-100, Watch 60-64, Avoid 0-59), so a higher score never has a worse label;
- the three limits: 64 when a Buy condition fails, 59 for bad news confirmed by the price, 49 when it can't be traded sensibly;
- the average result is a plain sum of measured steps, and the chances of every ending add up to that average;
- the targets and the stop sit on prices the exchange accepts, and the position size risks no more than the set share;
- official news: only the last 5 trading days count, a filing after 16:00 belongs to the next trading day;
- the nightly build stores rows from which a page gets exactly the same score;
- the browser and the research script (12 years of history) use the same rules.
Needs Node.js (present on GitHub's runners); skipped where it is missing."""
import datetime as dt
import importlib.util
import json
import math
import re
import subprocess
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
         "short_term": {"spread": spread, "fees_per_side": fees, "quick_score": {"score": 60}, "next_results_date": "2027-06-30", "results_in_trading_days": 120}}
    r.update(kw)
    return r


def market(left=7, r5=0.0, day_="2026-12-22"):
    return {"day": day_, "r5": r5, "left": left, "state": "?", "size": [.016, .016, .017]}         # size: how much its average stock moves a day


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
def test_the_calendar_rules_give_every_official_day():
    """The days after 2027 are worked out: the same rules must give every official holiday and half day of 2022 to 2027."""
    js = """const C = require('./scripts/make_calendar.js'), S = require('./site/calendar.js'), bad = C.check();
    for (const m of ['HK', 'US']) for (let y = 2028; y <= 2045; y++) { const [a, b] = C.both(m, y); a.forEach((d) => S.holiday(d, m) || bad.push(m + d)); b.forEach((d) => S.half(d, m) || bad.push(m + d)); }
    // the past half days of the charts' five years
    for (const m of ['HK', 'US']) for (let y = 2021; y <= 2026; y++) for (let t = Math.max(Date.UTC(y, 0, 1), Date.UTC(2021, 11, 1)); t < Date.UTC(y + 1, 0, 1); t += 864e5) {
      const d = new Date(t).toISOString().slice(0, 10); if (S.half(d, m) !== C.both(m, y)[1].includes(d)) bad.push(m + d); }
    console.log(JSON.stringify(bad))"""
    assert json.loads(subprocess.run(["node", "-e", js], cwd=ROOT, capture_output=True, text=True, check=True).stdout) == []


def test_trading_days_left_in_the_year(tmp_path):
    q = [("2026-12-21", "US", 7), ("2026-12-22", "US", 6), ("2026-12-24", "US", 4), ("2026-12-31", "US", 0), ("2026-12-22", "HK", 6), ("2026-12-24", "HK", 4),
         ("2027-12-22", "US", 6), ("2022-12-23", "US", 4), ("2022-12-23", "HK", 3)]             # Christmas on a Saturday (2027) and on a Sunday (2022)
    assert call(tmp_path, *[("leftInYear", [day(a), m]) for a, m, _ in q]) == [w for *_, w in q]
    a, b = call(tmp_path, ("tradingDay", [day("2026-12-22"), 6, "US"]), ("tradingDay", [day("2026-12-24"), 1, "HK"]))
    assert iso(a) == "2026-12-31" and iso(b) == "2026-12-28"          # exit day of a trade signalled on Dec 22; HK skips the holiday
    w = [(-.05, 3, "fall5"), (-.049, 3, "fall3"), (-.03, 20, "fall3"), (-.029, 9, "yearend"), (.01, 10, "normal")]
    assert call(tmp_path, *[("stateOf", [r, n]) for r, n, _ in w]) == [x for *_, x in w]


# ------------------------------------------------------------------ official news
def test_only_the_last_five_trading_days_of_official_news_count(tmp_path):
    t = trading_days("2026-12-22", 40)                              # December 15, 16, 17, 18, 21, 22: news counts after the close of the 15th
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
    # December 24 is a half day: 13:00 in New York, 12:00 in Hong Kong. A paper after that is not in that day's price yet
    half = [*trading_days("2026-12-23", 30), day("2026-12-24")]
    at = lambda h, m: ("official", [[f("2026-12-24", "results", h)], half, True, [], m])
    us1, us2, hk1, hk2 = call(tmp_path, at("12:50", "US"), at("13:10", "US"), at("11:50", "HK"), at("12:40", "HK"))
    assert us1["results"] and hk1["results"] and not us1["pending"] and not hk1["pending"]
    assert us2["pending"] and hk2["pending"] and not us2["results"] and not hk2["results"]


# ------------------------------------------------------------------ is now a good moment?
def ref_moment(x, o):
    """the points of the moment, written again from the rules in docs/QUICK_TRADE_GRADE.md"""
    trend, up = x["above200"] and x["trend50"], x["brk"]["on"]
    dip = 20 * clip01((20 - x["rsi2"]) / 15) * clip01(((o["rs"] or 0) - .5) / .4) * trend
    good = o["results"] and x["r5"] >= .05 and o["market"] == "HK"
    ran = max(clip01((x["r5"] - .05) / .10), clip01((x["rsi"] - 70) / 15) * (x["r20"] >= .02))      # a high RSI counts only with a real rise
    p = 10 + max(dip, 5 * o["low"] / 30) - (0 if up or good else 10 * ran)
    if up:
        p = max(p, 15 + 5 * clip01((x["brk"]["vr"] - 1.5) / 1.5))
    if good:
        p = max(p, 28)
    if o["market"] == "US" and o["left"] <= 4 and x["r250"] <= -.20:
        p = max(p, 10 + 20 * (1 - ran))                      # one that has already run up has less of the rebound left
    return min(30, max(0, p))


FLAT = {"r5": 0, "r20": 0, "rsi": 50, "rsi2": 50, "r250": .1, "above200": True, "trend50": True, "brk": {"on": False, "vr": 1}, "top": False}
NO_NEWS = {"results": None, "bad": None, "shares": None}


def moment(tmp_path, *cases):
    """cases: (facts, options) -> (kind of moment, points)"""
    full = [({**FLAT, **x}, {"market": "US", "fund": False, "left": 60, "rs": .8, "low": 0, "results": False, "state": "normal", **o}) for x, o in cases]
    news = [{**NO_NEWS, "results": {"d": "x"} if o["results"] else None, **o.get("news", {})} for _, o in full]
    sets = call(tmp_path, *[("setups", [x, {**o, "news": n}]) for (x, o), n in zip(full, news)])
    parts = call(tmp_path, *[("momentPart", [x, {**o, "set": q}, o["low"]]) for (x, o), q in zip(full, sets)])
    sits = call(tmp_path, *[("situation", [{"x": x, "fund": o["fund"], "state": o["state"], "due": o.get("due"), "news": n, "set": q}]) for (x, o), n, q in zip(full, news, sets)])
    return full, sets, parts, sits


def test_points_of_the_moment(tmp_path):
    cases = [({}, {}), ({"rsi2": 3}, {"rs": .95}), ({"rsi2": 10}, {"rs": .7}), ({"rsi2": 3, "trend50": False}, {"rs": .95}), ({"rsi2": 3}, {"rs": None}), ({"rsi2": 4}, {"rs": .55, "low": 24}),
             ({"r5": .08}, {}), ({"r5": .30, "rsi": 90}, {}), ({"rsi": 76, "r20": .02}, {}), ({"r5": .12, "brk": {"on": True, "vr": 2}}, {}), ({"brk": {"on": True, "vr": 5}}, {}),
             ({"r5": .06}, {"results": True, "market": "HK"}), ({"r5": .06}, {"results": True}), ({"r250": -.3}, {"left": 4}), ({"r250": -.3}, {"left": 5}), ({"r250": -.3}, {"left": 4, "market": "HK"}), ({}, {"low": 30}),
             ({"r250": -.3, "r5": .10}, {"left": 4}), ({"r250": -.3, "rsi": 76, "r20": .1}, {"left": 4}), ({"r250": -.3, "r5": .20}, {"left": 4}), ({"r250": -.3, "r5": .05, "rsi": 70, "r20": .1}, {"left": 4}),
             ({"rsi": 99.9, "r20": .019}, {})]                           # a money-market fund: it only creeps up
    full, _, parts, _ = moment(tmp_path, *cases)
    for (x, o), p in zip(full, parts):
        assert p["score"] == pytest.approx(ref_moment(x, o)), (x, o)
        assert 0 <= p["score"] <= 30 and p["parts"]["usual"] == 10 and min(p["parts"]["dip"], p["parts"]["low"]) == 0
    got = [round(p["score"], 6) for p in parts]
    assert got[0] == 10 and got[1] == 30 and got[7] == 0 and got[13] == 30 and got[14] == got[15] == 10 and got[16] == 15 and got[-1] == 10      # an ordinary day; a deep dip in a very strong stock; run away; year-end loser
    assert parts[9]["lift"][0] == "break" and parts[11]["lift"] == ["good", 28] and parts[13]["lift"] == ["loser", 30] and parts[12]["lift"] is None
    # a year's loser that has just run up: the bonus fades from 30 to an ordinary day's 10
    assert got[17:21] == [20, 22, 10, 30] and [k for k, _ in (q["lift"] for q in parts[17:21])] == ["loser"] * 4


def test_kind_of_moment_first_match_wins(tmp_path):
    low = {"r5": -.06, "rsi": 40, "r20": -.08}
    want = [("due", {**low}, {"state": "fall5", "due": {"date": "x"}}), ("sell10", {**low, "r5": -.12}, {"state": "fall3"}), ("sell", {}, {"state": "fall3"}), ("results", low, {"results": True, "news": {"bad": {}}}),
            ("newshares", low, {"news": {"bad": {}}}), ("newshares", {**low, "r5": -.12}, {"news": {"shares": {}}}), ("good", {"r5": .06}, {"results": True}), ("none", {"r5": .06}, {"results": True, "news": {"bad": {}}}),
            ("break", {"brk": {"on": True, "vr": 2}, "rsi2": 99}, {}), ("dip", {**low, "rsi2": 4}, {}), ("own5", {**low, "rsi2": 4}, {"rs": .69}), ("own5", {**low, "rsi2": 4, "above200": False}, {}), ("own10", {"r5": -.10}, {}),
            ("own5", {"r5": -.05}, {}), ("slide", {"r5": -.01, "rsi": 29}, {}), ("none", {"r5": -.01}, {}), ("f_sell", {"rsi2": 4}, {"fund": True, "state": "fall5"}), ("f_dip", {"rsi2": 4}, {"fund": True, "rs": .5}),
            ("f_low", {"r5": -.04}, {"fund": True}), ("f_none", {"r5": -.03}, {"fund": True}), ("f_none", {"r5": .06, "brk": {"on": True, "vr": 3}}, {"fund": True, "results": True})]
    full, sets, parts, sits = moment(tmp_path, *[(x, o) for _, x, o in want])
    assert sits == [w for w, *_ in want]
    # the name shown on the card
    kinds = call(tmp_path, *[("setupKind", [x, {**o, "sit": t, "set": q}, p["parts"]["dip"]]) for (x, o), q, p, t in zip(full, sets, parts, sits)])
    assert kinds == ["due", "sell", "sell", "results", "newshares", "newshares", "good", "strong", "break", "dip", "own5", "own5", "own10", "own5", "slide", "strong", "sell", "dip", "slide", "strong", "strong"]
    full, sets, parts, sits = moment(tmp_path, ({"rsi2": 9}, {"rs": .9}), ({"r5": .09}, {}), ({"rsi": 76, "r20": .02}, {}), ({"top": True}, {}), ({"r250": -.4}, {"left": 3, "rs": .1}), ({}, {"rs": .69}),
                                     ({"r250": -.4, "r5": .09}, {"left": 3}), ({"r250": -.4, "r5": .12}, {"left": 3}), ({"r250": -.4, "rsi": 79, "r20": .05}, {"left": 3}))
    kinds = call(tmp_path, *[("setupKind", [x, {**o, "sit": t, "set": q}, p["parts"]["dip"]]) for (x, o), q, p, t in zip(full, sets, parts, sits)])
    assert kinds == ["dipping", "hot", "hot", "high", "loser", "none", "loser", "hot", "hot"]      # a loser that has run up by more than half: named after the jump


def test_facts_behind_the_moment_and_the_strength(tmp_path):
    ds = [path(seed=s, n=300, year=y, noise=v) for s, (y, v) in enumerate([(.5, .01), (-.3, .02), (.05, .006), (.9, .03)])]
    for d, f in zip(ds, call(tmp_path, *[("facts", [{"d": d}]) for d in ds])):
        c, h, v = np.array(d["c"]), np.array(d["h"]), np.array(d["v"], float)
        assert f["rsi2"] == pytest.approx(ref_rsi(c, 2)[-1], abs=1e-6)
        assert f["above200"] == bool(c[-1] > c[-200:].mean()) and f["trend50"] == bool(c[-50:].mean() > c[-200:].mean())
        assert f["mom"] == pytest.approx(c[-22] / c[-253] - 1, abs=1e-12)                 # 12 months, the last one left out
        assert f["top"] == bool(c[-1] >= .97 * h[-250:].max()) and f["brk"]["vr"] == pytest.approx(v[-1] / v[-51:-1].mean())
    short = path(n=200, seed=5)
    (f,) = call(tmp_path, ("facts", [{"d": short}]))
    assert f["mom"] is None and f["r250"] is None                                         # less than a year of prices: strength unknown


def test_a_years_loser_is_decided_at_the_last_full_close(tmp_path):
    """December 28, 2026: one stock moved around -20% all day and its label jumped between Buy and Avoid. The group is the one of the last full close, as in the test"""
    d = {k: list(v) for k, v in path(seed=11, n=300, year=0, noise=.004).items()}
    for k in "chlo":
        d[k][-251] = d[k][-252] = 100.0
    for last, before, partial, want in ((79.9, 80.3, True, False), (80.3, 79.9, True, True), (79.9, 80.3, False, True), (80.3, 79.9, False, False)):
        for k in "chlo":
            d[k][-2], d[k][-1] = before, last
        (f,) = call(tmp_path, ("facts", [{"d": d, "partial": partial}]))
        assert f["r250"] == pytest.approx(last / 100 - 1) and f["y250"] == pytest.approx((before if partial else last) / 100 - 1)
        (s,) = call(tmp_path, ("setups", [f, {"market": "US", "fund": False, "left": 3, "rs": .1, "news": NO_NEWS}]))
        assert s["loser"] is want, (last, before, partial)


def test_looking_ahead_at_an_unchanged_price(tmp_path):
    """facts() with P.flat: the changes over 5, 20 and 250 days as if the price stayed where it is on those trading days"""
    ahead = [day("2026-12-23"), day("2026-12-24")]
    for d, div in ((path(seed=8, n=300, year=-.4, week=.12, noise=.02), []), (path(seed=9, n=300, year=.3, week=-.08), [[day("2026-12-18"), .8]])):
        longer = {k: v + (ahead if k == "t" else [v[-1]] * 2 if k == "v" else [d["c"][-1]] * 2) for k, v in d.items()}
        now, flat, real = call(tmp_path, ("facts", [{"d": d, "div": div}]), ("facts", [{"d": d, "div": div, "flat": ahead}]), ("facts", [{"d": longer, "div": div}]))
        for k in ("r5", "r20", "r250", "close", "day"):
            assert flat[k] == pytest.approx(real[k], abs=1e-12), k
        assert flat["r5"] != pytest.approx(now["r5"], abs=1e-4) and flat["days"] == longer["t"] and not flat["brk"]["on"]
        assert all(flat[k] == now[k] for k in ("atr", "rsi", "rsi2", "s20", "s50", "s200", "support", "mom", "turnover"))     # these stay as they are today


def test_a_breakout_needs_a_quiet_spell_a_new_high_and_volume(tmp_path):
    def bars(last=106.0, vol=3.0, quiet=True):
        rng = np.random.default_rng(3)
        c = 100 + rng.normal(0, 2.5, 300)
        c[-31:-1] = 101 + (.3 * (-1.0) ** np.arange(30) if quiet else rng.normal(0, 2.5, 30))
        c[-1] = last
        h, l = c * 1.004, c * .996
        h[-60:-1] = np.minimum(h[-60:-1], 104)
        return {"t": trading_days("2026-12-22", 300), "o": list(c), "h": list(h), "l": list(l), "c": list(c), "v": [1e6] * 299 + [vol * 1e6]}
    yes, small, low_, loud = [f["brk"] for f in call(tmp_path, *[("facts", [{"d": d}]) for d in (bars(), bars(vol=1.4), bars(last=103), bars(quiet=False))])]
    assert yes["on"] and yes["vr"] == pytest.approx(3) and not small["on"] and not low_["on"] and not loud["on"]


def test_strength_points(tmp_path):
    a, b, c, d = call(tmp_path, ("strengthPart", [FLAT, .9]), ("strengthPart", [{**FLAT, "above200": False}, .5]), ("strengthPart", [{**FLAT, "trend50": False, "above200": False}, None]), ("strengthPart", [FLAT, 1]))
    assert a["score"] == pytest.approx(14 * .9 + 6) and b["score"] == pytest.approx(7 + 3) and c["score"] == 0 and d["score"] == 20


# ------------------------------------------------------------------ the average result and the chances
@pytest.mark.parametrize("m", ["US", "HK"])
def test_average_result_is_the_sum_of_measured_steps(m, tmp_path):
    S = STATS["markets"][m]
    B, E = S["base"], S["effects"]
    fixed = S["gap"] + S["plan"]
    x = {"r5": -.06, "rsi": 28, "r20": -.16, "r250": -.35, "atrPct": .05}
    on = lambda *k: {"trend": True, "bad": False, "good": False, "brk": False, "dip": False, "loser": False, "hot": False, "high": False, **{q: True for q in k}}      # noqa: E731
    o = dict(x=x, fund=False, market=m, state="normal", sit="own5", left=4, rank=.6, rs=.5, set=on())
    e = lambda **k: ("expected", [f"@{m}", {**o, **k}])                                                                                                            # noqa: E731
    plain, dip, loser, rank_low, rank_high, strong, bad, fund, nobeta, year = call(
        tmp_path, e(), e(sit="dip", set=on("dip")), e(set=on("loser")), e(rank=.2), e(rank=.95), e(rs=.95), e(sit="newshares", set=on("bad")), e(fund=True, beta=.4, sit="f_low"), e(fund=True, beta=None, sit="f_low"), e(state="yearend"))
    base, A = B["normal"][0] + fixed, x["atrPct"]                    # a sign's effect is in typical days: × the stock's typical day's move
    se = lambda *signs: math.sqrt(B["normal"][1] ** 2 + S["gap_se"] ** 2 + sum((v[1] * A) ** 2 for v in signs))        # the measured errors, not shrunk  # noqa: E731
    assert plain["gross"] == pytest.approx(base + A * E["own5"][0], abs=1e-12) and plain["se"] == pytest.approx(se(E["own5"])) and plain["usual"] is None
    assert dip["gross"] == pytest.approx(base + A * E["dip"][0]) and dip["se"] == pytest.approx(se(E["dip"]))
    assert loser["gross"] == pytest.approx(base + A * (E["own5"][0] + E.get("loser", [0])[0]))
    assert rank_low["gross"] == pytest.approx(base + A * (E["own5"][0] + E["rank_low"][0])) and rank_high["gross"] == pytest.approx(base + A * (E["own5"][0] + E["rank_high"][0]))
    assert strong["gross"] == pytest.approx(base + A * (E["own5"][0] + E["strong"][0])) and bad["gross"] == pytest.approx(base + A * E["newshares"][0])
    # the year-end rebound fades in a straight line as the price runs up: half of it is left at +10% in 5 days, nothing from +15% or RSI 85
    half, gone, late = call(tmp_path, *[("expected", [f"@{m}", {**o, "sit": "none", "x": {**x, **q}, "set": on("loser")}]) for q in ({"r5": .10}, {"r5": .15}, {"r5": 0, "rsi": 85, "r20": .02})])
    L = E.get("loser", [0, 0])
    assert half["gross"] == pytest.approx(base + .5 * A * L[0]) and half["se"] == pytest.approx(math.hypot(se(), .5 * A * L[1]))
    assert gone["gross"] == pytest.approx(base) == pytest.approx(late["gross"]) and gone["se"] == pytest.approx(se()) and not any(k == "loser" for k, _ in gone["steps"])
    calm = call(tmp_path, ("expected", [f"@{m}", {**o, "x": {**x, "atrPct": .02}, "sit": "dip", "set": on("dip")}]))[0]
    assert dip["gross"] - base == pytest.approx(2.5 * (calm["gross"] - base))        # a stock that is 2.5 times as jumpy: 2.5 times the effect
    assert fund["gross"] == pytest.approx(.4 * B["normal"][0] + S["plan"]) and fund["se"] == pytest.approx(math.hypot(.4 * B["normal"][1], S["gap_se"]))     # a fund moves with its index by its beta
    assert nobeta["gross"] == pytest.approx(S["plan"])               # unknown beta: nothing is assumed
    assert year["gross"] == pytest.approx(B["yearend"][0] + fixed + A * E["own5"][0]) and year["usual"] == pytest.approx([plain["gross"], plain["se"]])      # the ordinary week is kept for the certainty
    for q in (plain, dip, loser, rank_low, strong, bad, fund, year):
        assert sum(v for _, v in q["steps"]) == pytest.approx(q["gross"], abs=1e-12)


def test_a_calm_stock_is_never_credited_with_more_than_a_part_of_its_typical_day(tmp_path):
    """0.6 of a typical day's move: the calmest stocks' real best in the market's best weeks was 0.57"""
    x = {"r5": 0, "rsi": 50, "r20": 0, "r250": .1}
    o = dict(fund=False, market="HK", state="yearend", sit="none", left=6, rank=.6, rs=.5, set={})
    calm, usual = call(tmp_path, ("expected", ["@HK", {**o, "x": {**x, "atrPct": .004}}]), ("expected", ["@HK", {**o, "x": {**x, "atrPct": .02}}]))
    assert calm["gross"] == pytest.approx(.6 * .004) and calm["steps"][-1][0] == "calm" and calm["steps"][-1][1] < 0 and sum(v for _, v in calm["steps"]) == pytest.approx(calm["gross"], abs=1e-12)
    assert usual["gross"] > calm["gross"] and usual["steps"][-1][0] == "plan"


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
def test_the_most_points_add_up_to_exactly_100(tmp_path):
    P, M, S, O, N, F = call(tmp_path, *[(k, []) for k in ("PARTS", "MOMENT", "STRENGTH", "ODDS", "NEWS", "SAFETY")])
    assert P == {"moment": 30, "strength": 20, "odds": 20, "news": 10, "safety": 20} and sum(P.values()) == 100
    assert M["usual"] + M["dip"] == P["moment"] == M["loser"] and sum(S.values()) == P["strength"] and sum(q[0] for q in O.values()) == P["odds"]
    assert N["neutral"] * 2 == N["most"] == P["news"] and F["sudden"][0] + F["support"] + F["due"] + F["turnover"] == P["safety"]


GRID = [0, 0.0005, 0.001, 0.002, 0.003, 0.004, 0.006, 0.01, 0.015, 0.02, 0.03]


def test_score_labels_and_caps(tmp_path):
    ranges = call(tmp_path, *[("label", [s]) for s in (0, 59, 60, 64, 65, 100, None)])
    assert ranges == ["Avoid", "Avoid", "Watch", "Watch", "Buy", "Buy", None]
    c = {"moment": 26.0, "strength": 17.5, "news": 5.0, "safety": 13.0, "gross": .0035, "se": .001, "usual": None, "gain": [.52 - 4 * q for q in GRID], "hard": [], "gates": []}
    good, danger, both, gated, hard, unsure, season, loses, dear = call(
        tmp_path, ("finish", [c, {"roundTrip": .001}]), ("finish", [{**c, "danger": ["bad"], "gates": ["x"]}, {"roundTrip": .001}]), ("finish", [{**c, "danger": ["bad"], "hard": ["x"]}, {"roundTrip": .001}]), ("finish", [{**c, "gates": ["x"]}, {"roundTrip": .001}]), ("finish", [{**c, "hard": ["x"]}, {"roundTrip": .001}]), ("finish", [{**c, "se": .003}, {"roundTrip": .001}]),
        ("finish", [{**c, "usual": [.0025, .003]}, {"roundTrip": .001}]), ("finish", [{**c, "gross": .0005}, {"roundTrip": .001}]), ("finish", [c, {"roundTrip": .003}]))
    win = .52 - 4 * .001
    odds = 10 * clip01((win - .44) / .12) + 10 * clip01((.0025 + .003) / .007)
    assert good["points"]["odds"] == pytest.approx(odds, abs=.00501) and good["score"] == math.floor(26 + 17.5 + odds + 5 + 13 + .5) and good["label"] == "Buy" and good["cap"] is None and not good["gates"]
    assert good["conf"] == pytest.approx(NormalDist().cdf(.0025 / .001), abs=1e-6) and good["sum"] == pytest.approx(sum(good["points"].values()), abs=1e-9)
    assert gated["score"] == 64 and gated["raw"] == good["raw"] and gated["label"] == "Watch" and gated["cap"] == 64          # one Buy condition fails
    assert danger["score"] == 59 == danger["cap"] and danger["label"] == "Avoid" and danger["raw"] == good["raw"] and danger["gates"] == ["bad", "x"] and both["score"] == 49     # real bad news; the strictest limit counts
    risky, worst = call(tmp_path, ("finish", [{**c, "risk": ["drop"], "danger": ["bad"], "gates": ["x"]}, {"roundTrip": .001}]), ("finish", [{**c, "risk": ["drop"], "hard": ["y"]}, {"roundTrip": .001}]))
    assert risky["score"] == 59 == risky["cap"] and risky["label"] == "Avoid" and risky["gates"] == ["drop", "bad", "x"] and worst["score"] == 49             # a sudden drop is too likely: not even a Watch
    assert hard["score"] == 49 and hard["label"] == "Avoid" and hard["cap"] == 49                                              # can't be traded sensibly
    assert unsure["score"] == 64 and unsure["conf"] < .95 and len(unsure["gates"]) == 1                                        # fewer than 95 in 100
    # at the turn of the year we must be sure with an ordinary week's average too: the lower certainty counts, and the page can show both
    assert season["score"] == 64 and season["seasonal"] and season["conf"] == pytest.approx(NormalDist().cdf(.0015 / .003), abs=1e-6) and season["usual"] == pytest.approx(.0015) and good["usual"] is None
    # the page names what an ordinary week would give without the losers' rebound; the label doesn't use it. Under 1% is never "0%"
    loser, sure0 = call(tmp_path, ("finish", [{**c, "usual": [.0025, .003, .0012]}, {"roundTrip": .001}]), ("finish", [{**c, "usual": [-.009, .003]}, {"roundTrip": .001}]))
    assert loser["plain"] == pytest.approx(.0002) and season["plain"] is None and {k: v for k, v in loser.items() if k != "plain"} == {k: v for k, v in season.items() if k != "plain"}
    assert "less than 1% sure" in sure0["gates"][-1] and "counted with an ordinary week for the whole market" in sure0["gates"][-1] and "ordinary week" not in unsure["gates"][0]
    assert loses["score"] <= 64 and loses["label"] != "Buy" and "−0.05%" in loses["gates"][-1]                                # loses money on average: never a Buy
    # a kind of moment that has earned the label (buy: what its past Buys made before costs) needs no other proof, only costs below that
    earned, cheap, over = call(tmp_path, ("finish", [{**c, "se": .003, "buy": .0036}, {"roundTrip": .001}]), ("finish", [{**c, "gross": .0005, "buy": .0036}, {"roundTrip": .001}]), ("finish", [{**c, "buy": .0036}, {"roundTrip": .0036}]))
    assert earned["label"] == "Buy" and earned["raw"] == unsure["raw"] and not earned["gates"] and cheap["raw"] == loses["raw"] and not any("costs" in t for t in cheap["gates"])
    assert over["score"] <= 64 and over["label"] != "Buy" and "more than what past Buys made on average" in over["gates"][-1] and "+0.36%" in over["gates"][-1]
    assert dear["net"] == pytest.approx(.0005) and dear["win"] == pytest.approx(.52 - 4 * .003) and dear["raw"] < good["raw"]


OLD_WORD = "No tested gain after costs"                       # what a Watch was called in Hong Kong from December 24 to 28, 2026


def test_each_market_must_earn_a_buy_and_a_weak_watch_says_so(tmp_path):
    """Buy is used only where such scores made money after costs in years kept out of its averages; a Watch that made none stands beside a warning."""
    t = lambda label, n, net: {"label": label, "n": n, "net": net}      # noqa: E731
    W, on, off = {"label": "Watch", "n": 70_000, "net": .0022}, {"other": {"ok": True}, "fund": {"ok": False}}, {"other": {"ok": False}, "yearend": {"ok": False}}
    got = call(tmp_path, *[("unearned", [s]) for s in (
        {"test_oos": [W], "kinds": on}, {"test_oos": [{**W, "net": -.0020}], "kinds": off}, {"test_oos": [W], "kinds": off}, {"test_oos": [{**W, "n": 299}], "kinds": on}, {"test_oos": []}, {}, "@US", "@HK")])
    assert got[:6] == [[], ["Buy", "Watch"], ["Buy"], ["Watch"], ["Buy", "Watch"], ["Buy", "Watch"]]
    # the real tables: the rule gives what their own numbers say
    for m, no in (("US", got[6]), ("HK", got[7])):
        S = STATS["markets"][m]
        w = next(x for x in S["test_oos"] if x["label"] == "Watch")
        assert ("Watch" in no) == (w["n"] < 300 or w["net"] <= 0) and ("Buy" in no) == (not any(k["ok"] for k in S["kinds"].values())), m
    names = call(tmp_path, *[("label", [s, no]) for no in ([], ["Buy", "Watch"], ["Buy"], None) for s in (59, 60, 64, 65, None)])
    assert names == ["Avoid", "Watch", "Watch", "Buy", None] + ["Avoid", "Watch", "Watch", "Watch", None] * 2 + ["Avoid", "Watch", "Watch", "Buy", None]
    c = {"moment": 26.0, "strength": 17.5, "news": 5.0, "safety": 13.0, "gross": .0035, "se": .001, "usual": None, "gain": [.52 - 4 * q for q in GRID], "hard": [], "gates": []}
    a, b = call(tmp_path, ("finish", [c, {"roundTrip": .001}]), ("finish", [{**c, "no": ["Buy", "Watch"]}, {"roundTrip": .001}]))
    assert a["label"] == "Buy" and b["label"] == "Watch" and {**a, "label": 0} == {**b, "label": 0}
    # the note: "not proven" with the numbers of the market's own table behind it, none where Watch is earned
    hk, us, flat, few, none = call(tmp_path, *[("warning", [s, "Hong Kong"]) for s in ("@HK", "@US", {"last": "2026-12-22", "test_oos": [t("Watch", 5000, -.00001)]}, {"test_oos": [t("Watch", 200, .01)]}, None)])
    w = next(x for x in STATS["markets"]["HK"]["test_oos"] if x["label"] == "Watch")
    assert w["net"] < 0 and hk[0] == "not proven in Hong Kong" and f"ended at −{-100 * w['net']:.2f}% on average" in hk[1] and ("too close to zero to call it a loss" in hk[1]) == (w["net_t"] > -2) and f"{w['n']:,} trades, 2020–2026" in hk[1] and us is None
    assert flat[0] == "not proven in Hong Kong" and "made nothing" in flat[1] and few[0] == none[0] == "too few past trades in Hong Kong"
    assert call(tmp_path, ("monotonic", [[{"score": 75, "label": "Watch"}, {"score": 69, "label": "Watch"}, {"score": 40, "label": "Avoid"}]]), ("monotonic", [[{"score": 69, "label": "Avoid"}, {"score": 62, "label": "Watch"}]]))[0] == []


def test_older_files_still_show_a_watch():
    """The live file of the day before and the fixed updates of the day may still carry the older word."""
    code = f"""global.window = {{}}; const LS = require({json.dumps(str(ROOT / 'site' / 'livescore.js'))}), Q = require({json.dumps(str(ROOT / 'site' / 'quickgrade.js'))});
      const g = {{ history: {{ markets: {{ HK: {json.dumps({k: STATS['markets']['HK'][k] for k in ('test_oos', 'last')})}, US: {json.dumps({k: STATS['markets']['US'][k] for k in ('test_oos', 'last')})} }} }}, rows: {{ 'HK:1': {{ g: 64, v: Q.UNPROVEN }}, 'HK:2': {{ g: 40, v: 'Avoid' }} }}, market: {{}} }};
      const d = {{ HK: {{ rows: {{ 'HK:1': {{ g: 66, v: Q.UNPROVEN }} }}, snaps: {{ lunch: {{ counts: {{ Buy: 0, Watch: 0, [Q.UNPROVEN]: 98, Avoid: 462 }} }} }} }} }}; LS._set(g, d);
      console.log(JSON.stringify([g.rows['HK:1'].v, g.rows['HK:2'].v, d.HK.rows['HK:1'].v, d.HK.snaps.lunch.counts, LS.pill('Watch', 'HK'), LS.pill('Watch', 'US'), LS.pill('Avoid', 'HK')]))"""
    a, b, c, n, hk, us, low = json.loads(subprocess.run([NODE, "-e", code], check=True, capture_output=True, text=True, timeout=30).stdout)
    assert [a, b, c] == ["Watch", "Avoid", "Watch"] and n == {"Buy": 0, "Watch": 98, "Avoid": 462}
    # one average of a whole market is no stock's own number: a list shows the label alone, the numbers are in its title
    text = lambda h: re.sub(r"<[^>]*>", "", h)                       # noqa: E731
    assert text(hk) == text(us) == "Watch" and text(low) == "Avoid" and f"{next(x['n'] for x in STATS['markets']['HK']['test_oos'] if x['label'] == 'Watch'):,} trades" in hk and "title" not in us + low and OLD_WORD not in hk


def test_where_no_score_earns_a_buy_the_reason_is_not_the_number(tmp_path):
    """Hong Kong, Dec 24, 2026: "it scores 67; at least 70 is needed" (the line at that time), but 70 would not have been a Buy there either. The text follows the evidence table."""
    c = {"moment": 12.0, "strength": 17.5, "news": 5.0, "safety": 13.0, "gross": .0035, "se": .001, "usual": None, "gain": [.52 - 4 * q for q in GRID], "hard": [], "gates": []}
    cost = {"roundTrip": .001}
    us, hk, watch, unnamed, limited = call(tmp_path, ("finish", [{**c, "no": [], "m": "US"}, cost]), ("finish", [{**c, "no": ["Buy", "Watch"], "m": "HK"}, cost]), ("finish", [{**c, "no": ["Watch"], "m": "HK"}, cost]),
                                           ("finish", [{**c, "no": ["Buy"]}, cost]), ("finish", [{**c, "no": ["Buy", "Watch"], "m": "HK", "gates": ["x"], "moment": 26.0}, cost]))
    assert 60 <= us["score"] < 65 and hk["points"] == us["points"] and hk["score"] == us["score"] and hk["label"] != "Buy" and us["label"] == "Watch"
    assert "at least 65 is needed" in us["gates"][0] and "at least 65 is needed" in watch["gates"][0]
    assert len(hk["gates"]) == 1 and "65" not in hk["gates"][0].replace(f"scores {hk['raw']}", "").replace(f"score {hk['raw']}", "")
    assert f"it scores {hk['raw']}, but in Hong Kong no score gives a Buy for now: past trades with high scores made no reliable gain after costs" in hk["gates"][0]
    assert "no score earns a Buy label in Hong Kong at present" in hk["gates"][0] and "in this market no score gives a Buy" in unnamed["gates"][0]
    assert limited["gates"] == ["x"]                                                             # a broken Buy condition stays the reason


def test_the_box_good_for_both_never_shows_an_avoid(tmp_path):
    """A stock with a Buy for 1 year can be an Avoid for a quick trade: the box leaves it out, unless the reader asked for that label."""
    cases = [[y, v, lab] for y in ("Strong Buy", "Buy", "Hold", "Reduce", "Avoid", "") for v in ("Buy", "Watch", "Avoid") for lab in ("ALL", "Avoid")]
    got = js("audit", {"goodboth": cases}, tmp_path)["goodboth"]
    assert got == [y in ("Strong Buy", "Buy") and not (v == "Avoid" and lab == "ALL") for y, v, lab in cases] and any(got) and not all(got)


def test_the_card_says_what_a_label_is_worth(tmp_path):
    H = {m: {x["label"]: x for x in STATS["markets"][m]["test_oos"]} for m in ("US", "HK")}
    pc = lambda x, d=2: f"{x * 100:+.{d}f}%".replace("-", "−")      # noqa: E731
    g = {"score": 64, "raw": 82, "cap": 64, "gates": ["x"], "hard": [], "points": {}, "label": "Watch", "net": .00843, "usual": .0005}
    row = {"state": "yearend", "lift": None, "ev": {"st": [["market", .00836]]}, "kind": None, "rec": "other"}
    hk, us, low, buy, year = js("audit", {"card": [
        {"m": "HK", "g": g, "row": {**row, "f": {"r250": -.24}}, "sc": {"score": 39.1, "rating": "Reduce"}}, {"m": "US", "sc": {"score": 64.1, "rating": "Buy"}, "g": {**g, "score": 63, "raw": 63, "cap": None, "gates": [], "label": "Watch"}, "row": {**row, "state": "other"}},
        {"m": "HK", "sc": {"score": 39.1, "rating": "Reduce"}, "g": {**g, "score": 40, "raw": 40, "cap": None, "gates": [], "label": "Avoid"}, "row": row}, {"m": "US", "g": {**g, "score": 72, "raw": 72, "cap": None, "gates": [], "label": "Buy"}, "row": row},
        {"m": "US", "g": g, "row": {**row, "kind": "loser", "rec": "yearend", "f": {"r250": -.24}}, "sc": {"score": 39.1, "rating": "Reduce"}}]}, tmp_path)["card"]
    assert all(x["known"] for x in (hk, us, low, buy))
    # Hong Kong: the reason for the limit first, then the record of the range, then how much of the result is the time of year
    past = STATS["markets"]["HK"]["kinds"]["other"]["now"]
    assert "82" in hk["head"] and "64" in hk["head"] and pc(past["net"]) in hk["head"] and f"{past['n']:,}" in hk["head"] and "no Buy" in hk["head"]
    assert "−0.20%" not in hk["pill"].split(">", 1)[1].split("<")[0] and "not proven in Hong Kong" in hk["pill"]
    assert pc(H["HK"]["60-64"]["net"]) in hk["record"] and f"{H['HK']['60-64']['n']:,}" in hk["record"] and pc(H["HK"]["all"]["net"]) in hk["record"] and pc(abs(H["HK"]["60-64"]["extra"]))[1:] in hk["record"]
    assert "+0.84%" in hk["year"] and "+0.05%" in hk["year"] and "28 of 39 years" in hk["year"]
    assert pc(H["US"]["60-64"]["net"]) in us["record"] and pc(H["US"]["all"]["net"]) in us["record"] and ("rose more than the average" in us["record"]) == (H["US"]["Buy"]["n"] > 0) and us["year"] == ""
    # the year-end Buys lost their label on December 30, 2026: the page of such a share says why, with the numbers of the table
    lost = STATS["markets"]["US"]["kinds"]["yearend"]
    assert not lost["ok"] and "82" in year["head"] and "64" in year["head"] and pc(lost["now"]["net"]) in year["head"] and f"only {len(lost['now']['strict']['rows'])} year ends" in year["head"] and "never looked at" in year["head"]
    # a Buy names both of its records: the years nobody had looked at, and the years since 2018
    K = STATS["markets"]["US"]["kinds"]["other"]
    assert "Every Buy condition is met" in buy["head"] and pc(K["old"]["net"]) in buy["head"] and pc(K["now"]["net"]) in buy["head"] and "2000–2014" in buy["head"]
    # the same label on days like today's stands apart from ordinary weeks, each with its own number of trades
    ph = H["HK"]["Watch"]["by_state"]
    assert all(pc(ph[k][2]) in hk["record"] and f"{ph[k][0]:,}" in hk["record"] for k in ("yearend", "normal")) and "lost after costs" in hk["record"] and pc(ph["fall5"][2]) not in hk["record"]
    assert sum(x[0] for x in ph.values()) == H["HK"]["Watch"]["n"] == sum(x[0] for x in H["HK"]["Watch"]["by_year"].values())
    assert abs(sum(x[0] * x[2] for x in ph.values()) / H["HK"]["Watch"]["n"] - H["HK"]["Watch"]["net"]) < 1e-6 and abs(H["HK"]["Watch"]["gross"] - H["HK"]["Watch"]["net"] - .0039) < 2e-4
    assert "Watch" in us["pill"] and "not proven" not in us["pill"]
    # two horizons: the text comes for a good quick-trade score beside a weak 1-year rating, and only then
    assert "39/100, Reduce" in hk["two"] and "bounce" not in hk["two"] and "39/100, Reduce" in year["two"] and "lost 24%" in year["two"] and "bounce" in year["two"]          # the rebound was found for the US losers of the year only
    assert us["two"] == low["two"] == buy["two"] == ""


def as_if_earned(*kinds):
    """the real tables, but as if these kinds of US moments had earned the Buy label too (the year's losers have not)"""
    S = json.loads(json.dumps(STATS))
    for k in kinds:
        S["markets"]["US"]["kinds"][k].update(ok=True, old=S["markets"]["US"]["kinds"]["other"]["old"])
    return S


def test_a_buy_needs_a_proof_that_counts_every_year_once(tmp_path, research):
    """December 30, 2026: the year-end Buys fell together. Their trades of one year share a few days, so 30 days of 6 years are 6 cases, not 30."""
    yr = np.repeat(np.arange(2015, 2025), 5)
    z = np.ones((50, 40), bool)
    lucky = np.where(yr[:, None] < 2024, -.004, .30) + np.zeros((50, 40))                            # one great year among nine bad ones
    steady = np.where(np.arange(40) % 10 < 7, .02, -.02)[None, :] + np.zeros((50, 40)) + (yr[:, None] % 3) * .001
    a, b = research.by_years(lucky, lucky, z, yr), research.by_years(steady, steady, z, yr)
    assert a["net"][0] > .02 and a["net"][1] < 2 and a["gain"] == [.1, -4.0] and b["gain"][0] == .7 and b["net"][1] > 10 and len(b["rows"]) == 10 and b["rows"]["2015"][0] == 200
    # the bar for years nobody had looked at: every single condition can fail it
    q = {"n": 43624, "net": .0026, "net_t": 3.0, "year_t": 3.8, "year_gain_t": 21.7, "extra": .0018, "extra_t": 3.9, "cost": .001, "bad_years": 1, "by_year": {str(y): [1, 1, 1] for y in range(2000, 2013)}}
    assert research.bar(q) and research.bar(STATS["markets"]["US"]["kinds"]["other"]["old"])
    for k, v in (("n", 299), ("net", -.001), ("net_t", 2.9), ("year_t", 1.9), ("year_gain_t", 1.9), ("extra", -.001), ("extra_t", 1.9), ("cost", .0026), ("bad_years", 3)):
        assert not research.bar({**q, k: v}), k


def test_why_a_kind_of_moment_has_no_buy(tmp_path):
    """every number of the sentence is one of the table's, in both wordings"""
    kinds = [(m, k) for m in ("US", "HK") for k in STATS["markets"][m]["kinds"]]
    got = call(tmp_path, *[("whyNot", ["@" + m, m, k]) for m, k in kinds], *[("buyGross", [STATS["markets"][m]["kinds"][k]]) for m, k in kinds])
    pc = lambda x: f"{x * 100:+.2f}%".replace("-", "−")      # noqa: E731
    for (m, k), say, buy in zip(kinds, got, got[len(kinds):]):
        K = STATS["markets"][m]["kinds"][k]
        assert (say is None) == K["ok"] == (buy is not None), (m, k)
        if K["ok"]:
            assert buy == pytest.approx(min(K["now"]["gross"], K["old"]["net"] + K["old"]["cost"])) and 0 < buy < .01
        elif K["now"]["n"] < 300:
            assert all("too few past cases" in t and str(K["now"]["n"]) in t for t in say)
        else:
            assert all(f"{K['now']['n']:,}" in t and pc(K["now"]["net"]) in t for t in say), (m, k)
    assert [k for k in kinds if STATS["markets"][k[0]]["kinds"][k[1]]["ok"]] == [("US", "other")]


def ref_atr_series(h, l, c, n=14):
    tr = np.array([h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))])
    out = np.full(len(c), np.nan)
    out[n - 1] = tr[:n].mean()
    for i in range(n, len(c)):
        out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return out


def test_a_buy_is_sold_the_way_it_was_tested(tmp_path, research):
    """December 31, 2026: the page (follow) and the research (quick_exit) sell on the same day, for the same reason, at the same price"""
    n, k, rng = 400, 6, np.random.default_rng(5)
    c = 100 * np.exp(np.cumsum(rng.normal(-.001, .02, (n, k)), axis=0))
    o = np.vstack([c[:1], c[:-1] * np.exp(rng.normal(0, .008, (n - 1, k)))])
    h, l = np.maximum(o, c) * 1.004, np.minimum(o, c) * .996
    l[rng.random((n, k)) < .02] *= .90                                                           # days that reach the emergency stop
    t, day = [], np.datetime64("2025-01-02")
    d = {"d": {}}
    cal = call(tmp_path, ("tradingDay", [int(day.astype(int)), 0, "US"]), *[("tradingDay", [int(day.astype(int)), i, "US"]) for i in range(1, n)])
    t = [int(day.astype(int))] + cal[1:]
    D = {"c": c.astype(np.float32), "o": o.astype(np.float32), "h": h.astype(np.float32), "l": l.astype(np.float32)}
    D["A"] = np.column_stack([ref_atr_series(h[:, j], l[:, j], c[:, j]) for j in range(k)]).astype(np.float32)
    R, seen = research.quick_exit(D), set()
    asks, want = [], []
    for j in range(k):
        P = {"d": {"t": t, "o": o[:, j].tolist(), "h": h[:, j].tolist(), "l": l[:, j].tolist(), "c": c[:, j].tolist(), "v": [1e6] * n}}
        for i in range(30, n - 8, 7):
            if np.isfinite(R[i, j]):
                asks.append(("follow", [P, t[i + 1], "US"])); want.append((i, j, R[i, j]))
    got = call(tmp_path, *asks)
    for f, (i, j, r) in zip(got, want):
        assert f["stop"] == pytest.approx(c[i, j] - 3 * D["A"][i, j], rel=1e-5) and f["last"] == t[i + 5] and f["out"], (i, j)
        if f["out"]["t"] == t[i + 1] and f["out"]["why"] == "stop" and o[i + 1, j] <= f["stop"]:
            continue
        assert f["out"]["p"] / o[i + 1, j] - 1 == pytest.approx(r, abs=2e-5), (i, j, f)
        seen.add(f["out"]["why"])
        b = t.index(f["out"]["t"])
        assert i + 1 <= b <= i + 5 and (f["out"]["why"] != "line" or c[b, j] > c[b - 4:b + 1, j].mean())
    assert seen == {"stop", "line", "time"} and len(want) > 250


def test_the_selling_line_before_and_after_the_purchase(tmp_path):
    """the line for a day is the average of the four closes before it: a close above it is exactly a close above its 5-day average"""
    d, r, ctx = buyable()
    x = grade(tmp_path, (r, {"d": d}, ctx))[0]["g"]
    s4 = lambda a: sum(a) / 4      # noqa: E731
    c = d["c"]
    assert x["label"] == "Buy" and x["core"]["sell"]["line"] == [pytest.approx(s4(c[-5:-1])), pytest.approx(s4(c[-4:]))]
    e, atr = x["plan"]["entry"], x["core"]["x"]["atr"]
    assert 0 <= e - 3 * atr - x["core"]["sell"]["s"] < .0101 and x["core"]["sell"]["s"] < x["plan"]["stop"]
    nxt, = call(tmp_path, ("tradingDay", [d["t"][-1], 1, "US"]))
    after = {z: d[z] + [d[z][-1] if z != "t" else nxt] for z in d}
    new, old, gone, far, today = call(tmp_path, ("follow", [{"d": d}, nxt, "US"]), ("follow", [{"d": d}, d["t"][-1], "US"]), ("follow", [{"d": d}, nxt + 40, "US"]), ("follow", [{"d": d}, d["t"][3], "US"]),
                                     ("follow", [{"d": after, "partial": True}, nxt, "US"]))
    assert new["n"] == 0 and new["out"] is None and new["line"] == pytest.approx(s4(c[-4:])) and new["stop"] == pytest.approx(c[-1] - 3 * atr)
    assert old["n"] == 1 and gone is None and far is None
    assert today["n"] == 1 and today["out"] is None and today["line"] == pytest.approx(new["line"]) and today["partial"]       # the day is still running: nothing is sold on its unfinished close


def buyable(mk="US", **kw):
    """a stock that rose 60% in a year and dipped 4% in the last three days, in an ordinary week of October"""
    d = path(end="2026-10-14", year=.60, noise=.010, spread=.024, seed=4, step=.01 if mk == "HK" else None, vol=20_000_000)
    for k, q in enumerate((.988, .973, .960)):
        for z in "ohlc":
            d[z][-3 + k] = round(d["c"][-4] * (q + {"o": .008, "h": .012, "l": -.004, "c": 0}[z]), 2)
    return d, stock(d, mk, **kw), {"market": market(54, .01, "2026-10-14"), "checked": True, "filings": [], "rs": .95, "stats": STATS}


def test_a_buy_and_everything_that_stops_one(tmp_path):
    d, r, ctx = buyable()
    P = {"d": d}
    f = lambda k, day_="2026-10-12", **q: {**ctx, "filings": [{"d": day_, "t": "10:00", "k": k, "u": "x", **q}]}      # noqa: E731
    st = r["short_term"]
    hk = buyable("HK", spread=.0005, fees=.0002)
    still = path(end="2026-10-14", year=.30, noise=.002, spread=.004, seed=4)
    cases = {
        "buy": (r, P, ctx), "market falls": (r, P, {**ctx, "market": market(54, -.035, "2026-10-14")}), "filings unread": (r, P, {**ctx, "checked": False}),
        "results due": ({**r, "short_term": {**st, "next_results_date": "2026-10-19", "results_in_trading_days": 3}}, P, ctx), "results date unknown": ({**r, "short_term": {**st, "next_results_date": None, "results_in_trading_days": None}}, P, ctx), "fell on results": ({**r}, {"d": {**d, "c": d["c"][:-1] + [d["c"][-4] * .93], "l": d["l"][:-1] + [d["c"][-4] * .92]}}, f("results")),
        "results after the close": (r, P, f("results", "2026-10-14", t="17:00")), "investigation": (r, P, f("legal")), "new shares": (r, P, f("dilute")), "takeover": (r, P, f("takeover", "2026-09-30")),
        "bad news": (r, P, {**ctx, "web": {"danger": f"pro{SEP}plain"}}), "Hong Kong": (hk[1], {"d": hk[0]}, hk[2]),
        "old price": ({**r, "stale_days": 3}, P, ctx), "leveraged": ({**r, "is_etf": True, "etf": {"leveraged_inverse": True}}, P, {**ctx, "beta": 1}),
        "thin": (r, {"d": {**d, "v": [500] * len(d["v"])}}, ctx), "no trading": (r, {"d": {**d, "v": [0] * len(d["v"])}}, ctx),
        "rare trades": (r, {"d": {**d, "v": [0] * (len(d["v"]) - 7) + [900] * 7}}, ctx),
        "pinned": (stock(still), {"d": still}, {**f("takeover", "2026-09-30")}),
    }
    G = dict(zip(cases, [x["g"] for x in grade(tmp_path, *cases.values())]))
    b = G["buy"]
    assert b["label"] == "Buy" and b["score"] >= 65 and not b["gates"] and not b["hard"] and b["core"]["kind"] == "dip" and b["core"]["sit"] == "dip"
    assert b["core"]["record"] == "other" and b["net"] > 0 and b["points"]["moment"] > 25 and b["points"]["strength"] == pytest.approx(14 * .95 + 6)
    for k in ("market falls", "filings unread", "results due", "results date unknown", "fell on results", "results after the close", "investigation", "new shares", "takeover", "Hong Kong"):
        assert G[k]["score"] <= 64 and G[k]["label"] != "Buy" and G[k]["gates"], k
    k = G["bad news"]                                                                                # found by key words and confirmed by the price: not even a Watch
    assert k["score"] == 59 == k["cap"] and k["raw"] >= 65 and k["label"] == "Avoid" and k["gates"][0] == k["core"]["danger"][0] == f"pro{SEP}plain"
    for k in ("old price", "leveraged", "thin", "no trading", "rare trades", "pinned"):
        assert G[k]["score"] <= 49 and G[k]["label"] == "Avoid" and G[k]["hard"], k
    # an unknown results date earns nothing for safety, like one that is due; a date in a news article makes it known
    assert G["results date unknown"]["core"]["safety"]["parts"]["due"] == 0 == G["results due"]["core"]["safety"]["parts"]["due"] and b["core"]["safety"]["parts"]["due"] == 3
    r0 = cases["results date unknown"][0]
    known = [x["g"] for x in grade(tmp_path, (r0, P, {**ctx, "web": {"results": {"date": "2026-11-12", "url": "u"}}}), (r0, P, {**ctx, "web": {"results": {"date": "2026-10-16", "url": "u"}}}))]
    assert known[0]["label"] == "Buy" and known[0]["core"]["known"] and known[1]["label"] == "Watch" and known[1]["core"]["due"] == {"date": "2026-10-16", "sure": False, "said": True}
    assert G["Hong Kong"]["raw"] >= 65 and any("no Buy label for Hong Kong stocks" in t for t in G["Hong Kong"]["gates"])      # its own history test: not distinguishable from luck
    assert "takeover offer" in G["pinned"]["hard"][0] and not any("takeover" in t for t in G["pinned"]["gates"])
    # "nobody traded it" is said only when that is true of all 20 days
    assert "last 20 days" in G["no trading"]["hard"][0] and "13 of" not in G["no trading"]["hard"][0]
    assert all("on 13 of the last 20 days" in q for q in G["rare trades"]["hard"][0].split(SEP))
    # every reason is written in both wordings (a short one may be the same in both)
    for g in G.values():
        for t in g["gates"] + g["hard"] + [q[0] for q in g["core"]["news"]["pts"] + g["core"]["news"]["why"]] + ([g["core"]["news"]["cause"][1]] if g["core"]["news"]["cause"] else []):
            two = t.split(SEP)
            assert all(q.strip() for q in two) and (len(two) == 2 or len(two) == 1 and len(t) < 60), t


def test_low_alone_or_strong_alone_is_never_a_buy(tmp_path):
    """a weak stock that fell a lot, and a strong stock that has just run up: neither is a good moment"""
    fell = path(end="2026-10-14", year=-.4, week=-.12, noise=.012, spread=.024, seed=4)
    ran = path(end="2026-10-14", year=.6, week=.14, noise=.010, spread=.024, seed=4)
    ctx = {"market": market(54, .01, "2026-10-14"), "checked": True}
    a, b = [x["g"] for x in grade(tmp_path, (stock(fell), {"d": fell}, {**ctx, "rs": .08}), (stock(ran), {"d": ran}, {**ctx, "rs": .97}))]
    assert a["core"]["low"]["score"] > 20 and a["label"] == "Avoid" and a["points"]["moment"] <= 15 and a["points"]["strength"] < 5
    assert b["core"]["kind"] == "hot" and b["points"]["moment"] < 5 and b["label"] != "Buy"


# ------------------------------------------------------------------ news and safety points
def test_news_points(tmp_path):
    FEEDS = -1.33 - .5                                                                               # 2 × (0 − 2) ÷ 3 and 1 × (0 − 1) ÷ 2
    d = path(end="2026-10-14", year=-.2, week=-.08, noise=.012, spread=.02, seed=4)
    r, ctx = stock(d), {"market": market(54, .01, "2026-10-14"), "checked": True, "filings": [], "rs": .3}
    P, F = {"d": d}, lambda *k: [{"d": "2026-10-12", "t": "10:00", "k": q, "u": "x"} for q in k]
    flat = path(end="2026-10-14", year=.1, week=0, seed=3)
    web = {"items": [{"date": "2026-10-12", "source": "X", "url": "https://y", "title": f"pro up{SEP}plain up", "why": "w"}], "eq": {"up": 0, "down": 2, "raised": 0, "cut": 1, "p": 0, "n": 0, "of": 0, "v": None, "k": 0},
           "cause": ["mixed", f"pro cause{SEP}plain cause", "https://x"]}
    industry = {"industry": {"name": "Energy", "mid": -.05, "n": 12}}
    cases = [("clean", r, P, ctx, 0), ("other news", r, P, {**ctx, "filings": F("people")}, 0), ("results", r, P, {**ctx, "filings": F("results")}, -2), ("bad", r, P, {**ctx, "filings": F("legal")}, -4), ("both", r, P, {**ctx, "filings": F("legal", "results")}, -5),
             ("market", r, P, {**ctx, "market": market(54, -.04, "2026-10-14")}, 1), ("not low", stock(flat), {"d": flat}, {**ctx, "filings": F("legal", "results")}, 0), ("feeds", r, P, {**ctx, "web": web}, FEEDS),
             ("feeds, but results", r, P, {**ctx, "web": web, "filings": F("results")}, FEEDS - 2), ("feeds, not low", stock(flat), {"d": flat}, {**ctx, "web": web}, FEEDS), ("industry", r, P, {**ctx, "web": industry}, 0)]
    got = grade(tmp_path, *[c[1:4] for c in cases])
    for (name, *_, want), x in zip(cases, got):
        n = x["g"]["core"]["news"]
        assert n["score"] == pytest.approx(5 + want), name
        assert name == "both" or sum(q[1] for q in n["pts"]) == pytest.approx(want), name             # (two bad signs together: never below 0 points)
    causes = [x["g"]["core"]["news"]["cause"] for x in got]
    assert [c and c[0] for c in causes] == ["temporary", "unclear", "lasting", "lasting", "lasting", "temporary", None, "mixed", "lasting", None, "mixed"] and causes[7][1] == f"pro cause{SEP}plain cause"
    assert "2026-10-12" in causes[8][1] and "industry" in causes[10][1] and all("5.0%" in t and "12" in t for t in causes[10][1].split(SEP))        # results explain a fall better than the feeds do
    feeds = got[7]["g"]["core"]["news"]                                                              # each action is listed with its link; the points count them together
    assert feeds["note"] == [[f"2026-10-12: pro up (w){SEP}2026-10-12: plain up (w)", "https://y"]] and not any("plain up" in q[0] for q in feeds["why"] + feeds["pts"]) and got[0]["g"]["core"]["news"]["note"] == []


def test_news_points_come_from_one_formula(tmp_path):
    """every term of the formula reaches the score with its own line, and the lines add up to it"""
    d, r, ctx = buyable()
    q = {"p": 5, "n": 1, "of": 9, "v": 2.4, "up": 2, "down": 1, "raised": 0, "cut": 3, "k": 1, "day": "2026-10-13", "x": .041}
    sure = {"d": "2026-10-12", "u": "https://x", "title": f"pro danger{SEP}plain danger", "cause": ["lasting", "c", None]}
    good, danger, none = [x["g"] for x in grade(tmp_path, (r, {"d": d}, {**ctx, "web": {"items": [], "eq": q}}), (r, {"d": d}, {**ctx, "web": {"items": [], "eq": q, "danger": "bad", "sure": sure}}), (r, {"d": d}, ctx))]
    a, b = good["core"]["news"], danger["core"]["news"]
    assert [p[1] for p in a["pts"]] == [2, .5, -.75, 1] and a["score"] == 7.75 and a["eq"]["e"] == 0
    assert [p[1] for p in b["pts"]] == [2, .5, -.75, 1, -4] and b["score"] == 3.75 and b["pts"][-1][0] == f"pro danger{SEP}plain danger" and danger["score"] <= 59 and danger["cap"] == 59
    assert none["core"]["news"]["score"] == 5 and none["core"]["news"]["pts"] == [] and none["core"]["news"]["eq"] == {"e": 0, "b": 0, "r": 0, "m": 0}
    assert good["raw"] - none["raw"] in (2, 3)


DAYNO = lambda s: (dt.date.fromisoformat(s) - dt.date(1970, 1, 1)).days      # noqa: E731


def test_the_laws_last_day_for_a_report(tmp_path):
    """an estimated results date is missing: the law's last day counts, but not once results have come out, and never as a guess without any known date"""
    X = lambda day, seen: {"day": DAYNO(day), "reported": DAYNO(seen) if seen else None}      # noqa: E731
    us, hk = {"market": "US", "fiscal_year_end": "2025-12-31"}, {"market": "HK", "fiscal_year_end": "2025-12-31"}
    got = call(tmp_path, *[("legalDate", [r, x]) for r, x in ((us, X("2026-11-04", "2026-07-30")), (us, X("2026-11-04", "2026-10-28")), (us, X("2026-11-01", "2026-07-30")), (us, X("2026-11-04", None)), (us, X("2027-02-24", "2026-10-28")),
                                                              (hk, X("2026-08-25", "2026-03-20")), (hk, X("2026-08-25", "2026-08-20")), (hk, X("2026-11-04", "2026-08-20")), ({**us, "fiscal_year_end": None}, X("2026-11-04", "2026-07-30")), ({**us, "is_etf": True}, X("2026-11-04", "2026-07-30")))])
    assert got == [DAYNO("2026-11-09"), None, None, None, DAYNO("2027-03-01"), DAYNO("2026-08-30"), None, None, None, None]


def test_a_hong_kong_fall_without_news_is_not_called_temporary(tmp_path):
    """in the Hong Kong history, falls without official news did not bounce more than other stocks; in the US they did a little"""
    d = path(end="2026-12-24", year=-.1, week=-.12, seed=4, step=.01)
    (x,) = grade(tmp_path, (stock(d, market="HK"), {"d": d}, {"market": market(4, .01, "2026-12-24"), "checked": True}))
    c = x["g"]["core"]["news"]["cause"]
    assert c[0] == "unclear" and all("bounce" in t or "rebound" in t for t in c[1].split(SEP))


def test_safety_points(tmp_path):
    x, none = {"support": {"gap": 1}}, {"support": None}
    o = lambda x, sudden, usd, **k: {"x": x, "sudden": sudden, "usd": usd, "due": None, "known": True, **k}                          # noqa: E731
    q = [(o(x, .225, 5e6), 12 * .5 + 8), (o(none, .05, 5e6), 18), (o(x, 0, 5e6, due={"date": "x"}), 17), (o(x, 0, 5e6, known=False), 17), (o(x, .40, 5e6), 8), (o(x, None, 5e6), 8),
         (o(x, 0, 1e6), 17 + 3 * math.log(5) / math.log(25)), (o(x, 0, 2e5), 17), (o(x, 0, 1e9), 20), (o(none, .9, 1, due={"date": "x"}), 0)]
    for (o, want), got in zip(q, call(tmp_path, *[("safetyPart", [o]) for o, _ in q])):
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
    """1112.HK, Dec 22, 2026: ex-dividend on Dec 23 (HK$0.44). The price opens lower by about that much, so the targets and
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
    # Christmas in between: after Thursday December 24 the next trading day in Hong Kong is Monday December 28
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
    assert broker["g"]["sum"] < site["g"]["sum"] and broker["g"]["score"] <= site["g"]["score"]


# ------------------------------------------------------------------ the nightly build
def test_build_stores_rows_that_give_the_same_score(tmp_path):
    root = tmp_path / "data"
    for sub in ("stocks", "prices"):
        (root / sub).mkdir(parents=True)
    index, checked, filings = [], [], {}
    def add(sid, mk, d, etf=False, **kw):
        r = stock(d, market=mk, sid=sid, is_etf=etf, **kw)
        index.append({"id": r["id"], **({} if sid == "S7" else {"sc": 20.5 + 1.3 * len(index)}), **({"sc2": 71.2} if sid == "S3" else {})})
        (root / "stocks" / f"{mk}_{sid}.json").write_text(json.dumps(r))
        (root / "prices" / f"{mk}_{sid}.json").write_text(json.dumps({"d": d, "div": [], "results": []}))
        if not etf:
            checked.append(r["id"])
    end = "2026-12-22"
    add("SPY", "US", path(end, year=.1, noise=.007, seed=90), True)
    add("2800", "HK", path(end, year=.1, noise=.009, seed=91), True)
    for k in range(56):
        add(f"S{k}", "US", path(end, year=-.5 + .02 * k, week=-.12 + .004 * k, noise=.01 + .0002 * k, seed=k + 1))
        if k < 12:
            add(f"0{k:03d}", "HK", path(end, year=-.5 + .1 * k, week=-.12 + .02 * k, noise=.01 + .002 * k, seed=k + 50, step=.01), spread=.002, fees=.0014)
    filings["US:S1"] = [{"d": "2026-12-18", "t": "08:00", "k": "results", "f": "8-K", "i": ["2.02"], "u": "https://www.sec.gov/x"}]
    (root / "index.json").write_text(json.dumps(index))
    (root / "filings.json").write_text(json.dumps({"checked": checked, "securities": filings, "read": {"US": 56, "HK": 12}}))
    out = js("qgbuild", {"dir": str(root)}, tmp_path)
    rows = {x["id"]: x for x in out["rows"] if x}
    assert len(rows) == 70 and out["monotonic"] == 0
    assert out["market"]["US"]["left"] == 6 and out["market"]["US"]["state"] in ("yearend", "fall3", "fall5")
    for x in rows.values():
        w = x["row"]
        word = "Buy" if w["g"] >= 65 else "Watch" if w["g"] >= 60 else "Avoid"
        assert w["v"] == ("Watch" if word == "Buy" and "Buy" in w.get("no", []) else word)
        assert x["again"] == {"score": w["g"], "label": w["v"]} and abs(x["direct"] - w["g"]) <= 1          # a page gets exactly the stored score
        # the points shown add up to exactly the score shown (halves are rounded up)
        assert set(w["pts"]) == {"moment", "strength", "odds", "news", "safety"} and math.floor(round(sum(w["pts"].values()), 2) + .5) == w["raw"]
        assert sum(w["st"].values()) == pytest.approx(w["pts"]["strength"], abs=.011) and sum(w["sf"].values()) == pytest.approx(w["pts"]["safety"], abs=.021) and sum(w["rise"].values()) == pytest.approx(w["pts"]["odds"], abs=.016)
        assert w["lift"][1] == w["pts"]["moment"] if w.get("lift") else max(0, sum(w["mo"].values())) == pytest.approx(w["pts"]["moment"], abs=.021)
        assert w["plan"]["s"] < w["plan"]["e"] < w["plan"]["t1"] < w["plan"]["t"]
        assert w["od"]["pt"] * w["od"]["rt"] + w["od"]["ps"] * w["od"]["rs"] + w["od"]["pn"] * w["od"]["rn"] == pytest.approx(w["ev"]["g"], abs=3e-5)
        assert w["ev"]["net"] == pytest.approx(w["ev"]["g"] - w["cost"]["rt"], abs=2e-5)
    assert rows["US:S1"]["row"]["od"]["sit"] in ("results", "sell", "sell10") and rows["US:S0"]["row"]["nw"]["ch"] == "official"
    assert rows["US:SPY"]["beta"] == pytest.approx(1) and rows["US:SPY"]["row"]["nw"]["ch"] == "fund"
    # the year's losers: how they would score once the year-end days start (December 24, 2026, two trading days ahead) at unchanged
    # prices. Who is one of them depends on the 12-month change on that day, not today's
    change = {f"US:S{k}": (lambda c: c[-1] / c[-1 - 248] - 1)(json.loads((root / "prices" / f"US_S{k}.json").read_text())["d"]["c"]) for k in range(56)}
    ahead = {i: x["row"]["ahead"] for i, x in rows.items() if "ahead" in x["row"]}
    assert set(ahead) == {i for i, v in change.items() if v <= -.20} and len(ahead) > 5 and all(a["day"] == "2026-12-24" for a in ahead.values())
    # strength: the share of the market's stocks with a lower 12-month return, the last month left out; too few stocks: unknown
    mom = {i: x["row"]["f"]["mom"] for i, x in rows.items() if i.startswith("US:S") and i != "US:SPY"}
    for i, v in mom.items():
        assert rows[i]["rs"] == pytest.approx((sum(q < v for q in mom.values()) + sum(q == v for q in mom.values()) / 2) / len(mom), abs=.51 / len(mom)), i
    assert 0 <= rows["US:SPY"]["rs"] <= 1 and all(x["rs"] is None and x["row"]["st"]["rank"] == 0 for i, x in rows.items() if i.startswith("HK:"))
    # the place in its market today: 1 for the best score
    for m, n in (("US", 57), ("HK", 13)):
        q = sorted((x["row"] for i, x in rows.items() if i.startswith(m)), key=lambda w: w["rk"][0])
        assert [w["rk"] for w in q] == [[k + 1, n] for k in range(n)] and all(a["g"] >= b["g"] for a, b in zip(q, q[1:]))
    # the program itself: the same input gives the same file twice, and the small files for a share's own page hold the same as the big one
    def run():
        done = subprocess.run([NODE, str(ROOT / "scripts" / "quick_grades.js"), str(root)], capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, done.stderr
        return json.loads((root / "quick_grades.json").read_text())
    one, two = run(), run()
    about = json.loads((root / "score" / "about.json").read_text())
    # the 1-year scores for the list, whole numbers for both value methods; a share's own page has its own and doesn't load them
    ix = {x["id"]: x for x in json.loads((root / "index.json").read_text())}
    want = {i: [int(ix[i]["sc"] + .5), int(ix[i].get("sc2", ix[i]["sc"]) + .5)] for i in two["rows"] if isinstance(ix[i].get("sc"), (int, float))}
    assert two.pop("year") == want == one.pop("year") and "year" not in about
    assert about == {**two, "rows": {}} and {**one, "generated": 0} == {**two, "generated": 0}
    assert {f.stem for f in (root / "score").iterdir()} == {"about"} | {i.replace(":", "_") for i in two["rows"]}
    for i, w in two["rows"].items():
        own = json.loads((root / "score" / (i.replace(":", "_") + ".json")).read_text())
        assert {"day", "w", "last"} == set(own.pop("moves")) and own == {"generated": two["generated"], "rows": {i: w}}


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
            assert [b["label"] for b in S[name]] == ["Buy", "Watch", "Avoid", "top10", "all", "0-29", "30-39", "40-49", "50-59", "60-64", "65-100"]
            q = {b["label"]: b for b in S[name]}
            assert abs(q["Buy"]["n"] + q["Watch"]["n"] + q["Avoid"]["n"] - q["all"]["n"]) <= .02 * max(q["Buy"]["n"], 1) - .02 and q["Buy"]["n"] == q["65-100"]["n"] and q["Watch"]["n"] == q["60-64"]["n"]
        # a kind of moment has the Buy label only when it passed the bar on years that played no part in finding the rule, and still made money since 2018
        assert set(S["kinds"]) == {"yearend", "other", "fund"} and S["buy_ok"] == any(k["ok"] for k in S["kinds"].values()), m
        for k, x in S["kinds"].items():
            q, o = x["now"], x.get("old")
            assert x["ok"] == bool(o and o["n"] >= 300 and o["net_t"] >= 3 and o["year_t"] >= 2 and o["year_gain_t"] >= 2 and o["extra_t"] >= 2 and o["net"] > o["cost"] and o["bad_years"] <= max(1, len(o["by_year"]) // 5)
                                   and q["n"] >= 300 and q["net"] > 0 and q["net_t"] >= 2 and q["extra_t"] >= 2), (m, k)
            if q["n"]:
                rows = q["strict"]["rows"]
                assert min(q["by_year"]) >= "2018" and all(q["by_year"][y][:2] == r[:2] for y, r in rows.items()) and sum(r[0] for r in q["by_year"].values()) == q["n"], (m, k)
                assert q["down"] < 0 < q["up"] and q["worst20"] < q["down"] and q["net"] == pytest.approx(q["gain"] * q["up"] + (1 - q["gain"]) * q["down"], abs=1e-4), (m, k)
        o = (S["kinds"]["other"].get("old") or {}).get("by_year")
        assert (m == "HK" and o is None) or (sorted(o) == [str(y) for y in range(2000, 2015)] and sum(r[0] for r in o.values()) == S["kinds"]["other"]["old"]["n"])
        # the Buys of the tables are those of the kinds that earned it: the same years, the same numbers
        b = next(q for q in S["test_oos"] if q["label"] == "Buy")
        assert (b["n"] > 0) == S["buy_ok"] and (not b["n"] or all(b["by_year"][y][:2] == S["kinds"]["other"]["now"]["by_year"][y][:2] for y in b["by_year"])), m
        assert set(S["base"]) == {"normal", "fall3", "fall5", "yearend", "yearend_raw"}
        # an effect is shrunk by its own uncertainty, but its standard error stays the one that was measured
        for k, (used, se, raw, t, n) in S["effects"].items():
            assert se == pytest.approx(abs(raw / t), rel=1e-6) and used == pytest.approx(raw * t * t / (1 + t * t), rel=1e-6), (m, k)
        # the trade against its index: what is used is not rosier than what was measured
        assert S["gap"] + S["plan"] <= S["gap_measured"] + 1e-4 and .0002 < S["gap_se"] < .001, m
        # the turn of the year is compared with the ordinary weeks of the same years, and the smaller average is used
        Y = S["base"]["yearend_raw"]
        assert all(len(Y[k]) == 5 for k in ("all", "since2003")) and S["base"]["yearend"][3] == min(Y["all"][0], Y["since2003"][0]) and S["base"]["normal"][3] == min(Y["all"][4], Y["since2003"][4])
        for k in ("all", "dip", "dip_weak", "fell5", "rsi30", "band", "break", "break3", "year_high", "winners", "jumped8", "good", "bad", "due"):
            q = S["tested"][k]["all"]
            assert q["n"] >= 300 and all(len(q[z]) == 2 for z in ("net", "extra")) and (k == "all" or len(q["alike"]) == 2), (m, k)
    assert STATS["markets"]["US"]["buy_ok"] and not STATS["markets"]["HK"]["buy_ok"] and STATS["calm"] == .6
    late, every = (STATS["markets"]["US"]["tested"][k]["all"] for k in ("loser_up", "loser"))
    assert 300 <= late["n"] < every["n"] and late["net"][0] < every["net"][0]                  # the year's losers that had already run up did worse
    L = STATS["markets"]["US"]["losers"]
    assert len(L) == 13 and all(set(q) == {"year", "n", "extra", "avg", "up8"} for q in L)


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
    M, S, O, N, A, P, calm, sure, buy, watch = call(tmp_path, *[(k, []) for k in ("MOMENT", "STRENGTH", "ODDS", "NEWS", "SAFETY", "PARTS", "CALM", "P_SURE", "BUY", "WATCH")])
    m, st, o, n, a = research.MOMENT, research.STRENGTH, research.ODDS, research.NEWS, research.SAFETY
    assert (P["moment"], M["usual"], M["depth"], M["strong"], M["rebound"], M["breakout"], M["run"]) == (m["most"], m["usual"], list(m["depth"]), list(m["strong"]), m["rebound"], list(m["break"]), list(m["hot"]))
    assert M["dip"] == m["most"] - m["usual"] and M["good"] == {k: v for k, v in m["good"].items() if v > m["usual"]} and M["loser"] == m["most"]
    assert S == {"rank": st["rank"], "above200": st["above200"], "trend50": st["50over200"]} and O == {k: list(v) for k, v in o.items()}
    assert {k: N[k] for k in ("neutral", "market", "results", "bad", "event")} == {k: n[k] for k in ("neutral", "market", "results", "bad", "event")} and P["news"] == n["most"]
    assert A == {**a, "sudden": list(a["sudden"])} and (calm, sure, buy, watch) == (research.CALM, research.CONF, research.BUY, research.WATCH)
    most, run, risk = call(tmp_path, *[(k, []) for k in ("SUDDEN_MOST", "SUDDEN_RUN", "CAP_RISK")])
    assert (most, tuple(run), risk) == (research.SUDDEN_MOST, tuple(research.SUDDEN_RUN), research.CAP_RISK)


def test_the_market_average_is_the_smaller_of_two_and_knows_only_the_past(research):
    """an index with a boom until 2002 and slower years after: the slower average counts, and later years never change an earlier view
    (a trade of a year's last week ends in the first days of the next year, so "later" starts in mid-January)"""
    days = np.arange(np.datetime64("1990-01-01"), np.datetime64("2027-01-01"))
    days = days[np.is_busday(days)]
    t, yr = days.astype("datetime64[D]").astype(int), days.astype("datetime64[Y]").astype(int) + 1970
    up = np.where(yr < 2003, .0010, .0004) + .0001 * np.sin(np.arange(len(t)))
    D = lambda up: {"m": "US", "idx": {"_GSPC": {"t": t.tolist(), "p": (100 * np.exp(np.cumsum(up))).tolist()}}}               # noqa: E731
    now = research.market_average(D(up))
    assert now["normal"][0] == pytest.approx(math.expm1(5 * .0004), abs=3e-5) and now["yearend_raw"]["all"][4] > now["normal"][0] == now["yearend_raw"]["since2003"][4]
    crash = np.where(days >= np.datetime64("2020-01-15"), -.02, up)
    past, same, seen = research.market_average(D(up), 2019), research.market_average(D(crash), 2019), research.market_average(D(crash))
    for k in ("normal", "yearend"):
        assert same[k] == past[k] != seen[k], k


def test_the_research_script_gives_the_same_points(research, tmp_path):
    """points() of the research script on the facts of the browser's code, against the browser's own points"""
    rng = np.random.default_rng(7)
    d = [path(seed=s, n=300, year=rng.uniform(-.5, .9), week=rng.uniform(-.14, .14), noise=.008 + .001 * s) for s in range(24)]
    F, rs, sudden, win, net = call(tmp_path, *[("facts", [{"d": x}]) for x in d]), rng.uniform(0, 1, 24), rng.uniform(0, .5, 24), rng.uniform(.4, .6, 24), rng.uniform(-.004, .005, 24)
    flags = [{"results": bool(k % 5 == 0), "bad": bool(k % 7 == 0), "due": bool(k % 4 == 0), "unknown": bool(k % 6 == 1)} for k in range(24)]
    for mk, left in (("US", 60), ("HK", 60), ("US", 4)):
        R = lambda f: np.array([[f(k) for k in range(24)]])                                                # noqa: E731
        brk = R(lambda k: F[k]["brk"]["on"])
        res, bad = R(lambda k: flags[k]["results"]), R(lambda k: flags[k]["bad"])
        D = {"m": mk, "S": np.ones((1, 24), bool), "E": np.zeros((1, 24), bool), "rs": rs[None], "rsi2": R(lambda k: F[k]["rsi2"]), "r5": R(lambda k: F[k]["r5"]), "r20": R(lambda k: F[k]["r20"]), "d20": R(lambda k: F[k]["d20"]), "rsi": R(lambda k: F[k]["rsi"]),
             "near": R(lambda k: F[k]["support"]["gap"] if F[k]["support"] else np.inf), "trend": R(lambda k: F[k]["above200"] and F[k]["trend50"]), "a200": R(lambda k: F[k]["above200"]), "o200": R(lambda k: F[k]["trend50"]),
             "vr": R(lambda k: F[k]["brk"]["vr"]), "brk": brk, "res": res, "bad": bad, "good": res & (R(lambda k: F[k]["r5"]) >= .05) & ~bad, "left": np.array([left]), "r250": R(lambda k: F[k]["r250"]), "mk": np.array([.01]),
             "soon": R(lambda k: flags[k]["due"]), "nodate": R(lambda k: flags[k]["unknown"]), "tv": np.full((1, 24), 1.5e6), "sudden": sudden[None]}
        want = research.points(D, {"win": win[None], "net": net[None], "big": net[None], "down": net[None]})
        news = [{**NO_NEWS, "results": {"d": "2026-12-20"} if q["results"] else None, "bad": {"d": "2026-12-20", "k": "legal"} if q["bad"] else None} for q in flags]
        o = [{"market": mk, "fund": False, "left": left, "rs": float(rs[k]), "news": news[k]} for k in range(24)]
        jumped = research.is_loser(D) & (research.ran_up(D) > 0)
        assert left > 4 or (jumped.any() and (research.is_loser(D) & ~jumped).any())         # both sorts of the year's losers are among the cases
        low = [q["score"] for q in call(tmp_path, *[("lowPoints", [f]) for f in F])]
        sets = call(tmp_path, *[("setups", [f, q]) for f, q in zip(F, o)])
        got = {"moment": call(tmp_path, *[("momentPart", [f, {**q, "set": z}, v]) for f, q, z, v in zip(F, o, sets, low)]), "strength": call(tmp_path, *[("strengthPart", [f, float(v)]) for f, v in zip(F, rs)]),
               "safety": call(tmp_path, *[("safetyPart", [{"x": f, "sudden": float(v), "due": {"date": "x"} if q["due"] else None, "known": not q["unknown"], "usd": 1.5e6}]) for f, v, q in zip(F, sudden, flags)])}
        for k, v in got.items():
            assert [q["score"] for q in v] == pytest.approx(want[k][0].tolist(), abs=1e-4), (mk, k)
        fin = call(tmp_path, *[("finish", [{"moment": 0, "strength": 0, "news": 0, "safety": 0, "gross": float(net[k]), "se": .001, "usual": None, "gain": [float(win[k])] * 11, "hard": [], "gates": []}, {"roundTrip": 0}]) for k in range(24)])
        assert [sum(q["rise"].values()) for q in fin] == pytest.approx(want["odds"][0].tolist(), abs=1e-6)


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


def test_a_year_of_following_the_page_is_replayed_as_stated(research):
    """four securities with one result each on all days: the index fund (score 50), a Buy (+1% after costs) and two from the list (-1%, +0%)"""
    days = np.arange(np.datetime64("2020-01-01"), np.datetime64("2021-03-01")).astype(int)
    n, one = len(days), np.ones((len(days), 4), np.float32)
    c = one * 100
    c[:, 0] = 100 + np.arange(n) * .1                                                          # the fund rises 10 cents a day
    o = c.copy()
    c[250, 0] = np.nan                                                                         # a day without a price in the fund: the day before counts
    D = {"m": "US", "ids": np.array(["US:SPY", "US:A", "US:B", "US:C"]), "T": days, "yr": np.array([np.datetime64(int(d), "D").astype(object).year for d in days]), "c": c, "o": o, "h": c, "l": c,
         "A": one * 2, "S": np.array([[False, True, True, True]]).repeat(n, 0), "E": np.array([[True, False, False, False]]).repeat(n, 0)}
    R, sc, cost = one * np.array([0, .0105, -.0095, .0005], np.float32), one * np.array([50, 75, 63, 61], np.float32), np.full((1, 4), .0005, np.float32)
    P = research.people(D, R, R, sc, cost)
    q, starts = {r["k"]: r for r in P["rows"]}, len(range(0, n - 256, 5))
    assert P["starts"] == starts and P["n"] == 5 * starts and list(q) == ["list1", "list1x2", "list5", "best5", "buy5", "buy5fund", "fund"]
    r4 = lambda x: round(x, 4)
    assert q["buy5"] == {"k": "buy5", "trades": 50, "lost": 0, "mid": pytest.approx(r4((1 + .01 / 5) ** 50 - 1), abs=2e-4), "bad": pytest.approx(r4((1 + .01 / 5) ** 50 - 1), abs=2e-4), "under": 1.0}
    assert q["list5"]["trades"] == 150 and q["list5"]["mid"] == pytest.approx(0, abs=2e-4)       # all three from the list, a fifth of the money in each: +1%, -1%, 0%
    assert q["best5"]["mid"] == pytest.approx((1 - .0005 / 5) ** 50 - 1, abs=2e-4)                  # the fund is the fourth name, without a gain but with its costs
    assert q["list1x2"]["mid"] < q["list1"]["mid"] and q["buy5fund"]["mid"] > q["buy5"]["mid"]
    assert q["fund"]["lost"] == 0 and .2 < q["fund"]["mid"] < .26 and q["fund"]["trades"] == 1
    assert q == {r["k"]: r for r in research.people(D, R, R, sc, cost)["rows"]}                  # the draws are fixed: same data, same people
    # the price paid: B opens half a typical day higher every morning, and costs 1% against the others
    o[:, 2], R[-1] = 101, np.nan                                                                # the last day has no next morning
    C = research.chased(D, R, sc, cost, np.ones(n, bool))
    assert C["n"] == C["days"] and C["net"] == pytest.approx(-.01, abs=1e-5) and C["others"] == pytest.approx(.005, abs=1e-5) and C["diff"] == pytest.approx(-.015, abs=1e-5)


def test_the_reality_check_and_the_five_checks_say_what_was_measured(tmp_path):
    M, pc = STATS["markets"], lambda x: f"{100 * x:.0f}"
    for m in ("US", "HK"):
        q = {r["k"]: r for r in M[m]["people"]["rows"]}
        assert list(q) == ["list1", "list1x2", "list5", "best5", "buy5", "buy5fund", "fund"] and all(0 <= r["lost"] <= 1 and 0 <= r["under"] <= 1 and r["bad"] <= r["mid"] and r["mid"] == r["mid"] for r in q.values()), m
        assert q["list1x2"]["lost"] > q["list1"]["lost"] and q["list5"]["free"][0] <= q["list5"]["lost"]                        # borrowing and costs only hurt
        assert (q["buy5"]["trades"] == 0) == (not M[m]["buy_ok"])                                                                # no Buy label, no trades of the one who waits for it
    plan = {"entry": 100, "close": 100, "stop": 96, "t1": 102, "target": 104}
    g = {"score": 75, "raw": 75, "cap": None, "label": "Buy", "hard": [], "gates": [], "plan": plan, "cost": {"roundTrip": .0005, "buy": .00025, "sell": .00025}}
    row = {"f": {"atrp": .02}, "od": {"rs": -.04}, "lift": [], "kind": "none", "state": "other", "ev": {"st": []}}
    low = {**g, "score": 65, "raw": 65, "label": "Watch", "cost": {"roundTrip": .004, "buy": .002, "sell": .002}}
    t = 1798477200                                                                                                           # December 28, 2026, 12:00 New York time
    lv, st = lambda pc: {"pc": pc, "t": t, "s": "live"}, lambda minutes, **kw: {"today": True, "ses": "regular", "old": False, "now": 1000 * (t + 60 * minutes), **kw}      # noqa: E731
    calm, live, ran, late, slow, ended, hk, avoid, steps, bond = js("audit", {"card": [{"m": "US", "g": g, "row": row}, {"m": "US", "g": g, "row": {**row, "lv": lv(99.6)}, "st": st(3)}, {"m": "US", "g": g, "row": {**row, "lv": lv(99)}, "st": st(3)},
                                                       {"m": "US", "g": g, "row": {**row, "lv": lv(99.6)}, "st": st(45)}, {"m": "US", "g": g, "row": {**row, "lv": lv(99.6)}, "st": st(3, old=True)}, {"m": "US", "g": g, "row": {**row, "lv": lv(99.6)}, "st": st(300, ses="post")},
                                                       {"m": "HK", "g": low, "row": row}, {"m": "HK", "g": {**low, "score": 59, "label": "Avoid"}, "row": row},
                                                       {"m": "HK", "g": {**low, "plan": {"entry": 10.35, "close": 10.35, "stop": 9.92, "t1": 10.5, "target": 10.8}}, "row": {**row, "f": {"atrp": .0414}}},
                                                       {"m": "US", "g": {**g, "plan": {**plan, "entry": 91.36, "close": 91.356}}, "row": {**row, "f": {"atrp": .0001}}}]}, tmp_path)["card"]
    # the most to pay is a price the exchange accepts (HKD 10.457 is none: steps of one cent from HKD 10 on), rounded down, and never below the last price
    assert "HKD 10.45 at most" in steps["checks"][1][2] and "HKD 9.920" in steps["checks"][2][2] and "91.36 at most" in bond["checks"][1][2]
    assert [x[0] for x in calm["checks"]] == [True, None, None, None, None] and "100.50 at most" in calm["checks"][1][2]        # a quarter of a typical day of 2 above the last close
    assert live["checks"][1][0] is True and ran["checks"][1][0] is False and "too late for today" in ran["checks"][1][2] and "99.49" in ran["checks"][1][2]
    for x in (late, slow, ended):                                                                                            # an old price is never called the price now, and gets no tick
        assert x["checks"][1][0] is None and "now, so that is fine" not in x["checks"][1][2] and "; now" not in x["checks"][1][1]
    assert "is from Dec 28, 2026, 12:00 New York time. It isn't the price now" in late["checks"][1][2] and "It isn't the price now" in slow["checks"][1][2] and "Trading has ended for today" in ended["checks"][1][2] and "100.50 at most" in ended["checks"][1][2]
    assert not re.search(r"\d\.\d\d%", hk["checks"][0][2])                                                                    # the record of the market stands once, in its own box
    assert "worse" not in calm["checks"][1][2] and all(("worse" in x["checks"][1][2]) == (M[m]["chased"]["t"] <= -2) for m, x in (("US", calm), ("HK", hk)))          # said only where it was measured
    assert "buy 24 shares at most" in calm["checks"][2][2] and "costs about 1% of your money" in calm["checks"][2][2]         # 100 dollars at risk, 4 dollars and the costs per share
    assert hk["checks"][0][0] is False and "Watch, not Buy" in hk["checks"][0][2] and "about 20% of the money in a year" in hk["checks"][4][2] and avoid["checks"] == []
    for m, c in (("US", calm), ("HK", hk)):
        q = {r["k"]: r for r in M[m]["people"]["rows"]}
        assert f"{pc(q['list5']['lost'])} in 100 people lost money" in c["people"] and all(f"{pc(r['lost'])}%" in c["people"] for k, r in q.items() if M[m]["buy_ok"] or not k.startswith("buy")), m
    assert "Waits for a Buy" in hk["people"] and ("Waits for a Buy" in calm["people"]) == (not M["US"]["buy_ok"]) and "about 20% of the money you trade with is gone" in hk["people"] and "Costs are small in the US" in calm["people"]


def test_model_rank_is_reported_by_its_own_test(tmp_path):
    passed = {"weights": {"1": 0, "3": 2.9, "5": 0}, "tests": {"3": {"top_decile": {"net_mean": .0035, "net_se": .0014}}}}
    failed = {"weights": {"1": 1.5, "3": 3.2, "5": 2.6}, "tests": {h: {"top_decile": {"net_mean": -.003, "net_se": .001}} for h in "135"}}
    ok, no, none = call(tmp_path, ("modelEvidence", [passed]), ("modelEvidence", [failed]), ("modelEvidence", [None]))
    assert ok["ok"] and ok["z"] == pytest.approx(2.5) and ok["confidence"] == pytest.approx(NormalDist().cdf(2.5), abs=1e-6)
    assert not no["ok"] and no["z"] == pytest.approx(-3.0) and not none["ok"] and none["z"] is None


def test_the_ordinary_week_without_the_losers_rebound(tmp_path):
    """Dec 24, 2026: "in an ordinary week" still held the rebound of the year's losers, which was measured for the end of the year only."""
    S, x = STATS["markets"]["US"], {"r5": 0, "rsi": 50, "r20": 0, "r250": -.4, "atrPct": .03}
    o = dict(fund=False, market="US", state="yearend", sit="none", left=4, rank=.6, rs=.5, x=x)
    with_, without = call(tmp_path, ("expected", ["@US", {**o, "set": {"loser": True}}]), ("expected", ["@US", {**o, "set": {}}]))
    fixed = S["gap"] + S["plan"] + S["base"]["normal"][0]
    assert without["usual"] == pytest.approx([fixed, without["usual"][1]]) and len(without["usual"]) == 2
    assert with_["usual"][0] == pytest.approx(fixed + .03 * S["effects"]["loser"][0]) and with_["usual"][2] == pytest.approx(fixed) and S["effects"]["loser"][0] > 0


def test_trading_days_to_the_results_leave_out_holidays(tmp_path):
    """From Dec 24, 2026: Christmas, Boxing Day and New Year's Day are no trading days."""
    D = lambda s: (dt.date.fromisoformat(s) - dt.date(1970, 1, 1)).days  # noqa: E731
    got = call(tmp_path, *[("tradingDays", [D(a), D(b), m]) for a, b, m in [("2026-12-24", "2027-01-04", "US"), ("2026-12-24", "2027-01-04", "HK"), ("2026-12-24", "2027-01-28", "US"), ("2026-12-24", "2026-12-24", "US")]],
               *[("toResults", [{"market": "US", "price_date": "2026-12-24", "short_term": {"next_results_date": d}}]) for d in ("2027-01-28", None, "2026-12-01")])
    assert got == [5, 5, 22, 0, 22, None, None]
    from engine.data import prices as PX
    assert [PX.trading_days(dt.date(2026, 12, 24), dt.date(2027, 1, 28), "US"), PX.trading_days(dt.date(2026, 12, 24), dt.date(2027, 1, 4), "HK"), PX.trading_days(dt.date(2026, 12, 24), dt.date(2026, 12, 25), "US")] == [22, 5, 0]


def test_older_files_get_the_news_volume_of_zero_back():
    """The live job works with the code it started with for up to 6 hours: without this its V = 0 stayed "not known"."""
    code = """
      const LS = require(process.argv[1]), eq = (q) => ({ v: 'Avoid', g: 50, nw: { eq: q } });
      const g = { rows: { a: eq({ at: 'T1', v: 2, last: 2, month: 30 }), b: eq({ at: 'T1', month: 9 }), c: eq({ at: 'T1' }), d: eq({ at: 'T2', month: 9 }), e: eq({ month: 9 }) } };
      LS._set(g); console.log(JSON.stringify(Object.values(LS.closing().rows).map((x) => [x.nw.eq.v ?? null, x.nw.eq.last ?? null])));"""
    out = subprocess.run([NODE, "-e", code, str(ROOT / "site" / "livescore.js")], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [[2, 2], [0, 0], [None, None], [None, None], [None, None]]
