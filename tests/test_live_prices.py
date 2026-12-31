"""scripts/live_prices.py: parsing Yahoo's spark answers, 5-minute bars, exchange clocks and trading hours (synthetic
answers only; nothing is downloaded)."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import Future
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from engine.data import filings as FIL
from engine.data import http as HT

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("live_prices", ROOT / "scripts" / "live_prices.py")
LP = importlib.util.module_from_spec(spec)
spec.loader.exec_module(LP)

T0 = 1797240600   # 2026-12-14 09:30 New York in UTC seconds is not needed: only differences matter here


def test_both_answer_shapes_parse_the_same():
    t = [T0 + 60 * i for i in range(6)]
    c = [10.0, 10.1, None, 10.3, 10.2, 10.4]
    a = {"spark": {"result": [{"symbol": "0700.HK", "response": [{"meta": {"chartPreviousClose": 9.9},
                                                                   "timestamp": t, "indicators": {"quote": [{"close": c}]}}]}]}}
    b = {"0700.HK": {"symbol": "0700.HK", "timestamp": t, "close": c, "chartPreviousClose": 9.9}}
    pa, pb = LP.parse_spark(a)["0700.HK"], LP.parse_spark(b)["0700.HK"]
    assert pa["t"] == pb["t"] == t and pa["c"] == pb["c"] == c and pa["prev"] == pb["prev"] == 9.9
    assert LP.parse_spark(None) == {} and LP.parse_spark({"error": "x"}) == {}


def test_one_minute_prices_become_five_minute_bars_on_the_exchange_clock():
    start = 1797211800                                   # 01:30 UTC = 09:30 in Hong Kong
    t = [start + 60 * i for i in range(10)]
    c = [10, 11, 9, None, 10.5, 10.6, 10.4, 10.9, 10.8, 10.7]
    bars = LP.five_minute_bars(t, c, LP.tz_offset("HK", start))
    assert bars == [[start + 8 * 3600, 10, 11, 9, 10.5], [start + 300 + 8 * 3600, 10.6, 10.9, 10.4, 10.7]]


def test_exchange_clocks_follow_daylight_saving():
    winter, summer = datetime(2026, 12, 14, 15, tzinfo=timezone.utc), datetime(2026, 7, 14, 15, tzinfo=timezone.utc)
    assert LP.tz_offset("US", int(winter.timestamp())) == -5 * 3600
    assert LP.tz_offset("US", int(summer.timestamp())) == -4 * 3600
    assert LP.tz_offset("HK", int(summer.timestamp())) == 8 * 3600


def test_trading_hours_and_symbols():
    at = lambda h, m, d=14: datetime(2026, 12, d, h, m, tzinfo=timezone.utc)  # noqa: E731
    assert LP.markets_open(at(2, 0)) == ["HK"] and LP.markets_open(at(15, 0)) == ["US"]
    assert LP.markets_open(at(8, 50)) == [] and LP.markets_open(at(15, 0, 13)) == []   # between sessions; Sunday
    assert LP.markets_open(at(8, 34)) == ["HK"] and LP.markets_open(at(21, 19)) == ["US"]   # after each close
    # Monday Dec 14, 10:50 UTC = 05:50 New York: the US pre-market (the user's screenshot of a US share)
    assert LP.phase("US", at(10, 50)) == ("pre", LP.THIN) and LP.phase("HK", at(10, 50))[0] == "closed"
    assert LP.phase("US", at(15, 0)) == ("regular", LP.REG) and LP.phase("US", at(22, 0)) == ("post", LP.THIN)
    assert LP.phase("US", at(1, 30, 15))[0] == "closed"                                  # 20:30 New York
    assert LP.phase("HK", at(4, 40))[0] == "closed" and LP.phase("HK", at(5, 15))[0] == "regular"   # lunch
    # summer time moves the US windows an hour earlier in UTC
    assert LP.phase("US", datetime(2026, 7, 14, 13, 45, tzinfo=timezone.utc))[0] == "regular"
    assert LP.next_window("HK", at(10, 50)) == at(1, 35, 15)
    assert LP.next_window("US", at(1, 30, 19)) == at(9, 0, 21)                            # Saturday -> Monday 04:00
    assert LP.session_of("US", 1797211800 // 86400 * 86400 + 5 * 3600) == "pre"
    assert LP.session_of("US", 1797211800 // 86400 * 86400 + 16 * 3600) == "post"
    assert LP.session_of("HK", 1797211800 // 86400 * 86400 + 16 * 3600 + 300) == "regular"   # closing auction
    assert LP.yahoo_symbol({"m": "HK", "s": "700"}) == "0700.HK" and LP.yahoo_symbol({"m": "US", "s": "BRK.B"}) == "BRK-B"
    assert LP.yahoo_symbol({"m": "US", "s": "X", "y": "^GSPC"}) == "^GSPC"


class FakeHttp:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def get_json(self, url, params, **kw):
        self.calls.append(params["symbols"])
        return self.answers.get(params["symbols"])


def test_run_writes_quotes_and_bars_only_for_securities_with_prices(tmp_path):
    start = 1797211800
    t = [start + 60 * i for i in range(7)]
    ans = {"0700.HK,0005.HK,^HSI": {"0700.HK": {"timestamp": t, "close": [350.0 + i for i in range(7)], "chartPreviousClose": 347.2},
                                     "0005.HK": {"timestamp": t, "close": [None] * 7}}}
    rows = [{"id": "HK:0700", "m": "HK", "s": "0700"}, {"id": "HK:0005", "m": "HK", "s": "0005"}, {"id": "US:AAPL", "m": "US", "s": "AAPL"}]
    now = datetime(2026, 12, 14, 1, 40, tzinfo=timezone.utc)
    res = LP.run(tmp_path, "HK", rows, FakeHttp(ans), now=now)
    assert res["ok"] == 1 and res["failed"] == 2                          # HSBC had no prices; the index had no answer
    q = json.loads((tmp_path / "HK" / "quotes.json").read_text())
    assert list(q["q"]) == ["HK:0700"] and q["q"]["HK:0700"][:5] == [356.0, 347.2, t[-1], 356.0, "regular"]
    # prices only (no exchange numbers in this answer): the day's range is the bars' own, the volume is unknown, never made up
    assert q["q"]["HK:0700"][5:] == [350.0, 356.0, 350.0, None, int(now.timestamp())]
    assert q["missing"] == ["HK:0005", "_HSI"] and q["hours"] is None
    assert q["session"] == "regular" and q["day"] == "2026-12-14" == q["today"]
    b = json.loads((tmp_path / "HK" / "bars" / "HK_0700.json").read_text())
    assert b["tz_offset"] == 8 * 3600 and len(b["bars"]) == 2 and b["bars"][-1][4] == 356.0 and b["t_last"] == t[-1]
    assert not (tmp_path / "HK" / "bars" / "HK_0005.json").exists()


def test_us_extended_hours_keep_the_fine_regular_bars(tmp_path):
    """Pre-market (5-minute prices) then the regular session (1-minute, without the pre-market) then after hours
    (5-minute prices for the whole day): each fetch decides only its own session's bars."""
    rows = [{"id": "US:AAPL", "m": "US", "s": "AAPL"}]
    day = 1797206400                                  # 2026-12-14 00:00 UTC
    et = lambda h, m: day + (h + 5) * 3600 + m * 60   # noqa: E731  New York (winter) clock -> UTC
    pre = {"timestamp": [et(4, 0), et(4, 5), et(9, 25)], "close": [240.5, 240.7, 241.0], "chartPreviousClose": 240.05}
    reg = {"timestamp": [et(9, 30) + 60 * i for i in range(10)], "close": [241 + 0.1 * i for i in range(10)],
           "chartPreviousClose": 240.05}
    post = {"timestamp": [et(9, 30), et(9, 35), et(16, 0), et(16, 5)], "close": [999.0, 999.0, 242.0, 242.5],
            "chartPreviousClose": 240.05}
    http = FakeHttp({})
    for sess, data, hm in (("pre", pre, (9, 26)), ("regular", reg, (9, 41)), ("post", post, (16, 6))):
        http.answers = {"AAPL,^GSPC": {"AAPL": data}}
        now = datetime.fromtimestamp(et(*hm), timezone.utc)
        assert LP.phase("US", now)[0] == sess
        LP.run(tmp_path, "US", rows, http, now=now, sess=sess)
    b = json.loads((tmp_path / "US" / "bars" / "US_AAPL.json").read_text())
    off = -5 * 3600
    times = [x[0] - off for x in b["bars"]]
    assert times == [et(4, 0), et(4, 5), et(9, 25), et(9, 30), et(9, 35), et(16, 0), et(16, 5)]
    assert all(x[4] != 999.0 for x in b["bars"])          # the coarse after-hours answer did not overwrite 09:30-09:35
    assert b["bars"][4][1:] == [241.5, 241.9, 241.5, 241.9] and b["prev"] == 240.05 and b["day"] == "2026-12-14"
    assert b["bars"][5][1] == 241.9                       # a single-price bar opens at the previous close
    q = json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]["US:AAPL"]
    assert q[0] == 242.5 and q[1] == 240.05 and q[3] == 241.9 and q[4] == "post"
    # a fetch that returns nothing keeps today's bars and quote
    http.answers = {}
    now = datetime.fromtimestamp(et(16, 20), timezone.utc)
    res = LP.run(tmp_path, "US", rows, http, now=now, sess="post")
    assert res["kept"] == 1 and json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]["US:AAPL"][0] == 242.5


