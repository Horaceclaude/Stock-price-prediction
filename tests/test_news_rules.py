"""The fixed news rules (scripts/news_rules.js): what is counted from headlines and analysts' actions. No AI and no person is asked."""
import datetime as dt

import pytest

from tests.test_quick_grade import SEP, path
from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")

END = "2026-10-14"
DAY = lambda k: (dt.date.fromisoformat(END) - dt.timedelta(k)).isoformat()      # noqa: E731


def item(d, sid="US:AAA", sec="Energy", etf=False):
    return {"it": {"id": sid, "m": sid[:2], "sec": sec}, "r": {"id": sid, "market": sid[:2], "is_etf": etf}, "P": {"d": d}}


def judge(tmp_path, events, d=None, market=None, more=(), results=None, sid="US:AAA", feed=None):
    calm = path(end=END, year=.05, week=.002, noise=.004, spread=.01, seed=5)
    one = item(d or path(end=END, year=.1, week=.01, noise=.004, spread=.01, seed=4), sid)
    H = {"names": {sid: events}, "results": {sid: results} if results else {}, "read": {}}
    return js("newsrules", {"items": [one, *more], "ix": {sid[:2]: {"d": market or calm}}, "H": H, "feed": feed}, tmp_path)


def act(k, firm="UBS", days=2, **q):
    return {"d": DAY(days), "k": k, "firm": firm, "u": "https://www.defenseworld.net/a", **q}


def numbers(tmp_path, *events):
    """what is counted: (upgrades, downgrades, raised targets, cut targets), and the whole answer"""
    w = judge(tmp_path, list(events)).get("US:AAA", {"items": [], "eq": {}})
    return [w["eq"].get(k, 0) for k in ("up", "down", "raised", "cut")], w


def test_analysts_actions_are_counted(tmp_path):
    down, cut, up, up2 = act("down", "UBS", was="buy", now="neutral"), act("cut", "Citi", **{"from": 100, "to": 90}), act("up", "HSBC", now="buy"), act("raise", "BMO", **{"from": 80, "to": 90})
    e, w = numbers(tmp_path, down, cut)
    assert e == [0, 1, 0, 1] and w["cause"][0] == "mixed" and "UBS" in w["cause"][1] and "danger" not in w and len(w["items"]) == 2
    assert numbers(tmp_path, down, act("down", "BTIG"), up, up2)[0] == [1, 2, 1, 0]
    # a small cut, one whose size isn't said, a first opinion, and news older than 5 trading days count for nothing
    assert numbers(tmp_path, act("cut", "Citi", **{"from": 194, "to": 193}), act("cut", "BMO", to=90), act("start", "KBW", now="sell"))[0] == [0, 0, 0, 0]
    assert numbers(tmp_path, act("cut", "Citi", **{"from": 100, "to": 95}))[0] == [0, 0, 0, 1] and numbers(tmp_path, act("down", days=7))[0] == [0] * 4 and numbers(tmp_path, act("down", days=6))[0] == [0, 1, 0, 0]


def test_a_danger_counts_only_when_the_price_confirms_it(tmp_path):
    t = [{"d": DAY(1), "k": "recall", "t": "It recalls 300,000 trucks", "u": "https://www.defenseworld.net/a"}]
    calm = path(end=END, year=.1, week=.01, noise=.004, spread=.01, seed=4)
    fell = {**calm, "c": calm["c"][:-1] + [calm["c"][-2] * .93], "l": calm["l"][:-1] + [calm["c"][-2] * .925]}
    w = judge(tmp_path, t, calm)["US:AAA"]
    assert "danger" not in w and "sure" not in w and "cause" not in w and "300,000" in w["items"][0]["title"] and (w["eq"]["p"], w["eq"]["n"], w["eq"]["k"]) == (0, 1, 0)
    w = judge(tmp_path, t, fell)["US:AAA"]
    assert w["sure"]["d"] == DAY(1) and w["cause"][0] == "lasting" and all("%" in q and DAY(0) in q for q in w["danger"].split(SEP)) and w["eq"]["k"] == -1 and w["eq"]["day"] == DAY(0)
    # the whole market fell as much: the news isn't confirmed. Nor is it when the fall came three days before the news
    index = path(end=END, year=.05, week=.002, noise=.004, spread=.01, seed=5)
    index = {**index, "c": index["c"][:-1] + [index["c"][-2] * .94]}
    early = {**calm, "c": calm["c"][:-4] + [q * .93 for q in calm["c"][-4:]]}
    for w in (judge(tmp_path, t, fell, index)["US:AAA"], judge(tmp_path, t, early)["US:AAA"]):
        assert "danger" not in w and w["eq"]["k"] == 0


