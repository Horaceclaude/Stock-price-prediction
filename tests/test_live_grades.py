"""The quick-trade score during market hours (scripts/live_grades.js):
- the day so far counts as today's bar, so the score at the end of the day is exactly the score the closing data gives;
- a price that wasn't read at this update, or a previous close that isn't ours, is never used: the last good score stays, marked
  "not updated" with the reason;
- a dividend that starts today is added back, a split or a wrong previous close is refused;
- news newer than the price, or news that couldn't be read for an hour, stops a Buy;
- the day's history, new and lost Buys, the lunch break and noon updates, half days and the full update after the close.
Needs Node.js (present on GitHub's runners); skipped where it is missing."""
import datetime as dt
import json
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from tests.test_quick_grade import as_if_earned, day, iso, path, stock
from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
ROOT = Path(__file__).resolve().parents[1]
SEP = "\u2063"
ZONE = {"US": ZoneInfo("America/New_York"), "HK": ZoneInfo("Asia/Hong_Kong")}
FUND = {"US": "US:SPY", "HK": "HK:2800"}


def at(market, date, hm, sec=20):
    """UTC seconds of a time on the exchange's clock"""
    h, m = map(int, hm.split(":"))
    return int(dt.datetime.fromisoformat(date).replace(hour=h, minute=m, second=sec, tzinfo=ZONE[market]).timestamp())


def site(tmp_path, market="US", end="2026-12-22", n=56, div=None, name="data", more=None, filings=None):
    """A small website data folder whose last closing day is `end`; more: bars to add, {id: (o, h, l, c, v)} on day `more["day"]`"""
    root, index, ids = tmp_path / name, [], []
    for sub in ("stocks", "prices"):
        (root / sub).mkdir(parents=True)
    step = None if market == "US" else .01
    for k in range(-1, n):
        fund = k < 0
        sid = FUND[market].split(":")[1] if fund else f"S{k}" if market == "US" else f"{k + 1:04d}"
        d = path(end, year=.1 if fund else -.45 + .025 * k, week=0 if fund else -.02 + .001 * k, noise=.007 if fund else .012, seed=k + 5, step=step)
        i, r = f"{market}:{sid}", None
        if more and i in more:
            o, h, l, c, v = more[i]
            for key, x in zip("tohlcv", (day(more["day"]), o, h, l, c, v)):
                d[key].append(x)
        r = stock(d, market=market, sid=sid, is_etf=fund, spread=.0001 if market == "US" else .002, fees=.000014 if market == "US" else .0014)
        index.append({"id": i, "m": market, "s": sid})
        (root / "stocks" / f"{market}_{sid}.json").write_text(json.dumps(r))
        (root / "prices" / f"{market}_{sid}.json").write_text(json.dumps({"d": d, "div": (div or {}).get(i, []), "results": []}))
        if not fund:
            ids.append(i)
    (root / "index.json").write_text(json.dumps(index))
    (root / "filings.json").write_text(json.dumps({"checked": ids, "securities": filings or {}, "read": {market: n}}))
    return root


def closes(root):
    out = {}
    for f in (root / "prices").glob("*.json"):
        d = json.loads(f.read_text())["d"]
        out[f.stem.replace("_", ":")] = (d["c"][-1], d["c"][-2])
    return out


def quotes(root, market, date, hm, move=0.0, skip=(), prev=None, late=0, moves=None, session="regular", volume=900_000):
    """Prices as scripts/live_prices.py writes them: every security moved by `move` since the last close"""
    now, q = at(market, date, hm), {}
    for i, (c, _) in closes(root).items():
        if i in skip:
            continue
        x = (moves or {}).get(i, move)
        p, last = round(c * (1 + x), 4), (prev or {}).get(i, c)
        q[i] = [p, last, now - 60 - late, p, session, round(c * (1 + x / 2), 4), round(max(c, p) * 1.004, 4), round(min(c, p) * .996, 4), volume, now]
    return {"generated": "x", "market": market, "session": session, "today": date, "day": date, "q": q}


