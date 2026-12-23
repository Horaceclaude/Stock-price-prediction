"""The fixed news rules (scripts/news_rules.js): what an analyst's action or a key word costs, and when. No AI and no person is asked."""
import datetime as dt

import pytest

from tests.test_quick_grade import SEP, path
from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")

END = "2026-10-14"
DAY = lambda k: (dt.date.fromisoformat(END) - dt.timedelta(k)).isoformat()      # noqa: E731


def item(d, sid="US:AAA", sec="Energy", etf=False):
    return {"it": {"id": sid, "m": sid[:2], "sec": sec}, "r": {"id": sid, "market": sid[:2], "is_etf": etf}, "P": {"d": d}}


def judge(tmp_path, events, d=None, market=None, more=(), results=None, sid="US:AAA"):
    calm = path(end=END, year=.05, week=.002, noise=.004, spread=.01, seed=5)
    one = item(d or path(end=END, year=.1, week=.01, noise=.004, spread=.01, seed=4), sid)
    H = {"names": {sid: events}, "results": {sid: results} if results else {}, "read": {}}
    return js("newsrules", {"items": [one, *more], "ix": {sid[:2]: {"d": market or calm}}, "H": H}, tmp_path)


def act(k, firm="UBS", days=2, **q):
    return {"d": DAY(days), "k": k, "firm": firm, "u": "https://www.defenseworld.net/a", **q}


def effects(tmp_path, *events):
    w = judge(tmp_path, list(events)).get("US:AAA", {"items": []})
    return [x["effect"] for x in w["items"]], w


def test_downgrades_and_target_cuts_have_fixed_points_and_better_opinions_cancel_them(tmp_path):
    down, cut, up, up2 = act("down", "UBS", was="buy", now="neutral"), act("cut", "Citi", **{"from": 100, "to": 90}), act("up", "HSBC", now="buy"), act("raise", "BMO", **{"from": 80, "to": 90})
    e, w = effects(tmp_path, down, cut)
    assert sorted(e) == [-3, -2] and w["cause"][0] == "mixed" and "UBS" in w["cause"][1] and "danger" not in w
    assert effects(tmp_path, down, up)[0] == [0, 0] and effects(tmp_path, cut, up2)[0] == [0, 0] and effects(tmp_path, up, up2)[0] == [0, 0]
    assert sorted(effects(tmp_path, down, act("down", "BTIG"), up)[0]) == [-3, 0, 0]
    # a small cut, one whose size isn't said, a first opinion, and news older than 5 trading days cost nothing
    assert effects(tmp_path, act("cut", "Citi", **{"from": 194, "to": 193}), act("cut", "BMO", to=90), act("start", "KBW", now="sell"))[0] == [0, 0, 0]
    assert effects(tmp_path, act("cut", "Citi", **{"from": 100, "to": 95}))[0] == [-2] and effects(tmp_path, act("down", days=7))[0] == [] and effects(tmp_path, act("down", days=6))[0] == [-3]


def test_bad_news_counts_more_when_the_price_confirms_it(tmp_path):
    t = [{"d": DAY(1), "k": "recall", "t": "It recalls 300,000 trucks", "u": "https://www.defenseworld.net/a"}]
    calm = path(end=END, year=.1, week=.01, noise=.004, spread=.01, seed=4)
    fell = {**calm, "c": calm["c"][:-1] + [calm["c"][-2] * .93], "l": calm["l"][:-1] + [calm["c"][-2] * .925]}
    w = judge(tmp_path, t, calm)["US:AAA"]
    assert w["items"][0]["effect"] == -2 and "danger" not in w and "cause" not in w and "300,000" in w["items"][0]["title"]
    w = judge(tmp_path, t, fell)["US:AAA"]
    assert w["items"][0]["effect"] == -4 and w["cause"][0] == "lasting" and all("%" in q and DAY(0) in q for q in w["danger"].split(SEP))
    # the whole market fell as much: the news isn't confirmed. Nor is it when the fall came three days before the news
    index = path(end=END, year=.05, week=.002, noise=.004, spread=.01, seed=5)
    index = {**index, "c": index["c"][:-1] + [index["c"][-2] * .94]}
    assert judge(tmp_path, t, fell, index)["US:AAA"]["items"][0]["effect"] == -2
    early = {**calm, "c": calm["c"][:-4] + [q * .93 for q in calm["c"][-4:]]}
    assert judge(tmp_path, t, early)["US:AAA"]["items"][0]["effect"] == -2


def test_results_dates_and_a_falling_industry(tmp_path):
    w = judge(tmp_path, [], results=["2026-10-16", "https://x", DAY(1)])["US:AAA"]
    assert w["results"] == {"date": "2026-10-16", "url": "https://x"}
    assert "US:AAA" not in judge(tmp_path, [], results=[DAY(3), "https://x", DAY(9)])                     # already over
    fell = [item(path(end=END, year=-.1, week=-.05, seed=i), f"US:B{i}") for i in range(8)]
    got = judge(tmp_path, [], path(end=END, year=-.1, week=-.06, seed=4), more=fell)
    assert got["US:AAA"]["industry"]["name"] == "Energy" and got["US:AAA"]["industry"]["n"] == 9 and got["US:AAA"]["industry"]["mid"] < -.02
    assert "US:AAA" not in judge(tmp_path, [], path(end=END, year=-.1, week=-.30, seed=4), more=fell)      # it fell far more than its industry
    assert "US:AAA" not in judge(tmp_path, [], path(end=END, year=-.1, week=-.06, seed=4), more=fell[:5])  # too few to speak of an industry


def test_every_action_is_told_in_both_wordings_with_the_same_numbers(tmp_path):
    import re
    ev = [act("down", "Wells Fargo & Company", was="overweight", now="equal weight", **{"from": 485, "to": 365}), act("up", "HSBC", now="buy", to=35), act("cut", "Citi", now="buy", **{"from": 192.5, "to": 189}), act("raise", "BMO", to=1355), act("start", "KBW", now="outperform", to=20), act("down", "CLSA")]
    for t in js("newsrules", {"told": ev, "market": "US"}, tmp_path):
        a, b = t.split(SEP)
        assert re.findall(r"[\d.,]+\d", a) == re.findall(r"[\d.,]+\d", b) and "undefined" not in t and "null" not in t, t
    assert "HK$600" in js("newsrules", {"told": [act("raise", "UBS", **{"from": 550, "to": 600})], "market": "HK"}, tmp_path)[0]