spec_k = importlib.util.spec_from_file_location("live_keeper", ROOT / "scripts" / "live_keeper.py")
LK = importlib.util.module_from_spec(spec_k)
spec_k.loader.exec_module(LK)
LN = LK.LN                                               # scripts/live_news.py


def test_keeper_starts_each_full_update_once_after_the_close():
    at = lambda h, m, d=14: datetime(2026, 12, d, h, m, tzinfo=timezone.utc)  # noqa: E731
    both = lambda m: {f"update-{m}-2026-12-14": "x", f"data-{m}-2026-12-14": "x"}   # noqa: E731
    assert LK.due_updates(at(8, 39), {}, "phase1") == []
    due = LK.due_updates(at(8, 40), {}, "phase1")
    # two steps: prices, scores and charts first (no company data), then the market's company data. Started one second apart
    # on December 23 they swapped places, so the second one waits two minutes
    assert [k for k, _ in due] == ["update-HK-2026-12-14"]
    began = {"update-HK-2026-12-14": "2026-12-14T08:40:01Z"}
    assert LK.due_updates(at(8, 41), began, "phase1") == [] and LK.next_update_time(at(8, 41), began) == at(8, 42).replace(second=1)
    due += LK.due_updates(at(8, 43), began, "phase1")
    assert [k for k, _ in due] == ["update-HK-2026-12-14", "data-HK-2026-12-14"] and LK.next_update_time(at(8, 43), began) == at(8, 43)
    assert due[0][1]["collect"] == "none" and due[1][1]["collect"] == "HK" and due[0][1]["phase"] == "phase1"
    assert due[0][1]["reason"] == "after the Hong Kong close: prices, scores and charts (update-HK-2026-12-14)"
    assert [k for k, _ in LK.due_updates(at(9, 30), {"update-HK-2026-12-14": "x"}, "all")] == ["data-HK-2026-12-14"]
    assert LK.due_updates(at(9, 30), both("HK"), "all") == []
    assert [k for k, _ in LK.due_updates(at(10, 0), {}, "all")] == ["update-HK-2026-12-14"]                        # catch-up
    assert LK.due_updates(at(11, 41), {}, "all") == []                                     # too late: the timer's job
    assert [k for k, i in LK.due_updates(at(21, 25), both("HK"), "all")] == ["update-US-2026-12-14"]
    assert LK.due_updates(at(21, 25, 19), {}, "all") == []                                 # Saturday
    assert LK.due_updates(at(8, 40, 25), {}, "all") == [] == LK.due_updates(at(21, 25, 25), {}, "all")     # Christmas: both exchanges closed
    assert LK.next_update_time(at(22, 0, 24), {f"{k}-{m}-2026-12-24": "x" for k in ("update", "data") for m in ("HK", "US")}) == at(8, 40, 28)       # December 24 -> Monday
    assert LK.next_update_time(at(10, 0), both("HK")) == at(21, 25)
    assert LK.next_update_time(at(10, 0), {"update-HK-2026-12-14": "x"}) == at(10, 0)       # the second step is due
    assert LK.next_update_time(at(22, 0), {**both("HK"), **both("US")}) == at(8, 40, 15)
    # the first one could not be started: the second waits for it, unless it was given up
    assert LK.due_updates(at(8, 43), LK.held({}, {"update-HK-2026-12-14": (1, at(8, 40).timestamp())}, at(8, 43)), "all") == []
    assert [k for k, _ in LK.due_updates(at(9, 0), {"update-HK-2026-12-14": "failed"}, "all")] == ["data-HK-2026-12-14"]
    assert LK.next_update_time(at(8, 43), {"update-HK-2026-12-14": "retry"}) == at(8, 44)       # no hurry: looked at once a minute
    # a failed start is held back for 5 minutes, then tried again
    held = LK.held(both("HK") | {"update-HK-2026-12-14": "x"}, {"data-HK-2026-12-14": (1, at(8, 40).timestamp())}, at(8, 43))
    assert LK.due_updates(at(8, 43), {**held, "update-HK-2026-12-14": "x"}, "phase1") == []
    held2 = LK.held({"update-HK-2026-12-14": "x"}, {"data-HK-2026-12-14": (1, at(8, 40).timestamp())}, at(8, 46))
    assert [k for k, _ in LK.due_updates(at(8, 46), held2, "phase1")] == ["data-HK-2026-12-14"]


def test_a_change_of_the_rules_ends_a_live_run_early(monkeypatch):
    """December 31, 2026: a live run went on for hours with the old rule, so the new Buys of the day could not be shown"""
    import subprocess
    root = Path(LK.__file__).resolve().parent.parent
    sha = lambda p: subprocess.run(["git", "hash-object", "--no-filters", str(root / p)], capture_output=True, text=True, check=True).stdout.strip()
    main = {f: [{"name": n, "sha": sha(f"{f}/{n}")} for n in names] for f, names in LK.RULE_FILES.items()}
    asked = []
    monkeypatch.setattr(LK, "gh", lambda method, path, token, *a: asked.append(path) or main[path.split("/contents/")[1].split("?")[0]])
    assert LK.rules_changed("o/r", "t") == [] and len(asked) == 2 and all(p.endswith("?ref=main") for p in asked)
    main["scripts"][0]["sha"] = "0" * 40
    assert LK.rules_changed("o/r", "t") == ["scripts/quick_stats.json"]
    monkeypatch.setattr(LK, "gh", lambda *a: (_ for _ in ()).throw(RuntimeError("no answer")))
    assert LK.rules_changed("o/r", "t") == []                      # no answer is no change
    body = Path(LK.__file__).read_text()
    assert body.index("rules_changed(repo, token)\n            if new and hand_over(") < body.index("collector.stop()\n    if not handed:")


def test_keeper_refresh_times_and_hand_over():
    t = datetime(2026, 12, 14, 15, 7, 43, tzinfo=timezone.utc).timestamp()
    assert datetime.fromtimestamp(LK.next_fetch(t, 300), timezone.utc).strftime("%H:%M:%S") == "15:10:20"
    t2 = datetime(2026, 12, 14, 15, 10, 20, tzinfo=timezone.utc).timestamp()
    assert datetime.fromtimestamp(LK.next_fetch(t2, 300), timezone.utc).strftime("%H:%M:%S") == "15:15:20"
    runs = [{"id": 5, "status": "in_progress"}, {"id": 9, "status": "queued"}]
    assert LK.older_keeper(runs, 9, None) == 5          # an older run is working: stop
    assert LK.older_keeper(runs, 9, 5) is None          # ... unless it is the run handing over
    assert LK.older_keeper(runs, 5, None) is None       # the oldest run carries on
    sat = datetime(2026, 12, 19, 2, 0, tzinfo=timezone.utc)
    assert LK.first_work(sat, {}) - sat > LK.timedelta(hours=LK.SUCCESSOR_WITHIN_H)   # weekend: no successor
    sun = datetime(2026, 12, 20, 21, 13, tzinfo=timezone.utc)
    assert LK.first_work(sun, {}) == datetime(2026, 12, 21, 1, 35, tzinfo=timezone.utc)


class UrlHttp(FakeHttp):
    def __init__(self, answers):
        super().__init__(answers)
        self.urls = []

    def get_json(self, url, params, **kw):
        self.urls.append((url, params.get("includePrePost")))
        return super().get_json(url, params, **kw)