def news(now, rows=None, ago=0):
    return {"read_utc": dt.datetime.fromtimestamp(now - ago, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ok": True, "missed": [], "securities": rows or {}}


def run(tmp_path, root, market, date, *steps, earned=False):
    """steps: (time, quotes, news or None) -> the grades file after each update; earned: as if the year's losers had the Buy label (they lost it on
    December 30, 2026), so that what happens to a new or a lost Buy can still be tested"""
    stats = tmp_path / "earned.json"
    if earned:
        S = as_if_earned("yearend")
        S["markets"]["US"]["kinds"]["other"]["ok"] = False          # only theirs: otherwise the six places of the day are taken before the opening
        stats.write_text(json.dumps(S))
    out = [{"now": at(market, date, hm), "quotes": q, "news": n if n is not None else news(at(market, date, hm))} for hm, q, n in steps]
    return js("liveday", {"dir": str(root), "market": market, "steps": out, "stats": str(stats) if earned else None}, tmp_path)


def plain(gates):
    return " | ".join(g.split(SEP)[-1] for g in gates)


# ---------------------------------------------------------------------- the same rules as at the close
def test_the_day_so_far_gives_the_score_of_the_closing_data(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    moves = {f"US:S{k}": .03 * ((k % 7) - 3) / 3 for k in range(56)}
    q = quotes(root, "US", date, "16:06", moves=moves, session="post", volume=2_600_000)
    noon, end = run(tmp_path, root, "US", date, ("12:00", quotes(root, "US", date, "12:00", moves=moves), None), ("16:06", q, None))
    assert end["over"] and not noon["over"] and end["n"] == {"live": 57, "wait": 0, "done": 0, "off": 0}
    # the closing data of that day, as the full update would store it
    after = site(tmp_path, name="after", more={"day": date, **{i: (x[5], x[6], x[7], x[3], x[8]) for i, x in q["q"].items()}})
    rows = {x["id"]: x["row"] for x in js("qgbuild", {"dir": str(after)}, tmp_path)["rows"]}
    assert set(rows) == set(end["rows"])
    for i, w in rows.items():
        g, out = end["rows"][i], (end["rows"][i].get("pk") or [1])[0] == 0          # out: enough points, but not among the day's six (qgbuild doesn't choose)
        assert g["g"] == (64 if out else w["g"]) and g["v"] == ("Watch" if out else w["v"]) and g["raw"] == w["raw"], i
        assert g["pts"] == pytest.approx(w["pts"], abs=.011) and g["plan"] == w["plan"], i
    assert sum(rows[i]["g"] != end["rows"][i]["lv"]["cl"] for i in rows) > 10        # and the day moved the scores


def test_todays_volume_is_not_a_whole_day_yet(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    a, b = run(tmp_path, root, "US", date, ("10:00", quotes(root, "US", date, "10:00", volume=50_000), None), ("16:06", quotes(root, "US", date, "16:06", volume=50_000, session="post"), None))
    g, h, d = a["rows"]["US:S5"], b["rows"]["US:S5"], json.loads((root / "prices" / "US_S5.json").read_text())["d"]
    traded = np.array(d["c"]) * np.array(d["v"])
    assert g["f"]["usd"] == pytest.approx(np.median(traded[-20:]), abs=1)                    # the usual turnover leaves today out while it trades
    assert h["f"]["usd"] == pytest.approx(np.median(np.r_[traded[-19:], 0]), abs=1)          # and counts it once the day is over
    assert g["lv"]["rv"] == pytest.approx(50_000 / (js("livecall", {"calls": [{"fn": "volumeShare", "args": ["US", 599]}]}, tmp_path)[0] * 2_000_000), abs=.006)
    assert h["lv"]["rv"] == pytest.approx(.03, abs=.006)


def test_share_of_a_days_volume(tmp_path):
    calls = [(m, t) for m in ("US", "HK") for t in range(560, 1000, 5)]
    x = js("livecall", {"calls": [{"fn": "volumeShare", "args": [m, t]} for m, t in calls]}, tmp_path)
    for m in ("US", "HK"):
        v = [a for a, (n, _) in zip(x, calls) if n == m]
        assert v[0] == 0 and v[-1] == 1 and all(b >= a for a, b in zip(v, v[1:]))
    at_ = dict(zip(calls, x))
    assert at_["US", 630] == .155 and at_["HK", 720] == at_["HK", 780] == .397 and at_["US", 645] == pytest.approx(.181)


# ---------------------------------------------------------------------- only fresh data of the right day
def test_a_price_not_read_now_keeps_the_last_good_score_and_says_so(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    q1, q2 = quotes(root, "US", date, "10:00", move=-.03), quotes(root, "US", date, "10:05", move=.02)
    q2["q"]["US:S3"] = q1["q"]["US:S3"]                          # the source gave no answer for S3 this time: its row is 5 minutes old
    del q2["q"]["US:S4"]
    a, b = run(tmp_path, root, "US", date, ("10:00", q1, None), ("10:05", q2, None))
    assert b["n"] == {"live": 55, "wait": 0, "done": 0, "off": 2} and b["off"] is None
    for i in ("US:S3", "US:S4"):
        x, y = a["rows"][i], b["rows"][i]
        assert y["lv"]["s"] == "off" and y["lv"]["why"] == "source" and y["g"] == x["g"] and y["lv"]["at"] == 600 and y["lv"]["hi"] == x["lv"]["hi"]
    assert b["rows"]["US:S5"]["lv"]["s"] == "live" and b["last"][0] == 605


def test_without_prices_nothing_is_called_current(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    old = quotes(root, "US", "2026-12-22", "15:55")
    for q in (None, old):                                        # no file, or yesterday's
        first, later = run(tmp_path, root, "US", date, ("10:00", quotes(root, "US", date, "10:00", move=.02), None), ("10:05", q, None))
        assert later["off"] == "source" and later["n"]["off"] == 57 and later["asof"] is None and later["last"][0] == 600
        assert all(g["g"] == first["rows"][i]["g"] and g["lv"]["s"] == "off" for i, g in later["rows"].items())
        assert len(later["updates"]) == 1
    (d,) = run(tmp_path, root, "US", date, ("10:00", None, None))        # not even one good update today: yesterday's score, never as today's
    assert all(g["lv"]["s"] == "off" and "hi" not in g["lv"] and g["g"] == g["lv"]["cl"] for g in d["rows"].values())


def test_a_silent_source_in_the_middle_of_the_day(tmp_path):
    """The source refuses everything for a while: the job writes its file again with the prices it had. No row may look updated, the
    market says why, and every row keeps its last good score with the price and the time it belongs to."""
    root, date = site(tmp_path), "2026-12-23"
    q1 = quotes(root, "US", date, "10:00", move=.02)
    a, b, c = run(tmp_path, root, "US", date, ("10:00", q1, None), ("10:05", q1, None), ("10:10", quotes(root, "US", date, "10:10", move=.01), None))
    assert b["off"] == "source" and b["n"]["off"] == 57 and b["asof"] is None and b["last"][0] == 600 and len(b["updates"]) == 1
    for i, x in a["rows"].items():
        y = b["rows"][i]
        assert y["g"] == x["g"] and y["lv"]["s"] == "off" and {k: y["lv"][k] for k in ("at", "t", "rd", "pc", "o")} == {k: x["lv"][k] for k in ("at", "t", "rd", "pc", "o")}
    assert c["off"] is None and c["n"]["live"] == 57 and c["rows"]["US:S5"]["lv"]["pv"][0] == 600
    # the same just after the opening, when only a few answers came and none of them had a trade
    few = quotes(root, "US", date, "09:30", skip=[f"US:S{k}" for k in range(50)])
    for x in few["q"].values():
        x[3] = None
    d, = run(tmp_path, root, "US", date, ("09:30", few, None))
    assert d["off"] == "source"


def test_the_days_last_prices_stay_good_after_the_close(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    q = quotes(root, "US", date, "16:05", move=.02, session="post")
    a, b = run(tmp_path, root, "US", date, ("16:05", q, None), ("17:00", q, None))          # no answer after hours: the day's prices were complete
    assert b["over"] and b["n"]["live"] == 57 and {i: g["g"] for i, g in a["rows"].items()} == {i: g["g"] for i, g in b["rows"].items()}
    q = quotes(root, "US", date, "15:55", move=.02)
    a, b = run(tmp_path, root, "US", date, ("15:55", q, None), ("16:05", q, None))           # these were not: the closing auction is missing
    assert b["off"] == "source" and b["n"]["off"] == 57


def test_our_prices_must_end_on_the_day_before(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    prev = {i: c * 1.013 for i, (c, _) in closes(root).items()}         # a trading day is missing in our data: no previous close fits
    a, = run(tmp_path, root, "US", date, ("10:00", quotes(root, "US", date, "10:00", prev=prev), None))
    assert a["off"] == "history" and a["n"]["off"] == 57
    b, = run(tmp_path, root, "US", date, ("10:00", quotes(root, "US", date, "10:00", skip=["US:SPY"]), None))
    assert b["off"] == "index" and b["n"]["off"] == 57                    # without the index fund the market's own move is unknown


def test_before_trading_and_shares_nobody_traded_yet(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    pre = quotes(root, "US", date, "08:00", move=.05, session="pre")
    for x in pre["q"].values():
        x[3] = None                                              # no trade of the regular session yet
    q = quotes(root, "US", date, "09:35", move=.01)
    q["q"]["US:S7"][2] = at("US", "2026-12-22", "15:59")            # last traded yesterday
    a, b = run(tmp_path, root, "US", date, ("08:00", pre, None), ("09:35", q, None))
    assert a["n"]["wait"] == 57 and a["asof"] is None and all(g["g"] == g["lv"]["cl"] for g in a["rows"].values()) and a["updates"] == []
    assert b["rows"]["US:S7"]["lv"]["s"] == "wait" and b["n"]["live"] == 56 and b["rows"]["US:S7"]["g"] == b["rows"]["US:S7"]["lv"]["cl"]
    # the source answered that nobody has traded S8 today (no prices of today at all): known, not missing
    q = quotes(root, "US", date, "10:00", move=.01, skip=["US:S8"])
    q.update(generated=dt.datetime.fromtimestamp(at("US", date, "10:00"), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), quiet=["US:S8"])
    c, d = run(tmp_path, root, "US", date, ("10:00", q, None), ("10:05", q, None))
    assert c["rows"]["US:S8"]["lv"]["s"] == "wait" and c["n"] == {"live": 56, "wait": 1, "done": 0, "off": 0}
    assert d["rows"]["US:S8"]["lv"]["s"] == "off"                    # five minutes later that answer is old
    # it had a price today, so "not traded today" is an old answer: not updated
    q2 = {**quotes(root, "US", date, "10:05", move=.01, skip=["US:S5"]), "generated": q["generated"][:14] + "05:20Z", "quiet": ["US:S5"]}
    _, e = run(tmp_path, root, "US", date, ("10:00", q, None), ("10:05", q2, None))
    assert e["rows"]["US:S5"]["lv"]["s"] == "off" and e["rows"]["US:S5"]["lv"]["why"] == "source"


def test_a_share_nobody_traded_yet_cannot_become_a_buy(tmp_path):
    """December 24, 2026 is the first of the year's last trading days: the year's losers can become Buys, but only at a price of today."""
    root, date = site(tmp_path, end="2026-12-23"), "2026-12-24"
    first, = run(tmp_path, root, "US", date, ("09:35", quotes(root, "US", date, "09:35"), None), earned=True)
    new = [m[1] for m in first["moves"] if m[3] == "Buy"]
    assert len(new) > 3
    q = quotes(root, "US", date, "09:35")
    for i in new[:2]:
        q["q"][i][2] = at("US", "2026-12-23", "15:59")            # last traded yesterday
    a, b = run(tmp_path, root, "US", date, ("09:35", q, None), ("09:40", quotes(root, "US", date, "09:40"), None), earned=True)
    for i in new[:2]:
        x, y = a["rows"][i], b["rows"][i]
        assert x["lv"]["s"] == "wait" and x["g"] == x["lv"]["cl"] < 65 and x["v"] != "Buy" and i not in [m[1] for m in a["moves"]]
        # with a price of today it can be a Buy, if one of the six places is free: the others keep theirs until the close
        assert (y["v"] == "Buy" and [m for m in b["moves"] if m[1] == i][0][0] == 580) if y["pk"][0] else (y["g"] == 64 < y["raw"] and b["counts"]["Buy"] == 6), y["pk"]
    assert 0 < a["counts"]["Buy"] <= 6


def test_the_buys_of_the_day_keep_their_places(tmp_path):
    """At most six Buys, the strongest over 12 months. During the day a Buy goes only when it loses its points; the close gives a new list."""
    code = f"""const A = require({json.dumps(str(ROOT / "scripts" / "quick_grades.js"))}), QG = require({json.dumps(str(ROOT / "site" / "quickgrade.js"))});
      const row = (mom, news) => {{ const g = {{ g: 0, v: "Buy", raw: 0, cap: null, f: {{ mom }}, pts: {{ moment: 30, strength: 20, news, safety: 15 }}, ev: {{ g: .004, se: .001 }}, od: {{ gain: Array(11).fill(.6), up: .2 }}, buy: .0037, m: "US", cost: {{ rt: .0005 }} }};
        const q = QG.finish(QG.fromRow(g), {{ roundTrip: .0005 }}); return Object.assign(g, {{ g: q.score, v: q.label, raw: q.raw, cap: q.cap }}); }};
      const make = () => {{ const o = {{}}; for (let i = 0; i < 9; i++) o["US:N" + i] = row(i === 8 ? null : .1 * i, 5); o["US:LOW"] = Object.assign(row(5, 5), {{ g: 50, v: "Avoid" }}); return o; }};
      const say = (o) => [Object.entries(o).filter(([, g]) => g.v === "Buy").map(([i]) => i.slice(3)).sort().join(" "), Object.fromEntries(Object.entries(o).map(([i, g]) => [i.slice(3), [g.g, g.v, g.raw, g.pk || null, QG.finish(QG.fromRow(g), {{ roundTrip: .0005 }}).gates.map((x) => x.split("\u0001")[0])]]))];
      console.log(JSON.stringify([say(A.choose(make())), say(A.choose(make(), new Set(["US:N0", "US:N1", "US:LOW"])))]));"""
    (fresh, a), (kept, b) = json.loads(subprocess.run([NODE, "-e", code], check=True, capture_output=True, text=True).stdout)
    assert fresh == "N2 N3 N4 N5 N6 N7" and a["N7"][0] == a["N7"][2] >= 65 and a["N7"][3] == [1, 1, 9]
    assert a["N1"][:2] == [64, "Watch"] and a["N1"][2] >= 65 and a["N1"][3] == [0, 7, 9] and "number 7" in a["N1"][4][0] and a["LOW"][3] is None
    assert a["N8"][:2] == [64, "Watch"] and a["N8"][3] == [0, None, 9] and "unknown" in a["N8"][4][0]                   # less than a year of prices
    assert kept == "N0 N1 N4 N5 N6 N7" and b["N3"][3] == [0, 5, 9] and "places are taken" in b["N3"][4][0]


def test_a_new_list_is_made_only_at_the_close(tmp_path):
    root, date = site(tmp_path, end="2026-12-23"), "2026-12-24"
    a, b, c = run(tmp_path, root, "US", date, ("10:00", quotes(root, "US", date, "10:00"), None), ("10:05", quotes(root, "US", date, "10:05", move=.001), None),
                  ("13:20", quotes(root, "US", date, "13:20", move=.001, session="post"), None), earned=True)
    who = lambda d: {i for i, g in d["rows"].items() if g["v"] == "Buy"}
    assert 0 < len(who(a)) <= 6 and all(i in who(b) for i in who(a) if b["rows"][i]["raw"] >= 65 and not b["rows"][i]["gates"])
    assert c["over"] and len(who(c)) <= 6
    can = sorted((g["f"]["mom"] for g in c["rows"].values() if g.get("pk")), reverse=True)
    assert all(g["f"]["mom"] >= can[:6][-1] for i, g in c["rows"].items() if i in who(c))


@pytest.mark.parametrize("args, want", [
    # (market, our close, the close before it, the source's previous close, dividend announced for today, pays dividends)
    (("US", 100.0, 99.0, 100.0, None, False), {"same": True, "dv": 0}),
    (("US", 100.0, 99.0, 100.04, None, False), {"same": True, "dv": 0}),
    (("HK", 4.12, 4.10, 4.115, None, False), {"same": False, "dv": 0}),           # one price step
    (("US", 220.71, 219.0, 219.6172, None, True), {"dv": 1.0928}),              # an ex-dividend day
    (("US", 57.98, 59.15, 56.76, None, False), {"why": "close"}),               # it has paid no dividend: one of the two prices is wrong
    (("HK", 19.25, 19.0, 18.81, .44, False), {"dv": .44}),                      # announced
    (("US", 100.0, 99.0, 50.0, None, True), {"why": "close"}),                  # a split
    (("US", 100.0, 98.5, 98.5, None, True), {"why": "close"}),                  # the source is a day behind
    (("US", 100.0, 99.0, 100.3, None, False), {"dv": 0}),                       # another source of the closing price
    (("US", 100.0, 99.0, 101.0, None, False), {"why": "close"}),
])
def test_previous_close(args, want, tmp_path):
    m, ours, before, prev, paid, pays = args
    got, = js("livecall", {"calls": [{"fn": "previousClose", "args": [{"market": m, "is_etf": False}, ours, before, prev, paid, pays]}]}, tmp_path)
    assert {k: got.get(k) for k in want} == pytest.approx(want) if "dv" in want else got == want


def test_a_dividend_of_today_is_not_a_fall(tmp_path):
    c = closes(site(tmp_path, name="probe"))["US:S20"][0]
    root, date = site(tmp_path, div={"US:S20": [[day("2026-09-23"), .02 * c]]}), "2026-12-23"
    cut = quotes(root, "US", date, "11:00", prev={"US:S20": c * .98}, moves={"US:S20": -.02})
    same = quotes(root, "US", date, "11:00")
    a, = run(tmp_path, root, "US", date, ("11:00", cut, None))
    b, = run(tmp_path, root, "US", date, ("11:00", same, None))
    x, y = a["rows"]["US:S20"], b["rows"]["US:S20"]
    assert x["lv"]["s"] == "live" and x["lv"]["dv"] == pytest.approx(.02 * c, rel=1e-3) and "dv" not in y["lv"]
    assert x["f"]["r5"] == pytest.approx(y["f"]["r5"], abs=.0006) and abs(x["g"] - y["g"]) <= 2


# ---------------------------------------------------------------------- the news of the day
def test_news_newer_than_the_price_and_news_that_cannot_be_read(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    sec = "https://www.sec.gov/Archives/edgar/data/1/000000000126000001/x.htm"
    rows = {"US:S10": [{"d": date, "t": "10:58", "k": "results", "f": "8-K", "i": "2.02", "u": sec, "seen": 1}],
            "US:S11": [{"d": date, "t": "10:20", "k": "restate", "f": "8-K", "i": "4.02", "u": sec.replace("0001/", "0002/"), "seen": 1}]}
    q = quotes(root, "US", date, "11:00", late=300)                  # last trades at 10:54
    a, b = run(tmp_path, root, "US", date, ("11:00", q, news(at("US", date, "11:00"), rows)), ("11:05", quotes(root, "US", date, "11:05"), news(at("US", date, "11:05"), rows)))
    g, h = a["rows"]["US:S10"], b["rows"]["US:S10"]
    assert g["due"] == {"date": f"{date} 10:58", "sure": True, "after": True} and "after this price" in plain(g["gates"])
    assert g["lv"]["nw"][0]["after"] == 1 and "after" not in h["lv"]["nw"][0] and h["due"] is None              # five minutes later the price has reacted
    bad = a["rows"]["US:S11"]
    assert "official company news" in plain(bad["gates"]) and bad["g"] <= 64 and bad["lv"]["nw"][0]["k"] == "restate"
    late, = run(tmp_path, root, "US", date, ("11:00", quotes(root, "US", date, "11:00"), news(at("US", date, "11:00"), ago=3700)))
    assert not late["news"]["ok"] and all("could not be read" in plain(g["gates"]) for i, g in late["rows"].items() if i != "US:SPY")
    assert late["counts"]["Buy"] == 0


def test_a_filing_known_from_both_lists_counts_once(tmp_path):
    u = "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000123/{}"
    a = {"d": "2026-12-22", "t": "17:00", "k": "update", "u": u.format("nvda.htm")}
    b = {"d": "2026-12-22", "t": "17:00", "k": "update", "u": u.format("0001045810-26-000123-index.htm")}
    c = {"d": "2026-12-23", "t": "09:00", "k": "deal", "u": "https://www1.hkexnews.hk/x.pdf"}
    k1, k2, k3 = js("livecall", {"calls": [{"fn": "filingKey", "args": [x]} for x in (a, b, c)]}, tmp_path)
    assert k1 == k2 == "000104581026000123" and k3 == c["u"]
    root = site(tmp_path, filings={"US:S1": [a]})
    d, = run(tmp_path, root, "US", "2026-12-23", ("10:00", quotes(root, "US", "2026-12-23", "10:00"), news(at("US", "2026-12-23", "10:00"), {"US:S1": [b, c]})))
    assert [x["t"] for x in d["rows"]["US:S1"]["lv"]["nw"]] == ["09:00", "17:00"] and d["news"]["filed"] == 2


# ---------------------------------------------------------------------- what the day has brought
def test_history_new_and_lost_buys(tmp_path):
    """The last trading days of the year: a stock that lost a third over the year can become a Buy while the market is open"""
    root, date = site(tmp_path, end="2026-12-23"), "2026-12-24"
    q1, q2 = quotes(root, "US", date, "10:00"), quotes(root, "US", date, "10:05", move=.001)
    n1 = news(at("US", date, "10:00"))
    a, = run(tmp_path, root, "US", date, ("10:00", q1, n1), earned=True)
    new = [m for m in a["moves"] if m[3] == "Buy"]
    assert new and a["counts"]["Buy"] == len(new) and a["then"]["Buy"] == 0 and all(m[0] == 600 and m[2] != "Buy" and m[5] >= 65 for m in new)
    i = new[0][1]
    bad = {i: [{"d": date, "t": "10:01", "k": "restate", "f": "8-K", "i": "4.02", "u": "https://www.sec.gov/Archives/edgar/data/1/000000000126000009/x.htm", "seen": 1}]}
    _, b = run(tmp_path, root, "US", date, ("10:00", q1, n1), ("10:05", q2, news(at("US", date, "10:05"), bad)), earned=True)
    g = b["rows"][i]
    assert [605, i, "Buy", g["v"], new[0][5], g["g"]] in b["moves"] and g["g"] <= 64
    assert g["lv"]["hi"] == [[600, new[0][5]], [605, g["g"]]] and g["lv"]["pv"] == [600, new[0][5]] and len(g["lv"]["pp"]) == 5
    assert [u[0] for u in b["updates"]] == [600, 605] and b["updates"][0][3] == len(new)
    same = [x for x in b["rows"].values() if x["lv"]["pv"][1] == x["g"]]
    assert same and all("pp" not in x["lv"] and len(x["lv"]["hi"]) == 1 for x in same)


def test_a_fall_during_the_day_is_flagged(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    i = "US:S30"
    step = lambda hm, x: (hm, quotes(root, "US", date, hm, moves={i: x}), None)     # noqa: E731
    a, b, c = run(tmp_path, root, "US", date, step("10:00", 0), step("11:00", -.09), step("12:00", .01))
    assert "lo" not in a["rows"][i]["lv"] and b["rows"][i]["lv"]["lo"] == [660, 1] and c["rows"][i]["lv"]["lo"] == [660, 0]
    assert b["rows"][i]["isLow"] and b["rows"][i]["lv"]["nl"] in (20, 60, 250) and b["rows"][i]["lv"]["l"] < a["rows"][i]["lv"]["l"]


def test_the_lunch_break_and_noon_updates(tmp_path):
    root, date = site(tmp_path, "HK"), "2026-12-23"
    q = lambda hm, late=900: quotes(root, "HK", date, hm, move=.01, late=late)     # noqa: E731
    am, l1, l2, pm = run(tmp_path, root, "HK", date, ("11:55", q("11:55"), None), ("12:05", q("12:05"), None), ("12:20", q("12:20", 1200), None), ("13:20", q("13:20"), None))
    assert am["snaps"] == {} and l1["snaps"]["lunch"]["min"] == 725 and l2["snaps"]["lunch"]["min"] == pm["snaps"]["lunch"]["min"] == 740
    assert l2["snaps"]["lunch"]["asof"] == at("HK", date, "11:59") and len(l2["snaps"]["lunch"]["top"]) == 10 and not l2["over"]
    us = site(tmp_path, "US", name="us")
    s = lambda hm: (hm, quotes(us, "US", date, hm, move=.01), None)     # noqa: E731
    a, b, c = run(tmp_path, us, "US", date, s("11:55"), s("12:00"), s("12:05"))
    assert a["snaps"] == {} and b["snaps"]["noon"]["min"] == c["snaps"]["noon"]["min"] == 720


def test_half_days_end_early(tmp_path):
    root, date = site(tmp_path, "HK", end="2026-12-23"), "2026-12-24"
    q1, q2 = quotes(root, "HK", date, "12:05", late=900), quotes(root, "HK", date, "12:30", late=1200)
    a, b = run(tmp_path, root, "HK", date, ("12:05", q1, None), ("12:30", q2, None))
    assert a["half"] and not a["over"] and b["over"] and b["snaps"] == {}                  # no lunch break; the closing price is in
    us = site(tmp_path, "US", end="2026-12-23", name="us")
    a, b = run(tmp_path, us, "US", date, ("12:55", quotes(us, "US", date, "12:55"), None), ("13:06", quotes(us, "US", date, "13:06", session="post"), None))
    assert a["half"] and not a["over"] and b["over"] and b["n"]["live"] == 57
    # the volume of a half day is compared with that of a normal day up to the same time, also once trading is over
    share, = js("livecall", {"calls": [{"fn": "volumeShare", "args": ["US", 780]}]}, tmp_path)
    assert b["rows"]["US:S5"]["lv"]["rv"] == pytest.approx(900_000 / (share * 2_000_000), abs=.006)
    # results published at 13:30, after the early close, are not in the day's price
    rows = {"US:S5": [{"d": date, "t": "13:30", "k": "results", "f": "8-K", "i": "2.02", "u": "https://www.sec.gov/Archives/edgar/data/1/000000000126000008/x.htm", "seen": at("US", date, "13:40")}]}
    c, = run(tmp_path, us, "US", date, ("13:50", quotes(us, "US", date, "13:50", session="post"), news(at("US", date, "13:50"), rows)))
    assert "its results came out after this price (2026-12-24)" in plain(c["rows"]["US:S5"]["gates"]) and c["rows"]["US:S5"]["lv"]["nw"][0]["t"] == "13:30"
    holiday, = run(tmp_path, us, "US", "2026-12-25", ("11:00", None, None))
    assert holiday["n"]["wait"] == 57 and holiday["off"] is None                            # Christmas: nothing is late, nothing is current


def test_after_the_full_update_the_days_closing_score_takes_over(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    q = quotes(root, "US", date, "16:06", move=.02, session="post")
    after = site(tmp_path, name="after", more={"day": date, **{i: (x[5], x[6], x[7], x[3], x[8]) for i, x in q["q"].items()}})
    steps = [{"now": at("US", date, hm), "quotes": z, "news": news(at("US", date, hm)), **d} for hm, z, d in
             (("15:55", quotes(root, "US", date, "15:55", move=-.02), {}), ("17:30", q, {"dir": str(after)}), ("17:40", q, {"dir": str(after)}))]
    a, b, c = js("liveday", {"dir": str(root), "market": "US", "steps": steps}, tmp_path)
    assert b["base"] == date and b["over"] and b["n"]["done"] == 57 and len(b["updates"]) == 1
    for i, g in c["rows"].items():
        x = a["rows"][i]
        assert g["lv"]["s"] == "done" and g["lv"]["cl"] == x["lv"]["cl"] and g["lv"]["hi"][0] == [955, x["g"]] and g["lv"]["t"] == x["lv"]["t"]
        assert g["lv"]["hi"][-1][1] == g["g"] and len(g["lv"]["hi"]) <= 2 and (len(g["lv"]["hi"]) == 1 or g["lv"]["hi"][1][0] == 960)


def test_the_command_line_writes_the_file(tmp_path):
    root, date = site(tmp_path), "2026-12-23"
    live = tmp_path / "live" / "US"
    live.mkdir(parents=True)
    now = at("US", date, "10:00")
    (live / "quotes.json").write_text(json.dumps(quotes(root, "US", date, "10:00", move=.01)))
    (live / "news.json").write_text(json.dumps(news(now)))
    r = subprocess.run([NODE, str(ROOT / "scripts" / "live_grades.js"), str(root), str(tmp_path / "live"), "US", str(now)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    res, doc = json.loads(r.stdout.strip().splitlines()[-1]), json.loads((live / "grades.json").read_text())
    assert res["live"] == 57 and res["off"] is None and doc["version"] == 5 and doc["live"] == 1 and doc["generated"] == dt.datetime.fromtimestamp(now, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert all(g["rk"][1] == 57 for g in doc["rows"].values())
    # a market without closing data is an error, not an empty file
    r = subprocess.run([NODE, str(ROOT / "scripts" / "live_grades.js"), str(root), str(tmp_path / "live"), "HK", str(now)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 1 and not (tmp_path / "live" / "HK").exists()