def test_the_collected_headlines_are_counted(tmp_path):
    """only stories about it, of newsrooms, the company or official bodies, of the last 5 trading days, from a list read since the last trading day"""
    s = lambda t, days, k="a", w=1: {"t": t, "s": "X", "d": DAY(days) + "T15:00Z", "u": "https://x/" + t[:9], "k": k, "l": "en", "w": w}      # noqa: E731
    items = [s("Acme wins a contract", 0, "r"), s("Acme beats forecasts", 1), s("ACME BEATS FORECASTS", 1), s("Acme jumps", 1, "v"), s("Acme class action", 1, "m"), s("Acme soars with Beta", 1, w=0), s("Acme sued", 2), s("Acme surges", 9)]
    hour = int(dt.datetime.fromisoformat(DAY(0) + "T15:00+00:00").timestamp() // 3600)
    doc = {"nm": ["Acme"], "items": items, "hr": [[hour - 700, 26], [hour - 30, 1], [hour, 3]]}
    feed = {"made": DAY(0) + "T20:00Z", "full": 1, "docs": {"US:AAA": doc}}
    q = judge(tmp_path, [], feed=feed)["US:AAA"]["eq"]
    assert (q["p"], q["n"], q["of"], q["last"], q["month"], q["v"], q["at"]) == (2, 1, 3, 3, 30, 3, DAY(0) + "T20:00Z")
    assert judge(tmp_path, [], feed={**feed, "full": .5})["US:AAA"]["eq"]["v"] is None                    # the 30 days aren't read yet
    old = judge(tmp_path, [], feed={**feed, "made": DAY(1) + "T20:00Z"})["US:AAA"]["eq"]                    # last read before the last trading day: unknown, not "no news"
    assert (old["p"], old["n"], old["of"], old["at"], old["v"]) == (0, 0, 0, None, None)


def test_results_dates_and_a_falling_industry(tmp_path):
    w = judge(tmp_path, [], results=["2026-10-16", "https://x", DAY(1)])["US:AAA"]
    assert w["results"] == {"date": "2026-10-16", "url": "https://x"}
    assert "results" not in judge(tmp_path, [], results=[DAY(3), "https://x", DAY(9)])["US:AAA"]            # already over
    fell = [item(path(end=END, year=-.1, week=-.05, seed=i), f"US:B{i}") for i in range(8)]
    got = judge(tmp_path, [], path(end=END, year=-.1, week=-.06, seed=4), more=fell)
    assert got["US:AAA"]["industry"]["name"] == "Energy" and got["US:AAA"]["industry"]["n"] == 9 and got["US:AAA"]["industry"]["mid"] < -.02
    assert "industry" not in judge(tmp_path, [], path(end=END, year=-.1, week=-.30, seed=4), more=fell)["US:AAA"]      # it fell far more than its industry
    assert "industry" not in judge(tmp_path, [], path(end=END, year=-.1, week=-.06, seed=4), more=fell[:5])["US:AAA"]  # too few to speak of an industry


def test_every_action_is_told_in_both_wordings_with_the_same_numbers(tmp_path):
    import re
    ev = [act("down", "Wells Fargo & Company", was="overweight", now="equal weight", **{"from": 485, "to": 365}), act("up", "HSBC", now="buy", to=35), act("cut", "Citi", now="buy", **{"from": 192.5, "to": 189}), act("raise", "BMO", to=1355), act("start", "KBW", now="outperform", to=20), act("down", "CLSA")]
    for t in js("newsrules", {"told": ev, "market": "US"}, tmp_path):
        a, b = t.split(SEP)
        assert re.findall(r"[\d.,]+\d", a) == re.findall(r"[\d.,]+\d", b) and "undefined" not in t and "null" not in t, t
    assert "HK$600" in js("newsrules", {"told": [act("raise", "UBS", **{"from": 550, "to": 600})], "market": "HK"}, tmp_path)[0]


def test_an_upgrade_says_its_target_and_the_20_days_before_it_and_no_points_change(tmp_path):
    """the target only when it is stated; the return ends with the last close before the day of the action, dividends taken off"""
    d = path(end=END, year=.1, week=.01, noise=.004, spread=.01, seed=4)
    days = [(dt.date(1970, 1, 1) + dt.timedelta(t)).isoformat() for t in d["t"]]
    for k, days_ago, target in [("up", 0, {}), ("up", 2, {"from": 40, "to": 48}), ("down", 3, {"to": 31.5}), ("down", 6, {})]:
        e, i = act(k, "UBS", days_ago, was="hold", now="buy" if k == "up" else "sell", **target), max(n for n, q in enumerate(days) if q < DAY(days_ago))
        x, w = d["c"][i] / d["c"][i - 20] - 1, judge(tmp_path, [e], d)["US:AAA"]
        want = f"{'+' if x > 0 else '−'}{abs(x) * 100:.1f}%"
        day = lambda q: f"{dt.date.fromisoformat(q):%b} {int(q[8:])}"      # noqa: E731
        for t in w["items"][0]["title"].split(SEP) + w["act"][k].split(SEP) + (w["cause"][1].split(SEP) if k == "down" else []):
            assert want in t and f"close of {day(days[i - 20])} to close of {day(days[i])}, 2026" in t, t
            assert ("US$" in t and (" given: US$48 (before: US$40)" in t or " given: US$31.50" in t)) if target else "no target" in t, t
        assert (w["eq"]["up"], w["eq"]["down"]) == ((1, 0) if k == "up" else (0, 1))
    short = {k: v[-15:] for k, v in d.items() if isinstance(v, list)}                                     # too few days: said, not guessed
    assert js("newsmath", {"before": [[short["t"], short["c"], short["t"][-1]]]}, tmp_path)["before"] == [None]