def test_extended_hours_use_the_endpoint_that_answers_them_and_the_close_stays_regular(tmp_path):
    """Yahoo's v8 spark answers HTTP 400 for extended hours (Dec 14, 2026), v7 answers them; the closing auction's
    16:00:00 print in a regular-session answer is the day's close, not an after-hours price."""
    rows = [{"id": "US:ACN", "m": "US", "s": "ACN"}]
    day = 1797206400
    et = lambda h, m, s=0: day + (h + 5) * 3600 + m * 60 + s   # noqa: E731
    reg = {"timestamp": [et(15, 58), et(15, 59), et(16, 0)], "close": [233.9, 233.95, 233.84], "chartPreviousClose": 238.93}
    http = UrlHttp({"ACN,^GSPC": {"ACN": reg}})
    LP.run(tmp_path, "US", rows, http, now=datetime.fromtimestamp(et(16, 1), timezone.utc), sess="regular")
    b = json.loads((tmp_path / "US" / "bars" / "US_ACN.json").read_text())
    assert [x[0] + 5 * 3600 for x in b["bars"]] == [et(15, 55)] and b["bars"][-1][4] == 233.84
    q = json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]["US:ACN"]
    assert q[0] == q[3] == 233.84 and q[4] == "regular"
    post = {"spark": {"result": [{"symbol": "ACN", "response": [{"meta": {"chartPreviousClose": 238.93, "gmtoffset": -18000},
            "timestamp": [et(15, 55), et(16, 0), et(16, 5)], "indicators": {"quote": [{"close": [233.9, 233.8, 233.7]}]}}]}]}}
    http.answers = {"ACN,^GSPC": post}
    LP.run(tmp_path, "US", rows, http, now=datetime.fromtimestamp(et(16, 6), timezone.utc), sess="post")
    assert http.urls == [(LP.SPARK, "false"), (LP.SPARK, "true")]
    b = json.loads((tmp_path / "US" / "bars" / "US_ACN.json").read_text())
    assert [x[4] for x in b["bars"]] == [233.84, 233.8, 233.7]          # the 15:55 bar keeps the official close
    q = json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]["US:ACN"]
    assert q[0] == 233.7 and q[3] == 233.84 and q[4] == "post"


def test_a_new_days_previous_close_comes_from_the_last_session_not_an_old_one(tmp_path):
    """Dec 15, 2026: the US pre-market answer gave Friday's close (127.53) as Tuesday's previous close; Monday's was
    123.62. A new day takes the previous session's last regular price from our own bars; a regular answer corrects it."""
    rows = [{"id": "US:NVDA", "m": "US", "s": "NVDA"}]
    mon, tue = 1797206400, 1797292800
    et = lambda d, h, m: d + (h + 5) * 3600 + m * 60   # noqa: E731
    reg_mon = {"timestamp": [et(mon, 15, 58), et(mon, 16, 0)], "close": [123.7, 123.62], "chartPreviousClose": 127.53}
    http = FakeHttp({"NVDA,^GSPC": {"NVDA": reg_mon}})
    LP.run(tmp_path, "US", rows, http, now=datetime.fromtimestamp(et(mon, 16, 1), timezone.utc), sess="regular")
    pre_tue = {"spark": {"result": [{"symbol": "NVDA", "response": [{"meta": {"chartPreviousClose": 127.53, "gmtoffset": -18000},
               "timestamp": [et(tue, 4, 0), et(tue, 4, 5)], "indicators": {"quote": [{"close": [122.0, 121.5]}]}}]}]}}
    http.answers = {"NVDA,^GSPC": pre_tue}
    LP.run(tmp_path, "US", rows, http, now=datetime.fromtimestamp(et(tue, 4, 10), timezone.utc), sess="pre")
    q = json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]["US:NVDA"]
    assert q[1] == 123.62 and q[4] == "pre"                                   # Monday's close, not Friday's
    b = json.loads((tmp_path / "US" / "bars" / "US_NVDA.json").read_text())
    assert b["prev"] == 123.62 and b["day"] == "2026-12-15"
    # a regular-session answer's own previous close is used as it is
    reg_tue = {"timestamp": [et(tue, 9, 30)], "close": [121.0], "chartPreviousClose": 123.62}
    http.answers = {"NVDA,^GSPC": {"NVDA": reg_tue}}
    LP.run(tmp_path, "US", rows, http, now=datetime.fromtimestamp(et(tue, 9, 31), timezone.utc), sess="regular")
    q = json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]["US:NVDA"]
    assert q[1] == 123.62 and q[5] == 121.0                                   # today's first price is not the pre-market's last one (121.5)


def v7(sym, t, c, off, prev, meta=None):
    return {"symbol": sym, "response": [{"meta": {"chartPreviousClose": prev, "previousClose": prev, "gmtoffset": off, **(meta or {})},
                                         "timestamp": t, "indicators": {"quote": [{"close": c}]}}]}


def test_the_days_own_numbers_come_from_the_exchange(tmp_path):
    """The v7 answer also has the day's real high, low and volume and the last trade, which the 1-minute prices miss."""
    day = 1797206400                                                                    # Dec 14, 2026, 00:00 UTC
    et = lambda h, m, s=0: day + (h + 5) * 3600 + m * 60 + s   # noqa: E731
    hours = {"currentTradingPeriod": {"regular": {"start": et(9, 30), "end": et(16, 0)}}}
    meta = {"regularMarketTime": et(9, 42, 31), "regularMarketPrice": 101.7, "regularMarketDayHigh": 103.9, "regularMarketDayLow": 99.1, "regularMarketVolume": 1234567, **hours}
    rows = [{"id": "US:ACN", "m": "US", "s": "ACN"}, {"id": "US:TME", "m": "US", "s": "TME"}]
    late = {**meta, "regularMarketTime": et(9, 42) - 86400, "regularMarketPrice": 8.0}       # its last trade was yesterday
    http = UrlHttp({"ACN,TME,^GSPC": {"spark": {"result": [v7("ACN", [et(9, 30), et(9, 40)], [100.0, 101.0], -18000, 98.0, meta), v7("TME", [et(9, 30) - 86400], [8.0], -18000, 7.9, late)]}}})
    now = datetime.fromtimestamp(et(9, 43), timezone.utc)
    LP.run(tmp_path, "US", rows, http, now=now, sess="regular")
    doc = json.loads((tmp_path / "US" / "quotes.json").read_text())
    assert doc["q"]["US:ACN"] == [101.7, 98.0, et(9, 42, 31), 101.7, "regular", 100.0, 103.9, 99.1, 1234567, int(now.timestamp())]
    assert doc["hours"] == [et(9, 30), et(16, 0)] and doc["missing"] == ["_GSPC"] and http.urls == [(LP.SPARK, "false")]
    # no answer at the next refresh: the numbers stay, and so does the time they were read
    http.answers = {}
    LP.run(tmp_path, "US", rows, http, now=datetime.fromtimestamp(et(9, 48), timezone.utc), sess="regular")
    q = json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]
    assert q["US:ACN"][5:] == [100.0, 103.9, 99.1, 1234567, int(now.timestamp())]
    assert http.urls[1:] == [(LP.SPARK, "false"), (LP.SPARK_PRICES, "false")]              # it asked the second endpoint before giving up


def test_read_but_not_traded_is_not_a_missing_answer(tmp_path):
    """Seen on Dec 23, 2026: the source answers for a share nobody trades (HK:9638, last trade on Dec 14) without any price of today,
    but with the time of its last trade. That is known, unlike an answer that never came."""
    day = 1797206400                                                                    # Dec 14, 2026, 00:00 UTC
    et = lambda h, m, s=0, d=0: day + d * 86400 + (h + 5) * 3600 + m * 60 + s   # noqa: E731
    last = lambda t, p=8.0: {"regularMarketTime": t, "regularMarketPrice": p, "regularMarketDayHigh": p, "regularMarketDayLow": p, "regularMarketVolume": 10}   # noqa: E731
    rows = [{"id": f"US:{s}", "m": "US", "s": s} for s in ("AAA", "BBB", "CCC")]
    ask = "AAA,BBB,CCC,^GSPC"
    empty = {"symbol": "AAA", "response": [{"meta": {"chartPreviousClose": 8.0, "gmtoffset": -18000, **last(et(15, 30, d=-9))}, "indicators": {"quote": [{}]}}]}
    # before the opening: BBB has traded, AAA and CCC haven't
    http = UrlHttp({ask: {"spark": {"result": [empty, v7("BBB", [et(8, 0)], [20.0], -18000, 19.0, last(et(16, 0, d=-3), 19.0)), v7("^GSPC", [], [], -18000, 7000.0, last(et(16, 0, d=-3), 7000.0))]}}})
    read = lambda: json.loads((tmp_path / "US" / "quotes.json").read_text())   # noqa: E731
    now = lambda h, m: datetime.fromtimestamp(et(h, m, 20), timezone.utc)   # noqa: E731
    res = LP.run(tmp_path, "US", rows, http, now=now(9, 20), sess="pre")
    assert (res["ok"], res["kept"], res["failed"], res["quiet"]) == (3, 0, 1, 2) and read()["quiet"] == ["US:AAA", "_GSPC"] and read()["missing"] == ["US:CCC"]
    # the opening: nobody has traded BBB in the regular session yet. Its price of the morning stays, and it was read now
    http.answers[ask]["spark"]["result"][1] = v7("BBB", [], [], -18000, 19.0, last(et(16, 0, d=-3), 19.0))
    res = LP.run(tmp_path, "US", rows, http, now=now(9, 30), sess="regular")
    q = read()["q"]["US:BBB"]
    assert (res["ok"], res["kept"], res["failed"]) == (3, 0, 1) and q[0] == 20.0 and q[3] is None and q[4] == "pre" and q[9] == et(9, 30, 20)
    # it trades; later the source sends an old answer: today's prices stay, and they count as not read
    http.answers[ask]["spark"]["result"][1] = v7("BBB", [et(9, 40), et(9, 41)], [20.5, 20.6], -18000, 19.0, last(et(9, 41, 5), 20.6))
    LP.run(tmp_path, "US", rows, http, now=now(9, 45), sess="regular")
    good = read()["q"]["US:BBB"]
    http.answers[ask]["spark"]["result"][1] = v7("BBB", [et(15, 0, d=-3)], [18.8], -18000, 18.5, last(et(16, 0, d=-3), 19.0))
    res = LP.run(tmp_path, "US", rows, http, now=now(9, 50), sess="regular")
    assert read()["q"]["US:BBB"] == good and good[3] == 20.6 and good[9] == et(9, 45, 20) and (res["ok"], res["kept"]) == (2, 1)
    # nothing is answered: nothing counts as read, and nobody is called "not traded"
    http.answers = {}
    res = LP.run(tmp_path, "US", rows, http, now=now(9, 55), sess="regular")
    assert (res["ok"], res["kept"], res["failed"], res["quiet"]) == (0, 1, 3, 0) and read()["quiet"] == [] and read()["q"]["US:BBB"] == good


