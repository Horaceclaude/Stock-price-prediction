"""Two price sources (scripts/live_backup.py): what the first one refuses or leaves out comes from the second in the same round, every
price keeps the name of its source, a doubtful price is never used, and the first source gets its rest and its job back. The answers
are synthetic, in the form measured on December 23, 2026; nothing is downloaded."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import live_backup as LB  # noqa: E402
import live_prices as LP  # noqa: E402

from engine.data import http as HT  # noqa: E402

NOW = datetime(2026, 12, 23, 18, 0, 20, tzinfo=timezone.utc)                      # 13:00:20 in New York
ROWS = [{"id": f"US:S{i}", "m": "US", "s": f"S{i}", "p": 100.0, "pd": "2026-12-22"} for i in range(45)]


def tencent(code, p, prev, when, first=None, high=None, low=None, vol=1000):
    f = [""] * 73
    f[0], f[1], f[2], f[3], f[4], f[5], f[6] = "200", "\u82f9\u679c", code, str(p), str(prev), str(first if first is not None else p), str(vol)
    f[30], f[33], f[34] = when, str(high or p), str(low or p)
    return f'v_{code}="{"~".join(f)}";\n'


class Yahoo:
    """The first source: answers, or refuses from the nth request on."""

    def __init__(self, price=101.0, refuse_from=None, missing=(), now=NOW, lag=60):
        self.price, self.refuse_from, self.missing, self.now, self.lag, self.asked, self.open_circuit = price, refuse_from, missing, now, lag, 0, set()

    def get_json(self, url, params, **kw):
        if LP.HOST in self.open_circuit:
            return None
        self.asked += 1
        if self.refuse_from is not None and self.asked >= self.refuse_from:
            self.open_circuit.add(LP.HOST)
            return None
        t = int(self.now.timestamp()) - self.lag
        return {s: {"timestamp": [t - 60, t], "close": [self.price - 1, self.price], "chartPreviousClose": 100.0} for s in params["symbols"].split(",") if s not in self.missing}


class Tencent:
    def __init__(self, rows=None, price=102.0, prev=100.0, when="2026-12-23 13:00:10", refuse=False, **kw):
        self.price, self.prev, self.when, self.refuse, self.kw, self.asked, self.open_circuit = price, prev, when, refuse, kw, [], set()

    def get(self, url, **kw):
        codes = url.split("=", 1)[1].split(",")
        self.asked.append(codes)
        if self.refuse:
            self.open_circuit.add(LB.HOST)
            return None
        return "".join(tencent(c, self.price, self.prev, self.when, **self.kw) for c in codes).encode("gbk")


def round_(tmp_path, yahoo, spare, now=NOW, rows=ROWS, market="US", **kw):
    res = LP.run(tmp_path, market, rows, yahoo, now=now, sess=kw.pop("sess", "regular"), backup=spare, **kw)
    return res, json.loads((tmp_path / market / "quotes.json").read_text())


def test_names_and_answers():
    assert LB.code({"id": "HK:0700", "m": "HK", "s": "0700"}) == "hk00700" and LB.code({"id": "US:BRK.B", "m": "US", "s": "BRK.B"}) == "usBRK.B"
    assert LB.code({"id": "_HSI", "m": "HK", "y": "^HSI"}) == "hkHSI" and LB.code({"id": "_GSPC", "m": "US", "y": "^GSPC"}) == "usINX"
    got = LB.parse(tencent("hk00700", 360.6, 344.6, "2026/12/23 16:08:14", 351.6, 368, 350.2, 39753549.0) + tencent("usAAPL", 342.56, 341.54, "2026-12-23 15:06:59") + 'v_pv_none_match="1";')
    assert set(got) == {"hk00700", "usAAPL"}
    d = got["hk00700"]
    assert d["t"] == [int(datetime(2026, 12, 23, 8, 8, 14, tzinfo=timezone.utc).timestamp())] and d["c"] == [360.6] and d["prev"] == 344.6
    assert d["meta"]["regularMarketDayHigh"] == 368 and d["meta"]["regularMarketVolume"] == 39753549 and d["meta"]["first"] == 351.6
    assert got["usAAPL"]["t"] == [int(datetime(2026, 12, 23, 20, 6, 59, tzinfo=timezone.utc).timestamp())]          # winter time in New York


def test_a_healthy_first_source_is_the_only_one_asked(tmp_path):
    y, t = Yahoo(), Tencent()
    res, doc = round_(tmp_path, y, t)
    assert res["by"] == [46, 0] and not t.asked and not res["refused"] and res["share"] == 1
    assert all(len(q) == 10 for q in doc["q"].values())                            # no source given = Yahoo Finance


def test_a_refusal_in_the_middle_of_a_round_is_filled_at_once(tmp_path):
    y, t = Yahoo(refuse_from=2), Tencent(first=100.5, high=103.0, low=99.5, vol=5000)
    res, doc = round_(tmp_path, y, t, gently=True)                                  # one request first, answered; the next is refused
    assert res["refused"] and res["ok"] == 46 and res["failed"] == res["kept"] == 0
    assert res["by"] == [20, 26] and sum(len(c) for c in t.asked) == 26 and len(t.asked) == 1
    a, b = doc["q"]["US:S0"], doc["q"]["US:S44"]
    assert a[0] == 101.0 and len(a) == 10
    at = int(datetime(2026, 12, 23, 18, 0, 10, tzinfo=timezone.utc).timestamp())
    assert b == [102.0, 100.0, at, 102.0, "regular", 100.5, 103.0, 99.5, 5000.0, int(NOW.timestamp()), 1]        # price, close before, time, day's numbers, source
    f = json.loads((tmp_path / "US" / "bars" / "US_S44.json").read_text())
    assert f["src"] == 1 and f["t_last"] == at and [x[4] for x in f["bars"]] == [102.0]
    assert doc["sources"] == ["Yahoo Finance", "Tencent"] and doc["by"] == [20, 26]


def test_only_the_names_left_out_are_asked_for(tmp_path):
    y, t = Yahoo(missing=("S3", "S41")), Tencent()
    res, doc = round_(tmp_path, y, t)
    assert t.asked == [["usS3", "usS41"]] and res["by"] == [44, 2] and doc["q"]["US:S3"][10] == 1 and len(doc["q"]["US:S4"]) == 10


def test_when_both_fail_the_last_good_price_stays_with_its_time_and_source(tmp_path):
    round_(tmp_path, Yahoo(), Tencent())
    before = json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]
    later = NOW + timedelta(minutes=5)
    res, doc = round_(tmp_path, Yahoo(refuse_from=1, now=later), Tencent(refuse=True), now=later)
    assert res["ok"] == 0 and res["kept"] == 46 and doc["q"] == before              # same price, same time of trade, same time of reading
    res, doc = round_(tmp_path, Yahoo(refuse_from=1, now=later), Tencent(when="2026-12-23 13:05:10"), now=later)
    assert res["by"] == [0, 46]
    again = later + timedelta(minutes=5)
    res, doc = round_(tmp_path, Yahoo(refuse_from=1, now=again), Tencent(refuse=True), now=again)
    assert res["kept"] == 46 and doc["q"]["US:S1"][10] == 1 and doc["q"]["US:S1"][9] == int(later.timestamp())


def test_a_resting_source_is_not_asked(tmp_path):
    y, t = Yahoo(), Tencent()
    res, _ = round_(tmp_path, y, t, main=False)
    assert y.asked == 0 and res["by"] == [0, 46] and not res["refused"]
    res, doc = round_(tmp_path, y, None, main=False, now=NOW + timedelta(minutes=5))        # both rest: nothing is asked, nothing is called new
    assert y.asked == 0 and res["ok"] == 0 and res["kept"] == 46 and doc["q"]["US:S1"][9] == int(NOW.timestamp())


@pytest.mark.parametrize("spare,why", [
    (dict(prev=80.0), "another previous close"), (dict(price=130.0), "a large jump"),
    (dict(when="2026-12-23 12:40:00"), "older than ours")])
def test_a_doubtful_price_is_never_used(tmp_path, spare, why):
    round_(tmp_path, Yahoo(), Tencent())                                            # today's prices of the first source: 101 at 12:59
    later, jumps = NOW + timedelta(minutes=5), {}
    t = Tencent(**dict(dict(when="2026-12-23 13:05:10"), **spare))
    res, doc = round_(tmp_path, Yahoo(refuse_from=1), t, now=later, jumps=jumps)
    assert res["odd"] == {"Tencent: " + why: 46} and doc["q"]["US:S1"][0] == 101.0 and doc["q"]["US:S1"][9] == int(NOW.timestamp())
    if "jump" in why:                                                               # the next round says the same: now it counts
        res, doc = round_(tmp_path, Yahoo(refuse_from=1), Tencent(price=131.0, when="2026-12-23 13:10:10"), now=later + timedelta(minutes=5), jumps=jumps)
        assert res["by"] == [0, 46] and doc["q"]["US:S1"][0] == 131.0 and not jumps


def test_not_traded_today_is_an_answer_not_a_failure(tmp_path):
    res, doc = round_(tmp_path, Yahoo(refuse_from=1), Tencent(when="2026-12-22 16:00:00"))
    assert res["quiet"] == 46 and res["failed"] == 0 and doc["q"] == {} and len(doc["quiet"]) == 46
    res, doc = round_(tmp_path, Yahoo(refuse_from=1), Tencent(first=0, vol=0))
    assert res["quiet"] == 46 and doc["q"] == {}


def test_the_previous_close_is_ours_when_the_backup_takes_a_dividend_off(tmp_path):
    # the backup's previous close is 4% lower (a dividend of today): the change on the page must be against the close we showed
    _, doc = round_(tmp_path, Yahoo(refuse_from=1), Tencent(price=97.0, prev=96.0))
    assert doc["q"]["US:S1"][1] == 100.0
    # our own closing price is not of the day before: the backup's previous close is the better one
    old = [dict(r, p=90.0, pd="2026-12-18") for r in ROWS]
    _, doc = round_(tmp_path / "b", Yahoo(refuse_from=1), Tencent(price=97.0, prev=96.0), rows=old)
    assert doc["q"]["US:S1"][1] == 96.0


def test_hong_kong_does_not_step_back_in_time_when_yahoo_returns(tmp_path):
    rows, now = [{"id": "HK:0700", "m": "HK", "s": "0700", "p": 100.0, "pd": "2026-12-22"}], datetime(2026, 12, 23, 3, 0, 20, tzinfo=timezone.utc)
    round_(tmp_path, Yahoo(refuse_from=1), Tencent(price=105.0, when="2026/12/23 10:59:50", high=106.0, low=99.0, vol=9000), now=now, rows=rows, market="HK")
    later = now + timedelta(minutes=5)
    _, doc = round_(tmp_path, Yahoo(price=103.0, now=later, lag=900), Tencent(), now=later, rows=rows, market="HK")            # 15 minutes late: 10:50
    q = doc["q"]["HK:0700"]
    assert q[0] == 105.0 and q[10] == 1 and q[2] == int(datetime(2026, 12, 23, 2, 59, 50, tzinfo=timezone.utc).timestamp()) and q[6] == 106.0 and q[8] == 9000
    much = now + timedelta(minutes=20)
    _, doc = round_(tmp_path, Yahoo(price=104.0, now=much, lag=900), Tencent(), now=much, rows=rows, market="HK")
    assert doc["q"]["HK:0700"][0] == 104.0 and len(doc["q"]["HK:0700"]) == 10


def test_the_closing_price_and_the_hours_of_the_backup(tmp_path):
    close = datetime(2026, 12, 23, 21, 5, 20, tzinfo=timezone.utc)
    round_(tmp_path, Yahoo(now=close, lag=700), Tencent())
    res, doc = round_(tmp_path, Yahoo(refuse_from=1), Tencent(price=103.0, when="2026-12-23 16:00:02"), now=close, sess="post")
    q = doc["q"]["US:S1"]
    assert res["by"] == [0, 46] and q[0] == q[3] == 103.0 and q[4] == "regular"        # the auction's price ends the day, it is no after-hours price
    for now, sess in ((datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc), "pre"), (datetime(2026, 12, 23, 22, 30, tzinfo=timezone.utc), "post")):
        t = Tencent()
        res, _ = round_(tmp_path / sess, Yahoo(refuse_from=1), t, now=now, sess=sess)
        assert not t.asked and res["asked_backup"] == 0                             # it has no prices before the opening or in the evening


def test_the_switch_rests_longer_each_time_and_hands_back_after_two_good_rounds():
    s, t = LB.Switch(), 1_000_000.0
    assert not s.rests(t) and not s.gently() and s.state() == {"level": 0, "why": None, "rest_until": None}
    for rest in (900, 1800, 3600, 3600):
        s.told(t, True, True, 0, 429)
        assert s.rests(t + rest - 1) and not s.rests(t + rest) and s.gently() and s.why == 429
        t += rest
    s.told(t, False, False, 0)                                                       # a round without a question changes nothing
    s.told(t, True, False, 0.99)
    assert s.gently()                                                               # one good round: still one request first
    s.told(t + 300, True, False, 0.5)                                                # half of the names: not a good round
    s.told(t + 600, True, False, 1)
    s.told(t + 900, True, False, 1)
    assert not s.gently() and s.state()["level"] == 0
    # the next job keeps to the rest that the last one was given
    s.told(t, True, True, 0, 429)
    n = LB.Switch(json.loads(json.dumps(s.state())))
    assert n.rests(t + 899) and not n.rests(t + 901) and n.gently()
    assert not LB.Switch({"rest_until": "nonsense", "level": None}).rests(t)


def test_short_waits_and_an_immediate_stop_after_a_refusal(tmp_path, monkeypatch):
    waits, answers = [], []

    class Answer:
        def __init__(self, code):
            self.status_code, self.content, self.headers = code, b"{}", {"Retry-After": "600"}

    def get(url, **kw):
        a = answers.pop(0)
        sent.append(kw["headers"]["User-Agent"])
        if a == "silent":
            raise requests.ConnectTimeout()
        return Answer(a)
    sent = []
    h = HT.Http(cache_dir=tmp_path, gaps={LB.HOST: 1e-9, LP.HOST: 1e-9})
    monkeypatch.setattr(h.session, "get", get)
    monkeypatch.setattr(HT.time, "sleep", waits.append)
    ask = lambda url=LP.SPARK: h.get(url, max_age=0, cache=False, waits=LB.WAITS)                   # noqa: E731
    answers[:] = ["silent", 503, 200]
    assert ask() == b"{}" and [w for w in waits if w >= 1] == [5, 15] and not h.open_circuit
    answers[:] = [429, 200]
    assert ask() is None and answers == [200] and LP.HOST in h.open_circuit and h.refusals[LP.HOST] == 429 and LP.refused(h)
    assert ask() is None and answers == [200]                                        # nothing more is sent in this round
    h.open_circuit.clear(); h.failures.clear()
    answers[:] = ["silent"] * 9 + [200]
    assert [ask() for _ in range(4)] == [None] * 4 and answers == [200]              # three times three silent answers: enough for this round
    # the backup source is told a general program name, never the site's address
    sent.clear(); answers[:] = [200]
    ask(LB.URL + "usAAPL")
    assert sent == ["stock-price-reader/1.0"]


@pytest.mark.skipif(not __import__("shutil").which("node"), reason="Node.js not installed")
def test_the_page_names_the_source_and_says_when_a_price_is_only_the_last_good_one(tmp_path):
    import subprocess
    sec = lambda iso: int(datetime.fromisoformat(iso + "+00:00").timestamp())                       # noqa: E731
    q = lambda read, *src: [10.0, 9.9, sec(read) - 60, 10.0, "regular", 10, 10, 10, 1, sec(read), *src]   # noqa: E731
    d = {"merges": [], "moments": [], "origins": [
        [q("2026-12-23T18:00:00"), "US", "2026-12-23T18:06:00Z"], [q("2026-12-23T18:00:00", 1), "US", "2026-12-23T18:20:00Z"],
        [q("2026-12-23T18:00:00", 1), "US", "2026-12-23T18:21:00Z"], [q("2026-12-23T21:00:20"), "US", "2026-12-23T22:30:00Z"],      # read after the close: no warning
        [q("2026-12-23T04:24:00"), "HK", "2026-12-23T05:12:00Z"],                       # last read 12:24, now 13:12: lunch doesn't count
        [q("2026-12-23T04:24:00"), "HK", "2026-12-23T05:35:00Z"], [q("2026-12-22T08:30:20"), "HK", "2026-12-23T01:50:00Z"],
        [q("2026-12-22T08:30:20"), "HK", "2026-12-23T02:00:00Z"], [q("2026-12-24T04:30:20"), "HK", "2026-12-24T04:50:00Z"]],        # after a half day
        "notes": [["US", {"markets": {"US": {"by": [585, 0]}}}, "2026-12-23T18:06:00Z"], ["US", {"markets": {"US": {"by": [580, 5]}}}, "2026-12-23T18:06:00Z"],
                  ["US", {"markets": {"US": {"by": [0, 585]}}, "price_source": {"level": 1, "why": 429, "rest_until": "2026-12-23T18:15:00Z"}}, "2026-12-23T18:06:00Z"],
                  ["US", {"markets": {"US": {"by": [0, 585]}}}, "2026-12-23T22:06:00Z"], ["HK", None, "2026-12-23T03:00:00Z"]]}
    (tmp_path / "i.json").write_text(json.dumps(d))
    subprocess.run(["node", str(Path(__file__).parent / "js" / "run.js"), "livemerge2", str(tmp_path / "i.json"), str(tmp_path / "o.json")], check=True, timeout=60)
    o = json.loads((tmp_path / "o.json").read_text())
    assert [x[0] for x in o["origin"]] == ["Yahoo Finance", "Tencent", "Tencent"] + ["Yahoo Finance"] * 6
    assert [(x[2], x[3]) for x in o["origin"]] == [(False, 6), (False, 20), (True, 21), (False, 0), (False, 3), (True, 26), (False, 15), (True, 25), (False, 0)]
    assert o["origin"][0][1].startswith("13:00 New York time")
    n = o["notes"]
    assert n[0] is None and n[3] is None and n[4] is None and "5 of 585" in n[1][0] and "5 of 585" in n[1][1]
    assert n[2][0].startswith("Prices come from the backup source (Tencent): Yahoo Finance is not answering; next try after 13:15") and "13:15" in n[2][1]


# --- every price is checked, from both sources (the rule is written at the top of live_backup.py) ---

class Says(Yahoo):
    """The first source with free answers: price, previous close, currency, a shift of the trade time; `raw` replaces the whole answer."""

    def __init__(self, price=101.0, prev=100.0, now=NOW, shift=0, currency="USD", raw=None):
        super().__init__(price, now=now)
        self.prev, self.shift, self.currency, self.raw = prev, shift, currency, raw

    def get_json(self, url, params, **kw):
        if LP.HOST in self.open_circuit:
            return None
        self.asked += 1
        if self.raw is not None:
            return self.raw
        t = int(self.now.timestamp()) - 60 + self.shift
        meta = {"chartPreviousClose": self.prev, "currency": self.currency, "regularMarketPrice": self.price, "regularMarketTime": t, "regularMarketDayHigh": self.price,
                "regularMarketDayLow": self.price, "regularMarketVolume": 1000}
        return {"spark": {"result": [{"symbol": s, "response": [{"meta": meta, "timestamp": [t - 60, t], "indicators": {"quote": [{"close": [self.price, self.price]}]}}]}
                                     for s in params["symbols"].split(",")]}}


def when(now):
    return (now - timedelta(hours=5, seconds=10)).strftime("%Y-%m-%d %H:%M:%S")


def rounds(tmp_path, *steps, rows=None):
    """Rounds five minutes apart. A step: (what Yahoo says or None = it refuses, what Tencent says or None); -> the row of one name after each."""
    jumps, out = {}, []
    for i, (y, t) in enumerate(steps):
        now = NOW + timedelta(minutes=5 * i)
        first = Says(now=now, **y) if y is not None else Yahoo(refuse_from=1)
        spare = Tencent(**{"when": when(now), **t}) if t is not None else Tencent(refuse=True)
        res, doc = round_(tmp_path, first, spare, now=now, jumps=jumps, rows=rows or [dict(r, c="USD") for r in ROWS])
        out.append((doc["q"].get("US:S1"), res))
    return out


GOOD, SAME = {}, dict(price=101.5)
WRONG = {"x100": dict(price=10100.0), "x100 with its close": dict(price=10100.0, prev=10000.0), "HKD for USD": dict(price=788.0), "pence": dict(price=1.01), "huge": dict(price=1e300)}


@pytest.mark.parametrize("wrong", [*WRONG.values(), dict(shift=2 * 86400), dict(shift=3 * 3600), dict(price=788.0, currency="HKD"), dict(currency="HKD")])
def test_a_wrong_price_of_yahoo_is_never_shown(tmp_path, wrong):
    # the other source answers: its price is used, in the same round, also as the very first price of the day
    (q, res), = rounds(tmp_path / "first", (wrong, SAME))
    assert q[0] == 101.5 and q[1] == 100.0 and q[10] == 1 and res["ok"] == 46 and sum(res["odd"].values()) >= 45 and "Yahoo Finance: " in next(iter(res["odd"]))
    assert res["odd_names"][0][:2] == ["US:S0", "Yahoo Finance"] and len(res["odd_names"]) == 8
    # the other source is silent for an hour: the last good price stays, with its own time of trade and of reading
    got = rounds(tmp_path / "later", (GOOD, None), *[(wrong, None)] * 12)
    assert all(q == got[0][0] and res["kept"] >= 45 and res["odd"] for q, res in got[1:])          # (the index row says no currency)
    f = json.loads((tmp_path / "later" / "US" / "bars" / "US_S1.json").read_text())
    assert {x for b in f["bars"] for x in b[1:]} == {101.0}
    # and with nothing good before it, there is no price at all, never a wrong one
    (q, res), = rounds(tmp_path / "none", (wrong, None))
    assert q is None and res["failed"] >= 45                                       # (nobody knows an earlier close of the index here)


@pytest.mark.parametrize("wrong", WRONG.values())
def test_a_wrong_price_of_the_backup_does_not_confirm_itself(tmp_path, wrong):
    got = rounds(tmp_path, (GOOD, None), *[(None, wrong)] * 12, (dict(price=102.0), None))
    assert all(q == got[0][0] and res["odd"] for q, res in got[1:-1]) and got[-1][0][0] == 102.0 and len(got[-1][0]) == 10


def test_a_trade_time_later_today_does_not_freeze_the_price(tmp_path):
    got = rounds(tmp_path, (GOOD, None), (None, dict(price=102.0, when="2026-12-23 15:59:00")), (dict(price=103.0), None), (None, dict(price=104.0)))
    assert [q[0] for q, _ in got] == [101.0, 101.0, 103.0, 104.0] and got[1][1]["odd"] == {"Tencent: a trade time in the future": 46}


@pytest.mark.parametrize("price", [50.0, 202.0, 505.0, 1500.0, 7.0])
def test_a_real_move_comes_in_at_once_when_both_sources_say_it(tmp_path, price):
    got = rounds(tmp_path, (GOOD, None), (dict(price=price), dict(price=price * 1.02)))
    assert got[1][0][0] == price and got[1][0][1] == 100.0 and not got[1][1]["odd"]


@pytest.mark.parametrize("price", [50.5, 202.0, 480.0])
def test_with_one_source_only_a_real_move_waits_for_the_next_round(tmp_path, price):
    got = rounds(tmp_path / "y", (GOOD, None), (dict(price=price), None), (dict(price=price * 1.01), None))
    assert [q[0] for q, _ in got] == [101.0, 101.0, pytest.approx(price * 1.01)]
    got = rounds(tmp_path / "t", (GOOD, None), (None, dict(price=price)), (None, dict(price=price * 1.01)))
    assert [q[0] for q, _ in got] == [101.0, 101.0, pytest.approx(price * 1.01)]
    # the same trade said again is no second reading
    got = rounds(tmp_path / "s", (GOOD, None), (None, dict(price=price, when="2026-12-23 13:05:00")), (None, dict(price=price, when="2026-12-23 13:05:00")))
    assert got[2][0][0] == 101.0


def test_the_one_source_confirms_the_other_also_a_round_later(tmp_path):
    got = rounds(tmp_path, (GOOD, None), (dict(price=900.0), None), (None, dict(price=905.0)))
    assert [q[0] for q, _ in got] == [101.0, 101.0, 905.0]


def test_a_split_changes_the_previous_close_too(tmp_path):
    split = dict(price=10.2, prev=10.0)                                            # ten for one, known on the morning of the day
    (q, _), = rounds(tmp_path / "both", (split, split))
    assert q[0] == 10.2 and q[1] == 10.0
    split = dict(price=25.5, prev=25.0)                                            # one source only: with the second reading
    for who in ("y", "t"):
        got = rounds(tmp_path / who, *[(split, None) if who == "y" else (None, split)] * 2)
        assert got[0][0] is None and got[1][0][0] == 25.5 and got[1][0][1] == 25.0


def test_the_doubtful_one_of_two_is_thrown_away(tmp_path):
    got = rounds(tmp_path, (GOOD, None), (dict(price=300.0), dict(price=102.0)), (dict(price=300.0), dict(price=102.5)), (dict(price=300.0), dict(price=103.0)))
    assert [q[0] for q, _ in got] == [101.0, 102.0, 102.5, 103.0]                  # saying it again and again doesn't help against the other source
    got = rounds(tmp_path / "two", (GOOD, None), (dict(price=300.0), dict(price=30.0)))
    assert got[1][0] == got[0][0] and got[1][1]["odd"] == {"Yahoo Finance: a large jump": 46, "Tencent: a large jump": 46}


def test_a_single_wrong_point_does_not_reach_the_days_high_or_the_chart(tmp_path):
    class Spike(Says):
        def get_json(self, url, params, **kw):
            d = super().get_json(url, params, **kw)
            for x in d["spark"]["result"]:
                r = x["response"][0]
                r["indicators"]["quote"][0]["close"][0] = 10100.0
                r["meta"]["regularMarketDayHigh"] = 10100.0
            return d
    res, doc = round_(tmp_path, Spike(), None)
    q = doc["q"]["US:S1"]
    assert q[0] == q[6] == q[7] == 101.0 and res["odd"] == {"Yahoo Finance: a single wrong price in the day": 46}


def test_pre_market_prices_are_checked_too(tmp_path):
    class Early(Says):
        def get_json(self, url, params, **kw):
            t = int(self.now.timestamp()) - 60
            meta = {"chartPreviousClose": 98.0, "currency": "USD", "regularMarketPrice": 100.0, "regularMarketTime": t - 57600}
            return {"spark": {"result": [{"symbol": s, "response": [{"meta": meta, "timestamp": [t], "indicators": {"quote": [{"close": [self.price]}]}}]} for s in params["symbols"].split(",")]}}
    start, jumps = datetime(2026, 12, 23, 12, 0, 20, tzinfo=timezone.utc), {}
    prices = []
    for i, p in enumerate((101.0, 10100.0, 10100.0, 140.0, 141.0)):                  # wrong twice, then a real jump on the results
        now = start + timedelta(minutes=10 * i)
        _, doc = round_(tmp_path, Early(p, now=now), None, now=now, sess="pre", jumps=jumps)
        prices.append(doc["q"]["US:S1"][0])
    assert prices == [101.0, 101.0, 101.0, 101.0, 141.0]


JUNK = [{"spark": "busy"}, {"spark": None}, {"spark": []}, {"spark": {"result": "x"}}, {"spark": {"result": None}}, [], [1, 2], "busy", 7, True,
        {"spark": {"result": [None, 3, {"symbol": "S1"}, {"symbol": "S1", "response": [None]}, {"symbol": "S1", "response": "x"}, {"symbol": ["S1"], "response": [{}]}]}},
        {"spark": {"result": [{"symbol": "S1", "response": [{"meta": [], "timestamp": "x", "indicators": {"quote": [None]}}]}]}},
        {"spark": {"result": [{"symbol": "S1", "response": [{"meta": {"gmtoffset": "x", "tradingPeriods": 5, "currentTradingPeriod": [1]}, "timestamp": ["a", None, 1.5], "indicators": {"quote": [{"close": ["b", {}, "c"]}]}}]}]}},
        {"S1": None}, {"S1": []}, {"S1": {"timestamp": 5, "close": 5}}, {"S1": {"timestamp": ["x"], "close": [None], "chartPreviousClose": {}}}, {"finance": {"error": "x"}}]


@pytest.mark.parametrize("raw", JUNK)
def test_an_answer_of_another_form_is_no_answer_and_the_backup_is_asked(tmp_path, raw):
    (q, res), = rounds(tmp_path, (dict(raw=raw), SAME))
    assert q[0] == 101.5 and res["by"] == [0, 46] and res["refused"] and res["share"] == 0
    y = Says(raw=raw)
    round_(tmp_path / "b", y, None)
    assert y.asked <= 6 and LP.HOST in y.open_circuit                              # nothing more is asked in this round, and the source gets its rest


def test_a_web_page_or_another_refusal_leads_to_the_same_rest(tmp_path, monkeypatch):
    sent = []

    class Page:
        status_code, content, headers, text = 999, b"<html>no</html>", {}, "<html>no</html>"

    monkeypatch.setattr(HT.time, "sleep", lambda s: None)
    for code_ in (999, 401, 200):
        h = HT.Http(cache_dir=tmp_path / str(code_), gaps={LB.HOST: 1e-9, LP.HOST: 1e-9})
        Page.status_code = code_
        monkeypatch.setattr(h.session, "get", lambda url, **kw: sent.append(url) or Page())
        sent.clear()
        many = [{"id": f"US:S{i}", "m": "US", "s": f"S{i}"} for i in range(400)]
        res = LP.run(tmp_path / f"o{code_}", "US", many, h, now=NOW, sess="regular", backup=h)
        assert res["refused"] and sum(LP.HOST in u for u in sent) <= 12 and sum(LB.HOST in u for u in sent) <= 2, (code_, len(sent))
        h.open_circuit.clear()
        sent.clear()
        LP.run(tmp_path / f"o{code_}", "US", many, h, now=NOW, sess="regular", gently=True)
        assert len(sent) <= 2                                                       # after its rest: one request first


def test_old_answers_of_the_first_source_are_no_holiday_when_the_other_one_has_trades(tmp_path):
    y = dict(shift=-86400)
    (q, res), = rounds(tmp_path / "a", (y, SAME))
    assert q[0] == 101.5 and q[10] == 1 and res["day"] == "2026-12-23"
    (q, res), = rounds(tmp_path / "b", (y, dict(when="2026-12-22 16:00:00")))      # both say: nobody has traded. A real holiday
    assert res["day"] != "2026-12-23" and res["ok"] == 46
