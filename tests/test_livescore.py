"""What the website says about the live quick-trade scores (site/livescore.js):
- today's live score is shown only when it is newer than the closing one, and an old score is never called current;
- prices older than 20 (US) or 30 (Hong Kong) trading minutes get a warning; the lunch break doesn't count;
- "not updated — data unavailable" with the reason when no fresh data came in;
- new and lost Buys, what changed since the update before and since the last close, today's history;
- both wordings (Pro and Plain) carry the same numbers.
Needs Node.js (present on GitHub's runners); skipped where it is missing."""
import json
import re
from html.parser import HTMLParser

import pytest

from tests.test_live_grades import at, news, quotes, run, site
from tests.test_site_js import NODE, js
from tests.test_wording import one_sided

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
NOT = "not updated — data unavailable"
DAY = "2026-12-23"                       # a Wednesday; the closing data ends on Tuesday December 22


class Pairs(HTMLParser):
    """the two wordings of a piece of page HTML: every element of class lp (Pro) with the element of class ln (Plain) after it"""
    def __init__(self, html):
        super().__init__()
        self.stack, self.out, self.titles, self.shown = [], [], [], []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for k in [x[8:] for x in a if x.startswith("data-lp-")]:
            self.titles.append((a["data-lp-" + k], a["data-ln-" + k]))
        if tag in ("br", "line", "path", "rect", "circle", "input"):
            return
        cls = (a.get("class") or "").split()
        kind = "lp" if "lp" in cls else "ln" if "ln" in cls else None
        self.stack.append((tag, kind))
        if kind and sum(1 for _, k in self.stack if k) == 1:
            self.out.append([kind, ""])

    def handle_endtag(self, tag):
        while self.stack and self.stack.pop()[0] != tag:
            pass

    def handle_data(self, text):
        kinds = [k for _, k in self.stack if k]
        if kinds:
            self.out[-1][1] += text
        if "lp" not in kinds:
            self.shown.append(text)

    def pairs(self):
        assert [k for k, _ in self.out] == ["lp", "ln"] * (len(self.out) // 2), self.out[:4]
        return [(a[1], b[1]) for a, b in zip(self.out[::2], self.out[1::2])] + self.titles

    def plain(self):
        return re.sub(r"\s+", " ", "".join(self.shown))


def same_numbers(html):
    for a, b in Pairs(html).pairs():
        assert bool(a.strip()) == bool(b.strip()), (a, b)
        assert not any(one_sided(a, b)), (one_sided(a, b), a, b)


def strip(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t)).strip()


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """closing data of December 22 for both markets, and their closing scores as the full update stores them"""
    tmp = tmp_path_factory.mktemp("world")
    roots = {m: site(tmp, m, name=m) for m in ("US", "HK")}
    rows = {}
    for root in roots.values():
        rows.update({x["id"]: x["row"] for x in js("qgbuild", {"dir": str(root)}, tmp)["rows"] if x})
    G = {"version": 4, "generated": "2026-12-22T21:40:00.000Z", "market": {m: {"day": "2026-12-22"} for m in roots}, "rows": rows}
    return {"tmp": tmp, "roots": roots, "G": G}


def day(world, market, *steps, date=DAY):
    """the live file after the last of these updates"""
    return run(world["tmp"], world["roots"][market], market, date, *steps)[-1]


def view(world, market, now, D=None, ids=(), ST=None, G=None, date=DAY):
    v = {"G": G or world["G"], "D": {market: D} if D else {}, "ST": ST, "now": at(market, date, now), "ids": list(ids)}
    x, = js("livescore", {"views": [v]}, world["tmp"])
    for m in x["markets"].values():
        for a, b in [m["text"], *m["warnings"]]:
            assert not any(one_sided(a, b)), (one_sided(a, b), a, b)
    return x