def test_refusals_slow_the_job_down_step_by_step_and_the_opening_does_not():
    ny = lambda h, m, s=20: datetime(2026, 12, 14, h + 5, m, s, tzinfo=timezone.utc)   # noqa: E731
    good, bad = {"ok": 580, "kept": 0, "failed": 5, "day": "2026-12-14"}, {"ok": 0, "kept": 585, "failed": 0, "day": "2026-12-14"}
    now, slow, seen = ny(11, 5), 0, []
    for res in (bad, bad, bad, bad, bad, good, good):
        slow, idle = LK.pace("US", now, "regular", 300, slow, res)
        assert not idle
        now = datetime.fromtimestamp(LK.next_fetch(now.timestamp(), max(300, slow), 300), timezone.utc)
        seen.append(now.strftime("%H:%M:%S"))
    # first the usual 5 minutes, then 10, 20 and at most 30; one good answer brings the usual rhythm back
    assert seen == ["16:10:20", "16:20:20", "16:40:20", "17:10:20", "17:40:20", "17:45:20", "17:50:20"]
    # no price of today yet in the first minutes after the opening is no holiday (seen in a simulation: the job paused for 30 minutes)
    old = {**good, "day": "2026-12-11"}
    assert LK.pace("US", ny(9, 30), "regular", 300, 0, old) == (0, False) and LK.pace("US", ny(10, 31), "regular", 300, 0, old) == (1800, True)
    hk = lambda h, m: datetime(2026, 12, 14, h - 8, m, 20, tzinfo=timezone.utc)   # noqa: E731
    assert LK.pace("HK", hk(9, 40), "regular", 300, 0, old) == (0, False) and LK.pace("HK", hk(10, 31), "regular", 300, 0, old) == (1800, True)
    assert LK.pace("US", ny(8, 0), "pre", 600, 0, {**old, "day": None}) == (0, False)
    # nothing answered at all, or hardly anything: nobody knows, so it is no holiday (the page said "closed today" and the alarm kept silent)
    for res in ({"ok": 0, "kept": 0, "failed": 585, "day": None}, {"ok": 0, "kept": 585, "failed": 0, "day": "2026-12-11"}, {"ok": 40, "kept": 0, "failed": 545, "day": "2026-12-11"}):
        assert LK.pace("US", ny(11, 0), "regular", 300, 0, res) == (300, False) and LK.pace("HK", hk(14, 0), "regular", 300, 1200, res) == (1800, False)
    # from the last refresh before the opening to the first one after it
    assert datetime.fromtimestamp(LK.next_fetch(ny(9, 20).timestamp(), 600, 600), timezone.utc) == ny(9, 30)


def test_half_days_and_holidays():
    """December 24, 2026: Hong Kong trades the morning only, New York closes at 13:00; December 25: no trading."""
    z = lambda d, h, m=0: datetime(2026, 12, d, h, m, tzinfo=timezone.utc)   # noqa: E731
    assert LP.phase("HK", z(24, 4, 20)) == ("regular", LP.REG) and LP.phase("HK", z(24, 5, 30))[0] == "closed"
    assert LP.phase("US", z(24, 17, 59))[0] == "regular" and LP.phase("US", z(24, 18, 10)) == ("post", LP.THIN) and LP.phase("US", z(24, 22, 30))[0] == "closed"
    assert LP.phase("US", z(25, 15))[0] == LP.phase("HK", z(25, 3))[0] == "closed"
    assert LP.next_window("HK", z(24, 5)) == z(28, 1, 35) and LP.next_window("US", z(24, 23)) == z(28, 9)
    noon = 1797206400 + 10 * 86400                                                        # Dec 24 on the exchange's clock
    assert LP.session_of("US", noon + 13 * 3600) == "post" and LP.session_of("US", noon - 86400 + 13 * 3600) == "regular"
    assert LP.session_of("HK", noon + 12 * 3600 + 540) == "regular" and LP.session_of("HK", noon + 13 * 3600) == "post"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_the_page_and_the_job_use_the_same_trading_days():
    js = "const C = require('./site/calendar.js'), D = []; for (let t = Date.UTC(2021, 11, 1); t < Date.UTC(2046, 0, 1); t += 864e5) D.push(new Date(t).toISOString().slice(0, 10));" \
         "console.log(JSON.stringify(Object.fromEntries(['HK', 'US'].map((m) => [m, { h: D.filter((d) => d >= '2026-12-01' && C.holiday(d, m)), x: D.filter((d) => C.half(d, m)) }]))))"
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True, cwd=ROOT).stdout)
    for m in ("HK", "US"):
        assert set(out[m]["h"]) == LP.DAYS["HOLIDAYS"][m] and set(out[m]["x"]) == LP.DAYS["HALF"][m]
        for d in LP.DAYS["HOLIDAYS"][m] | LP.DAYS["HALF"][m]:
            assert datetime.fromisoformat(d).weekday() < 5


# ---------------------------------------------------------------------- the day's official news
ATOM = """<?xml version="1.0" encoding="ISO-8859-1" ?><feed xmlns="http://www.w3.org/2005/Atom">{}</feed>"""
ENTRY = """<entry><title>{form} - {name} ({cik}) ({role})</title><link rel="alternate" type="text/html" href="https://www.sec.gov/Archives/edgar/data/{n}/{flat}/{acc}-index.htm"/>
<summary type="html"> &lt;b&gt;Filed:&lt;/b&gt; 2026-12-23 &lt;b&gt;AccNo:&lt;/b&gt; {acc} &lt;b&gt;Size:&lt;/b&gt; 1 MB{items}</summary><updated>{when}</updated><category scheme="https://www.sec.gov/" label="form type" term="{form}"/>
<id>urn:tag:sec.gov,2008:accession-number={acc}</id></entry>"""


def entry(form, cik, acc, when, items=(), role="Filer"):
    return ENTRY.format(form=form, name="X &amp; CO", cik=f"{cik:010d}", n=cik, acc=acc, flat=acc.replace("-", ""), when=when, role=role,
                        items="".join(f" &lt;br&gt;Item {i}: x" for i in items))


class NewsHttp:
    def __init__(self, feeds, tickers=None, days=None):
        self.feeds, self.tickers, self.days, self.asked = feeds, tickers, days or {}, []

    def get_text(self, url, params, **kw):
        assert kw["cache"] is False and url == FIL.SEC_LATEST
        self.asked.append((params["type"], int(params["start"])))
        pages = self.feeds.get(params["type"], [""])
        n = int(params["start"]) // 100
        return None if pages is None else ATOM.format(pages[n] if n < len(pages) else "")

    def get_json(self, url, params=None, **kw):
        if "sec.gov" in url:
            return self.tickers
        self.asked.append((params["fromDate"], kw.get("cache", True)))
        rows = self.days.get(params["fromDate"], [])
        return None if rows is None else {"result": json.dumps(rows)}


def test_us_news_of_the_day_is_read_back_to_what_was_known(tmp_path):
    index = [{"id": "US:ACN", "m": "US", "s": "ACN", "t": "S"}, {"id": "US:SPY", "m": "US", "s": "SPY", "t": "ETF"}]
    tickers = {"fields": ["cik", "name", "ticker", "exchange"], "data": [[1467373, "Accenture", "ACN", "NYSE"], [5, "Other", "ZZZ", "NYSE"], [884394, "SPDR", "SPY", "NYSE"]]}
    a = entry("8-K", 1467373, "0001467373-26-000001", "2026-12-23T11:02:03-05:00", ("2.02", "9.01"))
    b = entry("8-K", 5, "0000000005-26-000002", "2026-12-23T10:30:00-05:00", ("4.02",))                   # not on the site
    c = entry("8-K", 1467373, "0001467373-26-000003", "2026-12-23T10:00:00-05:00", ("9.01",))              # exhibits only: no news
    d = entry("424B5", 1467373, "0001467373-26-000004", "2026-12-22T17:30:00-05:00")
    http = NewsHttp({"8-K": [a + b + c], "424B5": [d]}, tickers)
    now = datetime(2026, 12, 23, 16, 5, tzinfo=timezone.utc)
    r = LN.refresh(tmp_path, "US", index, http, "2026-12-23T02:36+00:00", now)
    doc = json.loads((tmp_path / "US" / "news.json").read_text())
    assert r["news_ok"] and r["news_new"] == 1 and doc["read_utc"] == "2026-12-23T16:05:00Z" and {f for f, _ in http.asked} == set(FIL.LATEST_FORMS)
    (x,) = doc["securities"]["US:ACN"]                                 # the share sale of 17:30 on the 22nd is older than the last full reading
    assert (x["d"], x["t"], x["k"], x["i"]) == ("2026-12-23", "11:02", "results", "2.02") and x["seen"] == int(now.timestamp())
    # one form can't be read: the news stays, the reading isn't complete, and the time of the last complete one stays
    http.feeds["6-K"] = None
    http.feeds["8-K"] = [entry("8-K", 1467373, "0001467373-26-000009", "2026-12-23T11:09:00-05:00", ("4.02",)) + a + b + c]
    r = LN.refresh(tmp_path, "US", index, http, "2026-12-23T02:36+00:00", now.replace(minute=10))
    doc = json.loads((tmp_path / "US" / "news.json").read_text())
    assert not r["news_ok"] and r["missed"] == ["6-K"] and r["news_new"] == 1 and doc["read_utc"] == "2026-12-23T16:05:00Z" and not doc["ok"]
    assert [y["k"] for y in doc["securities"]["US:ACN"]] == ["restate", "results"] and doc["securities"]["US:ACN"][1]["seen"] == int(now.timestamp())


def test_hong_kong_news_of_the_day_is_asked_for_anew(tmp_path):
    index = [{"id": "HK:0700", "m": "HK", "s": "0700", "t": "S"}, {"id": "HK:2800", "m": "HK", "s": "2800", "t": "ETF"}]
    row = lambda t, code, title, cat, link: {"DATE_TIME": t, "STOCK_CODE": code, "TITLE": title, "LONG_TEXT": "Announcements and Notices - [" + cat + "]", "FILE_LINK": link}   # noqa: E731
    days = {"20261223": [row("23/12/2026 12:31", "00700", "PROFIT WARNING", "Inside Information / Profit Warning", "/a.pdf"), row("23/12/2026 12:20", "09999", "PROFIT WARNING", "Profit Warning", "/b.pdf"),
                         {"DATE_TIME": "23/12/2026 08:40", "STOCK_CODE": "00700", "TITLE": "NEXT DAY DISCLOSURE RETURN", "LONG_TEXT": "Next Day Disclosure Returns - [Share Buyback]", "FILE_LINK": "/c.pdf"}]}
    http = NewsHttp({}, days=days)
    now = datetime(2026, 12, 23, 4, 40, tzinfo=timezone.utc)
    r = LN.refresh(tmp_path, "HK", index, http, "2026-12-23T02:36+00:00", now)
    doc = json.loads((tmp_path / "HK" / "news.json").read_text())
    assert r["news_ok"] and list(doc["securities"]) == ["HK:0700"] and [x["k"] for x in doc["securities"]["HK:0700"]] == ["warn"] and http.asked == [("20261223", False)]
    http.days = {"20261223": None}                                      # no answer: an earlier list is never passed off as today's
    r = LN.refresh(tmp_path, "HK", index, http, "2026-12-23T02:36+00:00", now.replace(minute=45))
    doc = json.loads((tmp_path / "HK" / "news.json").read_text())
    assert not r["news_ok"] and doc["read_utc"] == "2026-12-23T04:40:00Z" and doc["tried_utc"] == "2026-12-23T04:45:00Z" and len(doc["securities"]["HK:0700"]) == 1


# ---------------------------------------------------------------------- the scores after each refresh
def repo_with_data(folder: Path, n: int) -> Path:
    git = lambda *a: subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)   # noqa: E731
    if not folder.exists():
        folder.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "data", str(folder)], check=True, capture_output=True)
        git("config", "uploadpack.allowFilter", "true")
        git("config", "uploadpack.allowAnySHA1InWant", "true")
    for f, x in (("index.json", []), ("filings.json", {"generated_utc": f"2026-12-23T0{n}:36+00:00"}), ("stocks/US_A.json", {"n": n}), ("prices/US_A.json", {}), ("intraday/US_A.json", {}), ("quick.json", {}),
                 ("meta.json", {"price_gaps": [0.1, -0.2] if n == 1 else {"US": {"2026-12-22": 583}}})):
        p = folder / "site_data" / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(x))
    git("add", "-A")
    git("commit", "-q", "-m", str(n))
    return folder


def test_the_job_fetches_only_the_closing_data_it_needs_and_only_when_it_changed(tmp_path):
    src = repo_with_data(tmp_path / "src", 1)
    s = LK.SiteData(tmp_path / "copy", "o/r", "token")
    s.url = "file://" + str(src)
    site = s.refresh()
    assert json.loads((site / "stocks" / "US_A.json").read_text()) == {"n": 1} and s.read_utc == "2026-12-23T01:36+00:00"
    assert s.gaps == {}                                              # a list instead of {market: {day: names}}, as published on December 24, 2026: left out
    assert not (site / "intraday").exists() and not (site / "quick.json").exists()
    sha = s.sha
    assert s.refresh() == site and s.sha == sha
    repo_with_data(src, 2)
    s.refresh()
    assert s.sha != sha and json.loads((site / "stocks" / "US_A.json").read_text()) == {"n": 2} and s.read_utc == "2026-12-23T02:36+00:00" and s.gaps == {"US": {"2026-12-22": 583}}
    shutil.rmtree(src)                                                # GitHub doesn't answer: the copy already there is used
    assert s.refresh() == site
    with pytest.raises(Exception):
        t = LK.SiteData(tmp_path / "none", "o/r", "token")
        t.url = "file://" + str(src)
        t.refresh()


def test_a_failed_score_run_is_reported_and_does_not_stop_the_prices(tmp_path):
    class NoData:
        read_utc = None

        def refresh(self):
            raise RuntimeError("git fetch: no route")
    now, reading = datetime(2026, 12, 23, 16, 5, tzinfo=timezone.utc), Future()
    with pytest.raises(RuntimeError) as e:
        LK.read_news(tmp_path, "US", [], HT.Http(cache_dir=tmp_path / "c"), NoData(), now)
    reading.set_exception(e.value)
    assert LK.score(tmp_path, "US", reading, now) == {"ok": False, "updated": "2026-12-23T16:05:00Z", "why": "failed"} and not (tmp_path / "US" / "grades.json").exists()


def test_a_short_trouble_of_the_network_does_not_end_a_run(monkeypatch):
    waits, n = [], []
    monkeypatch.setattr(LK.time, "sleep", waits.append)

    def shaky():
        n.append(1)
        if len(n) < 3:
            raise requests.ConnectionError("no route") if len(n) == 1 else RuntimeError("GitHub API: 502")
        return "ok"
    assert LK.patiently("reading", shaky) == "ok" and waits == [15, 30]
    with pytest.raises(OSError):                                      # it does give up: the workflow then starts a new run
        LK.patiently("reading", lambda: (_ for _ in ()).throw(requests.Timeout("too slow")), tries=2)