def status(market, date, nxt, session="regular"):
    import datetime as dt
    return {"markets": {market: {"session": session, "next": dt.datetime.fromtimestamp(at(market, date, nxt), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}}}


# ---------------------------------------------------------------------- the state over the day
def test_a_live_update_says_when_and_how_late(world):
    d = day(world, "US", ("12:00", quotes(world["roots"]["US"], "US", DAY, "12:00", move=.01), None))
    x = view(world, "US", "12:03", d, ["US:S5"], status("US", DAY, "12:05"))["markets"]["US"]
    assert x["kind"] == "live" and x["ses"] == "regular" and x["age"] == 4 and not x["old"] and x["delay"] == 1 and x["warnings"] == []
    pro, plain = map(strip, x["text"])
    assert pro.startswith("US: live scores. Last updated Wed, Dec 23, 2026, 12:00 New York time") and "newest trade 11:59, quoted within 2 minutes of the trade" in pro
    assert "Next update about 12:05." in pro and "57 of 57 securities recalculated from today's prices." in pro
    assert plain.startswith("US: the scores follow the market now.") and "with prices up to 11:59" in plain
    assert "live-dot on" in x["html"]


def test_hong_kong_prices_are_fifteen_minutes_late_and_the_page_says_so(world):
    root = world["roots"]["HK"]
    d = day(world, "HK", ("10:30", quotes(root, "HK", DAY, "10:30", move=.01, late=840), None))
    x = view(world, "HK", "10:31", d)["markets"]["HK"]
    assert x["delay"] == 15 and "quoted 15 minutes after the trade" in x["text"][0] and "15 minutes late" in x["text"][1] and not x["old"]
    # in the lunch break the morning's last prices are shown as such, and the break doesn't make them old
    lunch = day(world, "HK", ("12:20", quotes(root, "HK", DAY, "12:20", late=1200), None))
    a, b, c = (view(world, "HK", t, lunch)["markets"]["HK"] for t in ("12:40", "13:10", "13:35"))
    assert "lunch break (12:00–13:00 HKT)" in a["text"][0] and a["delay"] is None and a["age"] == 1
    assert b["age"] == 11 and not b["old"] and c["age"] == 36 and c["old"] and "36 trading minutes ago (limit: 30)" in c["warnings"][0][0]


def test_prices_older_than_the_limit_get_a_warning(world):
    d = day(world, "US", ("12:00", quotes(world["roots"]["US"], "US", DAY, "12:00"), None))
    a, b, c = (view(world, "US", t, d)["markets"]["US"] for t in ("12:19", "12:20", "15:59"))
    assert a["age"] == 20 and not a["old"] and a["warnings"] == [] and "live-dot on" in a["html"]
    assert b["age"] == 21 and b["old"] and "updates are late" in b["text"][0] and "live-dot on" not in b["html"]
    assert "the newest trade is from 11:59 New York time, 21 trading minutes ago (limit: 20)" in b["warnings"][0][0] and "ls-bad" in b["html"]
    assert c["age"] == 240 and "live scores" not in c["text"][0]


def test_the_closing_score_is_never_called_live(world):
    a, b, c, e = (view(world, "US", t)["markets"]["US"] for t in ("08:00", "09:45", "09:55", "17:00"))
    assert not a["live"] and strip(a["text"][0]).startswith("US: scores at the close of Tue, Dec 22, 2026 (official closing prices). Live scores start with the opening today at 09:30 New York time")
    assert b["age"] == 15 and not b["missing"]                    # the first update may still come
    assert c["missing"] and c["old"] and f"US: {NOT}." in strip(c["text"][0]) and "close of Tue, Dec 22, 2026" in c["text"][0] and c["html"].count("⚠") == 1
    assert e["missing"]                                           # the day is over and nothing ever came
    weekend = view(world, "US", "12:00", date="2026-12-26")["markets"]["US"]
    holiday = view(world, "US", "12:00", date="2026-12-25")["markets"]["US"]
    assert weekend["age"] is None and holiday["age"] is None and not holiday["missing"] and "on Monday at 09:30" in holiday["text"][0]


def test_no_fresh_prices_for_the_whole_market(world):
    root = world["roots"]["US"]
    d = day(world, "US", ("10:00", quotes(root, "US", DAY, "10:00", move=.01), None), ("10:05", None, None))
    v = view(world, "US", "10:06", d, ["US:S5"])
    x = v["markets"]["US"]
    assert x["kind"] == "off" and f"US: {NOT} at Wed, Dec 23, 2026, 10:05 New York time" in strip(x["text"][0]) and "the price source delivered no fresh price" in x["text"][0]
    assert "the last good scores, updated 10:00 New York time" in x["text"][0] and x["html"].startswith('<div class="ls-bad">⚠')
    s5 = v["ids"]["US:S5"]
    assert any(m[1] == "not updated" for m in s5["marks"]) and "▲" not in s5["cell"] and "▼" not in s5["cell"]
    first = day(world, "US", ("10:00", None, None))
    assert "scores at the close of Tue, Dec 22, 2026" in view(world, "US", "10:01", first)["markets"]["US"]["text"][0]


def test_an_outage_in_the_middle_of_the_day_is_not_called_the_opening(world):
    root = world["roots"]["US"]
    q = quotes(root, "US", DAY, "11:00", move=.01)
    d = day(world, "US", ("11:00", q, None), ("11:05", q, None), ("11:20", q, None))
    v = view(world, "US", "11:21", d, ["US:S5"], status("US", DAY, "11:40"))
    x, s5 = v["markets"]["US"], v["ids"]["US:S5"]
    pro, plain = map(strip, x["text"])
    assert x["kind"] == "off" and pro == f"US: {NOT} at Wed, Dec 23, 2026, 11:20 New York time: the price source delivered no fresh price. Shown: the last good scores, updated 11:00 New York time. Next update about 11:40."
    assert "awaited" not in pro and "waiting" not in plain and "last good scores, from 11:00 New York time" in plain
    assert "the newest trade is from 10:59 New York time, 22 trading minutes ago (limit: 20)" in x["warnings"][0][0]
    # the row: marked, with the price its score belongs to and the time of that price
    assert any(m[1] == "not updated" for m in s5["marks"]) and "+1.0%" in s5["price"] and "10:59" in s5["price"] and "close" not in strip(s5["price"])
    # a large part of the market without fresh prices is said too
    part = quotes(root, "US", DAY, "11:20", move=.01, skip=[f"US:S{k}" for k in range(20)])
    y = view(world, "US", "11:21", day(world, "US", ("11:00", q, None), ("11:20", part, None)))["markets"]["US"]
    assert y["kind"] == "live" and any(f"20 of 57 securities: {NOT}." in w[0] for w in y["warnings"])


def test_the_first_minutes_of_the_day_without_a_live_file(world):
    a, b = view(world, "US", "09:31")["markets"]["US"], view(world, "HK", "09:32")["markets"]["HK"]
    assert strip(a["text"][0]) == "US: open, first prices awaited. Shown: scores at the close of Tue, Dec 22, 2026." and "Thursday" not in a["text"][0] and a["warnings"] == []
    assert "open, first prices awaited" in b["text"][0] and "arrive about 09:50" in b["text"][0]


def test_the_first_minutes_after_the_lunch_break(world):
    root = world["roots"]["HK"]
    d = day(world, "HK", ("12:20", quotes(root, "HK", DAY, "12:20", late=1200), None))
    a = view(world, "HK", "13:05", d, (), status("HK", DAY, "13:10"))["markets"]["HK"]
    assert "trading has resumed, first afternoon prices awaited" in a["text"][0] and "about 13:20" in a["text"][0] and a["warnings"] == []
    e = day(world, "HK", ("12:20", quotes(root, "HK", DAY, "12:20", late=1200), None), ("13:20", quotes(root, "HK", DAY, "13:20", late=840), None))
    assert "live scores" in view(world, "HK", "13:21", e)["markets"]["HK"]["text"][0]


def test_before_the_first_trade_and_after_the_close(world):
    root = world["roots"]["HK"]
    early = quotes(root, "HK", DAY, "09:35")
    for q in early["q"].values():
        q[2], q[3] = at("HK", "2026-12-22", "16:08"), None        # the delayed source still has yesterday's last trades
    d = day(world, "HK", ("09:35", early, None))
    x = view(world, "HK", "09:36", d)["markets"]["HK"]
    assert x["kind"] == "wait" and "open, first prices awaited" in x["text"][0] and "15 minutes" in x["text"][0] and "about 09:50" in x["text"][0]
    # before the opening, the file of the new day is there already: the short line above the list names the day of the prices, not the new day
    dawn = view(world, "HK", "08:30", day(world, "HK", ("08:30", early, None)))["markets"]["HK"]
    assert dawn["kind"] == "wait" and dawn["today"] and "closing prices of Tue, Dec 22." in dawn["line"] and "Dec 22, 2026" in dawn["text"][1] and "Dec 23" not in dawn["line"]
    late = view(world, "HK", "10:05", d)["markets"]["HK"]
    assert late["old"] and "No price of today has arrived, 35 minutes after the opening (limit: 30)" in late["warnings"][0][0]
    us = world["roots"]["US"]
    end = day(world, "US", ("15:55", quotes(us, "US", DAY, "15:55"), None), ("16:06", quotes(us, "US", DAY, "16:06", session="post"), None))
    y = view(world, "US", "16:40", end)["markets"]["US"]
    assert y["kind"] == "over" and strip(y["text"][0]).startswith("US: closed. The scores use the day's last prices.") and "about 17:25 New York time" in y["text"][0]
    assert not y["old"] and y["warnings"] == []


def test_updates_that_stopped_before_the_end_are_not_called_the_last_prices(world):
    us, hk = world["roots"]["US"], world["roots"]["HK"]
    d = day(world, "HK", ("10:55", quotes(hk, "HK", DAY, "10:55", late=900), None))
    x = view(world, "HK", "12:20", d)["markets"]["HK"]                                  # lunch
    assert strip(x["text"][0]).startswith("Hong Kong: lunch break (12:00–13:00 HKT). The updates stopped before that: the scores use prices up to 10:39 HKT, not the morning's last ones.")
    assert len(x["warnings"]) == 1 and "may be out of date" in x["warnings"][0][0] and "live-dot on" not in x["html"]
    e = day(world, "US", ("14:00", quotes(us, "US", DAY, "14:00"), None))
    y = view(world, "US", "16:40", e)["markets"]["US"]
    assert "trading has ended. The updates stopped before that: the scores use prices up to 13:59 New York time, not the day's last ones." in strip(y["text"][0])
    z = view(world, "US", "08:00", e, date="2026-12-24")["markets"]["US"]                # the next morning, and the full update has not come either
    assert re.search(r"prices up to Wed,? Dec 23, 13:59 New York time", strip(z["text"][0])) and "today" not in strip(z["text"][0]) and len(z["warnings"]) == 1
    # the morning's last prices are there: nothing to warn about
    f = day(world, "HK", ("12:20", quotes(hk, "HK", DAY, "12:20", late=1200), None))
    v = view(world, "HK", "12:40", f)["markets"]["HK"]
    assert "The scores use the morning's last prices." in v["text"][0] and v["warnings"] == []


def test_news_that_could_not_be_read(world):
    d = day(world, "US", ("12:00", quotes(world["roots"]["US"], "US", DAY, "12:00"), news(at("US", DAY, "12:00"), ago=2 * 3600)))
    w, = view(world, "US", "12:01", d)["markets"]["US"]["warnings"]
    assert "has not been read completely since 10:00 New York time" in w[0] and "no Buy is possible" in w[0]


# ---------------------------------------------------------------------- which score is the current one
def test_the_newer_of_the_live_and_the_closing_score_is_shown(world):
    root, G = world["roots"]["US"], world["G"]
    d = day(world, "US", ("10:00", quotes(root, "US", DAY, "10:00", move=.03), None), ("16:06", quotes(root, "US", DAY, "16:06", move=.03, session="post"), None))
    i = max((k for k in d["rows"] if k != "US:SPY"), key=lambda k: abs(d["rows"][k]["g"] - G["rows"][k]["g"]))
    assert d["rows"][i]["g"] != G["rows"][i]["g"]
    a = view(world, "US", "16:10", d, [i])["ids"][i]
    assert a["row"]["g"] == d["rows"][i]["g"] and a["track"]["day"] == DAY
    # the full update of that day is in: its closing score takes over, today's history stays
    G2 = {**G, "generated": "2026-12-23T22:30:00.000Z", "market": {"US": {"day": DAY}, "HK": {"day": "2026-12-22"}}}
    b = view(world, "US", "17:40", d, [i], G=G2)["ids"][i]
    assert b["row"]["g"] == G["rows"][i]["g"] and b["track"]["hi"] == a["track"]["hi"] and b["marks"] == [] and b["update"] is None
    assert f"How the score moved on Wed, Dec 23" in b["box"]
    # an older day's live file is never used once a newer closing score exists
    G3 = {**G2, "market": {"US": {"day": "2026-12-24"}, "HK": {"day": "2026-12-23"}}}
    c = view(world, "US", "17:40", d, [i], G=G3, date="2026-12-24")["ids"][i]
    assert c["row"]["g"] == G["rows"][i]["g"] and c["track"] is None and "ls-chart" not in c["box"]
    # without any live file the closing scores are there
    assert view(world, "US", "10:00", None, [i])["ids"][i]["row"]["g"] == G["rows"][i]["g"]
    # the closing scores with later news win over the closing scores, but not when a run that began before a change of the rules made them
    late, made = {**d, "base": DAY, "generated": "2026-12-23T23:00:00Z"}, {**G2, "history": {**(G2.get("history") or {}), "made": d["rules"]}}
    assert d["rules"] and view(world, "US", "18:01", late, [i], G=made)["ids"][i]["row"]["g"] == d["rows"][i]["g"]
    for old in ({**late, "rules": "2026-12-01"}, {k: v for k, v in late.items() if k != "rules"}):
        assert view(world, "US", "18:01", old, [i], G=made)["ids"][i]["row"]["g"] == G["rows"][i]["g"]


def test_live_scores_made_by_older_rules_never_show_a_buy(world):
    """December 31, 2026: the rule for a Buy changed at noon, and the live run of that day went on with the old one. Its scores are shown, but none as a Buy"""
    d, G = day(world, "US", ("16:06", quotes(world["roots"]["US"], "US", DAY, "16:06", session="post"), None)), world["G"]
    a, b, c = [k for k in d["rows"] if k != "US:SPY"][:3]
    for k, g, v in ((a, 88, "Buy"), (b, 69, "Watch"), (c, 58, "Avoid")):
        d["rows"][k].update(g=g, v=v); d["rows"][k]["lv"].update(cl=70, hi=[[600, g]], pv=[600, g])
    made = {**G, "history": {**(G.get("history") or {}), "made": "2027-01-01"}}
    x = view(world, "US", "16:10", d, [a, b, c], G=made)["ids"]
    for k in (a, b):
        assert (x[k]["row"]["g"], x[k]["row"]["v"], x[k]["row"]["cap"]) == (64, "Watch", 64) and "older" not in x[k]["row"]["gates"][0] and "before the last change" in x[k]["row"]["gates"][0]
        assert x[k]["track"]["hi"] == [[600, 64]] and x[k]["close"]["from"] == 64
    assert (x[c]["row"]["g"], x[c]["row"]["v"]) == (58, "Avoid") and x[c]["row"]["gates"] == d["rows"][c]["gates"]
    same = view(world, "US", "16:10", d, [a, b], G={**G, "history": {**(G.get("history") or {}), "made": d["rules"]}})["ids"]
    assert same[a]["row"]["g"] == 88 and same[a]["row"]["v"] == "Buy" and same[b]["row"]["g"] == 69


# ---------------------------------------------------------------------- what changed
def test_new_and_lost_buys_are_highlighted(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("buys")
    root, date = site(tmp, end="2026-12-23"), "2026-12-24"
    q1, q2 = quotes(root, "US", date, "10:00"), quotes(root, "US", date, "10:05", move=.001)
    a, = run(tmp, root, "US", date, ("10:00", q1, None), earned=True)
    new = [m for m in a["moves"] if m[3] == "Buy"]
    i = new[0][1]
    bad = {i: [{"d": date, "t": "10:01", "k": "restate", "f": "8-K", "i": "4.02", "u": "https://www.sec.gov/Archives/edgar/data/1/000000000126000009/x.htm", "seen": at("US", date, "10:03")}]}
    _, b = run(tmp, root, "US", date, ("10:00", q1, None), ("10:05", q2, news(at("US", date, "10:05"), bad)), earned=True)
    G = {"version": 4, "generated": "2026-12-23T21:40:00.000Z", "market": {"US": {"day": "2026-12-23"}, "HK": {"day": "2026-12-23"}}, "rows": a["rows"]}
    w = {"tmp": tmp, "G": G}
    x, y = view(w, "US", "10:01", a, [i], date=date), view(w, "US", "10:06", b, [i, new[1][1]], date=date)
    g = x["ids"][i]
    assert g["move"] == {"now": True, "at": 600, "from": new[0][4], "to": new[0][5]}
    assert g["marks"][0][:2] == ["good", "NEW BUY 10:00"] and "New Buy today:" in g["box"] and "about 4 in 10" in g["box"] and "before 10:30" in g["box"]
    best = max(new, key=lambda m: m[5])[1]
    assert f"new Buy today ({len(new)})" in x["day"] and f"<a>{best}</a>" in x["day"] and (len(new) <= 12 or f"and {len(new) - 12} more" in x["day"])
    lost = y["ids"][i]
    assert lost["move"]["now"] is False and lost["marks"][0][:2] == ["bad", "NO LONGER BUY 10:05"] and "No longer a Buy:" in lost["box"]
    assert "no longer a Buy (1)" in y["day"] and y["ids"][new[1][1]]["move"]["now"] is True
    # what changed since the update before: the parts add up to the change of the unrounded score
    u, r = lost["update"], b["rows"][i]
    assert (u["from"], u["to"], u["at"], u["labels"]) == (new[0][5], r["g"], 600, ["Buy", r["v"]]) and u["d"] == u["to"] - u["from"]
    assert "<b>Since the update before (10:00):</b>" in lost["box"] and "label Buy → " in lost["box"]
    # the filing that caused it: new since the update before
    assert "new since the last update" in lost["box"] and "sec.gov" in lost["box"] and any(m[1] == "news 1" for m in lost["marks"])
    for v in (x, y):
        same_numbers(v["day"])
        for k in v["ids"].values():
            same_numbers(k["box"] + k["cell"] + k["price"])


def test_a_fall_to_a_low_level_and_the_days_numbers(world):
    root, i = world["roots"]["US"], "US:S30"
    step = lambda hm, x: (hm, quotes(root, "US", DAY, hm, moves={i: x}), None)     # noqa: E731
    d = day(world, "US", step("10:00", 0), step("11:00", -.09))
    v = view(world, "US", "11:01", d, [i, "US:S5"])
    x, lv = v["ids"][i], d["rows"][i]["lv"]
    text = Pairs(x["box"]).plain()
    assert any(m[1] == "low since 11:00" for m in x["marks"]) and "It fell to a low level today at 11:00 New York time and is still there" in text
    assert "−9.0% since the last closing price" in text and f"lowest USD {lv['l']:.2f}, highest USD {lv['h']:.2f}" in text
    assert "fell to a low level today: <a>US:S30</a> (11:00, score" in v["day"]
    assert "It has not newly dropped to a low level today." in Pairs(v["ids"]["US:S5"]["box"]).plain()
    same_numbers(x["box"])
    # the list and the chart: a step for every change, the closing score as the start, both limits drawn
    assert x["track"]["hi"] == lv["hi"] and f"{lv['hi'][-1][1]} at 11:00" in x["spark"]
    c = json.loads(re.search(r'data-ls-chart="([^"]*)"', x["chart"]).group(1).replace("&quot;", '"'))
    assert c["p"][0] == [570, lv["cl"]] and c["p"][-1][0] == 660 and c["lo"] <= min(lv["cl"], lv["hi"][-1][1], 60) and c["hi"] >= 65
    assert "Buy 65" in x["chart"] and "Watch 60" in x["chart"] and "NaN" not in x["chart"] + x["spark"] + x["box"]
    assert x["list"].count("<tr>") == len(lv["hi"]) + 2


def test_a_limit_that_holds_the_score_is_named(world):
    """Too jumpy (a typical day's move above 10%) holds a score at 49: the change line must say why it fell although its parts didn't"""
    d = day(world, "US", ("10:00", quotes(world["roots"]["US"], "US", DAY, "10:00"), None), ("10:05", quotes(world["roots"]["US"], "US", DAY, "10:05"), None))
    i, now = "US:S50", dict(d["rows"]["US:S50"])
    raw = sum(now["pts"].values())
    now.update(g=20, raw=round(raw), cap=20, v="Avoid", lv={**now["lv"], "pv": [600, round(raw)], "pp": list(now["pts"].values())})
    v = view(world, "US", "10:06", {**d, "rows": {**d["rows"], i: now}}, [i])["ids"][i]
    assert v["update"]["held"] == {"on": 20, "sum": round(raw)} and f"a limit holds the score at 20 (its parts add up to {round(raw)}" in v["box"]
    now.update(g=round(raw), lv={**now["lv"], "pv": [600, 20]})
    v = view(world, "US", "10:06", {**d, "rows": {**d["rows"], i: now}}, [i])["ids"][i]
    assert v["update"]["held"] == {"off": 20} and "the limit that held the score at 20 no longer applies" in v["box"]
    same_numbers(v["box"])


def test_a_security_without_fresh_or_fitting_prices(world):
    root, i, k = world["roots"]["US"], "US:S7", "US:S8"
    q = quotes(root, "US", DAY, "11:00", move=.01, prev={i: 1.234}, skip=[k])
    q["q"]["US:S9"][2] -= 3000                                      # last traded 50 minutes before the others
    v = view(world, "US", "11:01", day(world, "US", ("11:00", q, None)), [i, k, "US:S9"])
    a, b, c = (Pairs(v["ids"][s]["box"]).plain() for s in (i, k, "US:S9"))
    ours = json.loads((root / "prices" / "US_S7.json").read_text())["d"]["c"][-1]
    assert f"This one: {NOT}." in a and f"(USD 1.23; official: USD {ours:.2f})" in a and "the score from the closing price of Tue, Dec 22" in a
    assert f"This one: {NOT}." in b and "the price source gave no fresh price" in b
    assert "It was last traded at 10:09 New York time; nobody has traded it since then." in c
    assert v["markets"]["US"]["text"][0].count("2 not updated") == 1
    for s in v["ids"].values():
        same_numbers(s["box"])


def test_the_lunch_and_noon_updates_are_listed(world):
    hk, us = world["roots"]["HK"], world["roots"]["US"]
    d = day(world, "HK", ("12:20", quotes(hk, "HK", DAY, "12:20", move=.01, late=1200), None))
    x = view(world, "HK", "12:30", d)["day"]
    assert "Hong Kong lunch-break update" in x and "(12:20 HKT, prices up to 11:59)" in x
    n = view(world, "US", "12:10", day(world, "US", ("12:05", quotes(us, "US", DAY, "12:05", move=.01), None)))["day"]
    assert "New York noon update" in n and "(12:05 New York time, prices up to 12:04)" in n
    same_numbers(x + n)