def test_the_days_scores_are_not_replaced_by_nothing_when_github_does_not_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(LK.time, "sleep", lambda s: None)
    b = LK.Branch(tmp_path / "live", "o/r", "secret-token")
    b.url = "file://" + str(tmp_path / "nowhere")
    with pytest.raises(RuntimeError):
        b.open()
    assert not (tmp_path / "live").exists()
    with monkeypatch.context() as mp:                                  # no answer at all: the message must not show the token
        def slow(cmd, **k):
            (tmp_path / "live").mkdir(exist_ok=True)
            raise subprocess.TimeoutExpired(cmd, k["timeout"])
        mp.setattr(LK.subprocess, "run", slow)
        for f in (b.open, lambda: b.git("push", "https://x:secret-token@github.com/o/r.git")):
            with pytest.raises(RuntimeError) as e:
                f()
            assert "no answer within 300 s" in str(e.value) and "secret-token" not in str(e.value)
    shutil.rmtree(tmp_path / "live")
    src = repo_with_data(tmp_path / "src", 1)                          # it answers, but has no such branch yet: the first run ever
    b.url = "file://" + str(src)
    b.open()
    (tmp_path / "live" / "status.json").write_text("{}")
    assert b.publish("first") and subprocess.run(["git", "-C", str(src), "show", "live:status.json"], capture_output=True, text=True).stdout == "{}"
    # an update leaves signposts under the promised name; each gives the status and the version (commit) that has the files
    show = lambda what: subprocess.run(["git", "-C", str(src), "show", what], capture_output=True, text=True).stdout        # noqa: E731
    for k in range(3):
        (tmp_path / "live" / "status.json").write_text(json.dumps({"k": k}))
        assert b.publish("round", [f"US-{1000 + k}"])
    sign = json.loads(show("live:next/US-1002-a.json"))
    assert sign["k"] == 2 and len(sign["v"]) == 40 and json.loads(show(sign["v"] + ":status.json")) == {"k": 2} and show("live:next/US-1002-d.json") == show("live:next/US-1002-a.json")
    assert json.loads(show("live:next/US-1000-b.json"))["k"] == 0 and show("live:status.json") == '{"k": 2}'
    assert subprocess.run(["git", "-C", str(src), "rev-list", "--count", "live"], capture_output=True, text=True).stdout.strip() == "2"       # a snapshot, no history
    (tmp_path / "live" / "status.json").write_text("{}")
    b.publish("last")
    c = LK.Branch(tmp_path / "again", "o/r", "secret-token")           # the next run continues from it
    c.url = b.url
    c.open()
    assert (tmp_path / "again" / "status.json").read_text() == "{}"


def test_a_round_that_fails_does_not_end_the_run(tmp_path, monkeypatch):
    clock, rounds, sent, published, names = [datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc).timestamp()], [], [], [], []
    feeds = []

    class Now(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(clock[0], tz)

    class Folder:
        def __init__(self, folder, repo, token):
            self.folder = folder

        def open(self):
            self.folder.mkdir()

        def publish(self, msg, promised=None):
            names.append(promised)
            published.append(json.loads((self.folder / "status.json").read_text()))
            if len(published) == 1:
                raise OSError("disk")

    def prices(out, m, rows, http, budget_s, now, sess, gently=False, **sources):
        rounds.append((m, sess, now.strftime("%H:%M:%S")))
        if len(rounds) == 1:
            raise KeyError("an answer nobody expected")
        return {"ok": 580, "kept": 0 if len(rounds) < 4 else 575, "failed": 5, "day": "2026-12-23", "by": [580, 0], "refused": False, "share": 0.99, "asked_backup": 5}

    def github(method, path, token, body=None, timeout=30):
        if method == "POST":
            sent.append((path.split("/")[-2], body["inputs"]))
        elif len(sent) + len(rounds) == 0 and clock[0] % 60 == 0:          # the very first question gets no answer
            raise requests.ConnectionError("no route")
        return [] if "/issues" in path else {"workflow_runs": []}
    monkeypatch.setattr(LK, "time", SimpleNamespace(time=lambda: clock[0], sleep=lambda x: clock.__setitem__(0, clock[0] + x)))
    monkeypatch.setattr(LK, "datetime", Now)
    monkeypatch.setattr(LK, "Branch", Folder)
    monkeypatch.setattr(LK, "gh", github)
    monkeypatch.setattr(LK, "read_news", lambda *a: None)
    monkeypatch.setattr(LK, "read_feeds", lambda *a: feeds.append(1))
    monkeypatch.setattr(LK, "score", lambda *a: {"ok": True})
    monkeypatch.setattr(LK.LP, "load_index", lambda src: [])
    monkeypatch.setattr(LK.LP, "run", prices)
    for k, v in (("GITHUB_REPOSITORY", "o/r"), ("GH_TOKEN", "x"), ("GITHUB_RUN_ID", "77"), ("RUNNER_TEMP", str(tmp_path))):
        monkeypatch.setenv(k, v)
    LK.main(["--out", str(tmp_path / "live"), "--minutes", "17"])
    assert rounds == [("US", "regular", "15:00:15"), ("US", "regular", "15:05:20"), ("US", "regular", "15:10:20"), ("US", "regular", "15:15:20")]
    us = [x["markets"]["US"] for x in published if "updated" in x["markets"].get("US", {})]
    assert [x["updated"] for x in us] == ["2026-12-23T15:05:20Z", "2026-12-23T15:10:20Z", "2026-12-23T15:15:20Z"]
    # each update is left under the name that the update before promised: an open page can work it out
    at = lambda t: int(datetime.fromisoformat(t).timestamp())                                       # noqa: E731
    assert names[-2:] == [[f"US-{at('2026-12-23T15:10:20+00:00')}"], [f"US-{at('2026-12-23T15:15:20+00:00')}"]] and us[-1]["next"] == "2026-12-23T15:20:20Z"
    assert [x["good"] for x in us] == ["2026-12-23T15:05:20Z", "2026-12-23T15:10:20Z", "2026-12-23T15:10:20Z"]     # the last time new prices came in
    assert sent == [("live.yml", {"after": "77"})]                      # and at its end it starts its successor
    assert len(feeds) == 2                                             # 15:00 and 15:10: the news feeds are read every 10 minutes at most


def test_updates_that_cannot_be_saved_and_scores_that_fail_for_an_hour_open_the_alarm(tmp_path, monkeypatch):
    clock, told, bad = [0.0], [], {"push": True}

    class Now(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(clock[0], tz)
    monkeypatch.setattr(LK, "time", SimpleNamespace(time=lambda: clock[0], sleep=lambda x: clock.__setitem__(0, clock[0] + x)))
    monkeypatch.setattr(LK, "datetime", Now)
    monkeypatch.setattr(LK, "Branch", lambda folder, repo, token: SimpleNamespace(open=lambda: folder.mkdir(exist_ok=True), publish=lambda *a: not bad["push"]))
    monkeypatch.setattr(LK, "gh", lambda *a, **k: {"workflow_runs": []})
    monkeypatch.setattr(LK, "alarm", lambda repo, token, x, who="live", unseen=(): told.append((f"{Now.now(timezone.utc):%H:%M}", x)))
    monkeypatch.setattr(LK, "read_news", lambda *a: None)
    monkeypatch.setattr(LK, "read_feeds", lambda *a: None)
    monkeypatch.setattr(LK, "score", lambda *a: {"ok": bad["push"], "why": "failed", "from": "2026-12-22"})
    monkeypatch.setattr(LK.LP, "load_index", lambda src: [])
    monkeypatch.setattr(LK.LP, "run", lambda *a, **k: {"ok": 585, "kept": 0, "failed": 0, "day": "2026-12-23", "by": [585, 0], "refused": False, "share": 1, "asked_backup": 0})
    for k, v in (("GITHUB_REPOSITORY", "o/r"), ("GH_TOKEN", "x"), ("GITHUB_RUN_ID", "77"), ("RUNNER_TEMP", str(tmp_path))):
        monkeypatch.setenv(k, v)
    for what in ("could not be saved for", "scores could not be worked out for"):
        clock[0], bad["push"] = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc).timestamp(), what.startswith("could")
        shutil.rmtree(tmp_path / "live", ignore_errors=True)
        told.clear()
        LK.main(["--out", str(tmp_path / "live"), "--minutes", "150"])
        heard = [t for t, x in told if any(what in y for y in x)]
        assert heard and all(len(x) <= 1 for _, x in told) and "15:30" < heard[0] <= "16:35", (what, told)


def test_the_news_feeds_are_kept_with_the_time_of_their_last_reading(tmp_path, monkeypatch):
    rows = [{"id": "US:KKR", "s": "KKR", "m": "US", "n": "KKR & Co. Inc.", "t": "S"}]
    say = "UBS Group cut their target price on KKR & Co. Inc. from $130.00 to $110.00 and set a “buy” rating on the stock in a report on Tuesday, December 22nd."
    feed = f"<rss><item><title>KKR &amp; Co. Inc. (NYSE:KKR) news</title><link>https://x/1</link><pubDate>Wed, 23 Dec 2026 14:00:00 +0000</pubDate><content:encoded><![CDATA[<p>News. {say} More.</p>]]></content:encoded></item></rss>"
    http = SimpleNamespace(open_circuit=set(), failures={}, up=True)
    http.get = lambda url, **k: feed.encode() if http.up and "paged" not in url and "defenseworld" in url else None
    now = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    LK.read_feeds(tmp_path, rows, http, now)
    H = json.loads((tmp_path / "headlines.json").read_text())
    assert H["names"]["US:KKR"][0]["to"] == 110.0 and H["read"] == {"us": "2026-12-23T15:00:00Z"} and "world" in H["failed"] and not (tmp_path / "headlines.tmp").exists()
    http.up = False                                                    # no answer: the list stays, and so does the time of the last reading
    LK.read_feeds(tmp_path, rows, http, now + timedelta(hours=1))
    K = json.loads((tmp_path / "headlines.json").read_text())
    assert K["names"] == H["names"] and K["read"] == H["read"] and K["failed"]["us"] == "2026-12-23T16:00:00Z"
    # after four days without an answer the owner is told
    calm = {"US": {"good": "2026-12-28T16:59:00Z"}}
    assert LK.trouble(datetime(2026, 12, 28, 17, tzinfo=timezone.utc), calm, {}, "2026-12-26T15:00:00Z") == []
    assert "count as neutral" in LK.trouble(datetime(2026, 12, 28, 17, tzinfo=timezone.utc), calm, {}, "2026-12-23T15:00:00Z")[0]


def test_the_timers_are_switched_on_again_so_that_github_never_stops_them(monkeypatch):
    done = []

    def github(method, path, token, body=None, timeout=30):
        if method == "PUT":
            done.append(path)
            return None
        return {"workflows": [{"id": 1, "state": "active", "path": ".github/workflows/live.yml"}, {"id": 2, "state": "disabled_inactivity", "path": ".github/workflows/news.yml"},
                              {"id": 3, "state": "disabled_manually", "path": ".github/workflows/x.yml"}, {"id": 4, "state": "active", "path": "dynamic/pages/pages-build-deployment"}]}
    monkeypatch.setattr(LK, "gh", github)
    assert LK.keep_timers("o/r", "x") == 2                             # one the owner switched off stays off
    assert done == ["/repos/o/r/actions/workflows/1/enable", "/repos/o/r/actions/workflows/2/enable"]
    monkeypatch.setattr(LK, "gh", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("HTTP 403")))
    assert LK.keep_timers("o/r", "x") == 0                             # a refusal doesn't stop the prices


def test_the_owner_hears_once_when_no_fresh_data_comes_in_and_again_when_it_does(monkeypatch):
    now = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)                                      # noon in New York; Hong Kong is closed
    fine = {"US": {"good": "2026-12-23T16:58:00Z"}, "HK": {"good": "2026-12-23T08:10:00Z"}}
    assert LK.trouble(now, fine, {"US": "2026-12-22", "HK": "2026-12-23"}) == []
    old = LK.trouble(now, {"US": {"good": "2026-12-23T15:30:00Z"}}, {"US": "2026-12-21"})
    assert len(old) == 2 and "no new prices for 90 minutes" in old[0] and "2026-12-21" in old[1] and "2026-12-22" in old[1]
    assert "more than 60 minutes" in LK.trouble(now, {}, {})[0]
    assert LK.trouble(now, {"US": {"good": None, "no_trading_today": True}}, {}) == []
    lost = LK.trouble(now, {"US": {"good": "2026-12-23T16:59:00Z"}}, {}, gaps={"US": {"2026-12-22": 583}})
    assert len(lost) == 1 and "left out 2026-12-22 for 583 names" in lost[0]
    # a check that fails never stops the job that brings the prices, and it neither opens nor closes the alarm (December 24, 2026)
    asked = []
    with monkeypatch.context() as mp:
        mp.setattr(LK, "alarm", lambda *a, **k: asked.append(a) or "none")
        assert "failed (AttributeError" in LK.health("a/b", "t", now, fine, {}, None, None, {"US": [0.1, 0.2]}) and not asked
        assert "all well | alarm: none" in LK.health("a/b", "t", now, fine, {}, None, None, {}) and len(asked) == 1
    assert LK.trouble(datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc), {}, {}) == []               # half an hour after the opening it is too early to say
    assert LK.trouble(datetime(2026, 12, 28, 17, 0, tzinfo=timezone.utc), {"US": {"good": "2026-12-28T16:59:00Z"}}, {"US": "2026-12-24"}) == []   # Christmas and a weekend between
    # nothing can be saved, or no scores: the prices look fine, and still the page is old
    assert LK.trouble(now, fine, {}, unsaved=59) == [] and "could not be saved for 75 minutes" in LK.trouble(now, fine, {}, unsaved=75)[0]
    s = lambda **x: {**fine, "US": {**fine["US"], "scores": x}}                              # noqa: E731
    assert LK.trouble(now, s(ok=True), {}) == [] == LK.trouble(now, s(ok=False, why="failed", failing_since="2026-12-23T16:10:00Z"), {})
    told = LK.trouble(now, s(ok=False, why="failed", failing_since="2026-12-23T15:50:00Z"), {})
    assert len(told) == 1 and "scores could not be worked out for 70 minutes: the program that works them out stopped with an error" in told[0]
    assert "more than 60 minutes: too many securities" in LK.trouble(now, s(ok=False, why="source", failing_since="2026-12-22T15:50:00Z"), {})[0]
    # an exchange that was closed yesterday though the calendar doesn't know it: no closing price is missing
    assert LK.trouble(now, {"US": {**fine["US"], "days_off": ["2026-12-22"]}}, {"US": "2026-12-21"}) == []
    issues, sent = [], []

    def github(method, path, token, body=None, timeout=30):
        sent.append((method, path.split("?")[0]))
        if method == "POST" and path.endswith("/issues"):
            issues.append({"number": 5, "title": body["title"], "body": body["body"]})
        elif method == "PATCH":
            issues.clear()
        return issues if method == "GET" else {}
    monkeypatch.setattr(LK, "gh", github)
    assert LK.alarm("o/r", "x", []) == "none" and LK.alarm("o/r", "x", old) == "opened" and LK.alarm("o/r", "x", old) == "open"
    assert len(issues) == 1 and "no new prices for 90 minutes" in issues[0]["body"]
    assert LK.alarm("o/r", "x", []) == "closed" and issues == [] and sent[-2:] == [("POST", "/repos/o/r/issues/5/comments"), ("PATCH", "/repos/o/r/issues/5")]
    text = (ROOT / ".github" / "workflows" / "live.yml").read_text()
    assert "issues: write" in text and f't="{LK.ALARM}"' in text        # the last job of the workflow writes the same alarm


def test_the_contact_address_is_always_passed_as_a_secret():
    """Job logs of this repository are public, and a plain variable is printed in them; a secret of a called workflow is not."""
    for f in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for line in f.read_text().split("\n"):
            if "SEC_CONTACT_EMAIL" in line and not line.strip().startswith("#"):
                name, value = [x.strip() for x in line.split(":", 1)]
                assert (name == "contact") if "vars." in value else ("secrets.contact" in value), f"{f.name}: {line.strip()}"


def test_two_checks_share_one_alarm_and_never_close_it_against_each_other(monkeypatch):
    issues, told = {}, []

    def github(method, path, token, body=None, timeout=30):
        if method == "GET":
            return [dict(x) for x in issues.values() if x["state"] == "open"]
        if path.endswith("/issues"):
            n = len(issues) + 1
            issues[n] = {"number": n, "title": body["title"], "body": body["body"], "state": "open"}
        elif path.endswith("/comments"):
            told.append(body["body"])
        else:
            issues[int(path.split("/")[-1])].update(body)
        return {}
    monkeypatch.setattr(LK, "gh", github)
    say = lambda who, *bad: LK.alarm("o/r", "x", list(bad), who)                              # noqa: E731
    assert say("check", "the news update is old") == "opened" and say("live") == "open" and issues[1]["state"] == "open"           # all well there is not all well here
    assert say("live", "no prices for 65 minutes") == "open" and len(issues) == 1 and len(told) == 1 and "no prices for 65" in told[0]
    assert say("live", "no prices for 95 minutes") == "open" and len(told) == 1 and "95 minutes" in issues[1]["body"] and "the news update is old" in issues[1]["body"]
    assert say("check") == "open" and "news update" not in issues[1]["body"] and "95 minutes" in issues[1]["body"] and issues[1]["state"] == "open"
    assert say("check") == "open" and say("live") == "closed" and issues[1]["state"] == "closed" and say("live") == "none"
    # the workflow's own message, without a mark, belongs to the live job
    github("POST", "/repos/o/r/issues", "x", {"title": LK.ALARM, "body": "The job stopped three times."})
    assert say("check") == "open" and issues[2]["state"] == "open" and say("live") == "closed"
    # an issue with this title from an older version, and the page of pull requests, don't confuse it
    monkeypatch.setattr(LK, "gh", lambda *a, **k: [{"title": LK.ALARM, "number": 9, "body": None, "pull_request": {}}] if a[0] == "GET" else {})
    assert say("live") == "none"


def test_a_full_update_that_could_not_be_started_does_not_stop_the_next_run():
    now = datetime(2026, 12, 24, 3, 0, tzinfo=timezone.utc)
    seen = {"update-HK-2026-12-23": "failed", "data-HK-2026-12-23": "2026-12-23T08:42:00Z", "update-US-2026-12-19": "2026-12-19T21:25:00Z"}
    assert LK.still_known(seen, now) == {k: v for k, v in seen.items() if "US" not in k} and LK.still_known(None, now) == {}


def test_a_crashed_run_starts_the_next_one():
    text = (ROOT / ".github" / "workflows" / "live.yml").read_text().split("\n  again:\n")[1]       # the last job of the workflow
    assert "    needs: live\n    if: failure() || " in text and "secrets.GITHUB_TOKEN" in text
    assert 'gh workflow run live.yml -R "$GITHUB_REPOSITORY" --ref main -f after="$GITHUB_RUN_ID"' in text
    assert "status=failure" in text and '"${n:-0}" -ge 3' in text                                        # and it can't go round in circles for ever


def test_the_live_job_starts_with_only_what_it_installs():
    """On December 23, 2026 the job stopped at its first line: it installs requests only, and a new part asked for numpy."""
    root = Path(__file__).resolve().parents[1]
    line = [re.split(r"[><=]", x)[0] for x in re.search(r"run: pip install (.+)", (root / ".github/workflows/live_run.yml").read_text())[1].split()]
    assert "/live_run.yml)" in (root / ".github/workflows/tests.yml").read_text()        # where the tests on GitHub read this very line
    names = {"scikit-learn": "sklearn"}
    pins = [x.strip() for x in (root / "requirements.txt").read_text().split("\n") if x.strip()]
    assert all(re.fullmatch(r"[\w\-]+==[\d.]+", x) for x in pins)       # exact versions: an outside upgrade can't stop the site one day
    all_ = [re.split(r"[><=]", x)[0].strip() for x in pins]
    missing = [names.get(x, x) for x in all_ if x not in line]
    assert "numpy" in missing and "requests" not in missing
    code = f"""
import sys
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in {missing!r}: raise ModuleNotFoundError("the live job doesn't install " + name)
sys.meta_path.insert(0, Block()); sys.path[:0] = ["scripts", "."]
import live_keeper
print("ok")
"""
    r = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True)
    assert r.stdout.strip() == "ok", r.stderr[-600:]


def test_after_a_refusal_one_request_goes_first_and_a_long_run_asks_less_often(tmp_path):
    rows = [{"id": f"US:S{i}", "m": "US", "y": f"S{i}"} for i in range(70)]
    now = datetime(2026, 12, 23, 17, 22, 20, tzinfo=timezone.utc)

    class Refusing:
        asked = 0

        def get_json(self, url, params, **kw):
            self.asked += 1
            return None

    h = Refusing()
    res = LP.run(tmp_path, "US", rows, h, now=now, sess="regular", gently=True)
    assert res["ok"] == 0 and res["failed"] == 71 and h.asked == 2           # one list of names, at the two addresses; not all four lists
    h = Refusing()
    LP.run(tmp_path, "US", rows, h, now=now, sess="regular")
    assert h.asked == 8

    class Answering(Refusing):
        def get_json(self, url, params, **kw):
            self.asked += 1
            t = int(now.timestamp()) - 60
            return {s: {"timestamp": [t], "close": [10.0], "chartPreviousClose": 9.0} for s in params["symbols"].split(",")}

    h = Answering()
    res = LP.run(tmp_path, "US", rows, h, now=now, sess="regular", gently=True)
    assert res["ok"] == 71 and h.asked == 4                                  # answered: the others follow at once, each once

    class Http:
        stats = {LP.HOST: {"ok": 1700, "refused": 60, "fail": 10, "cached": 5}}
    assert LK.asked_so_far(Http) == LP.TRIED and 300 == LP.REG < LP.THIN == 600
    # a run of 345 minutes in regular trading: 59 rounds of 30 requests, then every 10 minutes: under the 1,950 that were refused
    n, t = 0, 0
    while t < 345 * 60:
        n, t = n + 30, t + (LP.THIN if n + 30 >= LP.TRIED else LP.REG)
    assert n < 1950


@pytest.mark.parametrize("name, text", [("status.json", "[]"), ("status.json", '{"markets": [], "updates_started": [1]}'), ("headlines.json", "[]"), ("headlines.json", '{"read": null}'),
                                        ("news/state.json", '{"gdelt": null}'), ("news/state.json", "7")])
def test_a_file_of_another_form_never_stops_the_live_job(name, text, monkeypatch, tmp_path):
    """Dec 24, 2026: a list in place of a number stopped the job at the opening, and at every new start."""
    import types
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r"), monkeypatch.setenv("GH_TOKEN", "t"), monkeypatch.setenv("GITHUB_RUN_ID", "5"), monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    out = tmp_path / "live"
    (out / "news").mkdir(parents=True)
    (out / name).write_text(text)
    clock = [datetime(2026, 12, 28, 15, 35, tzinfo=timezone.utc).timestamp()]          # Monday, 10:35 in New York

    class Now(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(clock[0], tz)
    rounds, checks = [], []
    for k, v in {"datetime": Now, "time": types.SimpleNamespace(time=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s)),
                 "gh": lambda *a, **k: {"workflow_runs": []} if "runs" in a[1] else [], "Branch": lambda *a: types.SimpleNamespace(open=lambda: None, publish=lambda *a: True),
                 "Collector": lambda *a: types.SimpleNamespace(tend=lambda: False, stop=lambda: None), "read_news": lambda *a: out, "read_feeds": lambda *a: {},
                 "score": lambda *a: {"ok": True, "from": "2026-12-24"}, "health": lambda *a: checks.append(1)}.items():
        monkeypatch.setattr(LK, k, v)
    monkeypatch.setattr(LK.LP, "load_index", lambda s: [])
    monkeypatch.setattr(LK.LP, "run", lambda *a, **k: rounds.append(a[1]) or {"market": a[1], "ok": 500, "failed": 0, "kept": 0, "quiet": 0, "day": "2026-12-28", "by": [500, 0],
                                                                         "refused": False, "share": 1, "asked_backup": 0})
    LK.main(["--out", str(out), "--minutes", "30"])
    assert rounds.count("US") >= 5 and checks


def test_nothing_looked_at_is_not_all_well(monkeypatch):
    """Found in the review of December 25, 2026: while US prices failed for days, the alarm said "All is well again" each evening, because
    the check ran in Hong Kong's first hour, when no market can be judged yet."""
    issues, told = {}, []

    def github(method, path, token, body=None, timeout=30):
        if method == "GET":
            return [dict(x) for x in issues.values() if x["state"] == "open"]
        if path.endswith("/issues"):
            issues[1] = {"number": 1, "title": body["title"], "body": body["body"], "state": "open"}
        elif path.endswith("/comments"):
            told.append(body["body"])
        else:
            issues[1].update(body)
        return {}
    monkeypatch.setattr(LK, "gh", github)
    dead, utc = {"US": {"good": "2026-12-28T14:40:00Z"}}, timezone.utc
    at = lambda *t, **m: LK.health("o/r", "x", datetime(2026, 12, *t, tzinfo=utc), {**dead, **m}, {})       # noqa: E731
    at(28, 18, 0)
    assert issues[1]["state"] == "open" and "United States: no new prices" in issues[1]["body"] and "no new prices" in issues[1]["body"]
    at(29, 1, 40)                                                                               # Hong Kong's first ten minutes: no market can be judged
    assert issues[1]["state"] == "open" and told == []
    at(29, 3, 0, HK={"good": "2026-12-29T02:58:00Z"})                                           # Hong Kong is fine, New York is closed
    at(29, 3, 30, HK={"good": "2026-12-29T03:28:00Z"})
    assert issues[1]["state"] == "open" and told == [] and issues[1]["body"].count(LK.LATER) == 1
    at(29, 18, 0, US={"good": "2026-12-29T17:58:00Z"})                                          # New York is judged and fine
    assert issues[1]["state"] == "closed" and "All is well again" in told[-1]
    # the message of a crashed job has no market: it is closed by the first check that could judge one
    issues[1] = {"number": 1, "title": LK.ALARM, "body": "The job stopped three times.", "state": "open"}
    at(29, 1, 40)
    assert issues[1]["state"] == "open"
    at(29, 3, 0, HK={"good": "2026-12-29T02:58:00Z"})
    assert issues[1]["state"] == "closed"
