"""scripts/live_prices.py: parsing Yahoo's spark answers, 5-minute bars, exchange clocks and trading hours (synthetic
answers only; nothing is downloaded)."""
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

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
    # Monday 14 Dec, 10:50 UTC = 05:50 New York: the US pre-market (the user's screenshot of a US share)
    assert LP.phase("US", at(10, 50)) == ("pre", 600) and LP.phase("HK", at(10, 50))[0] == "closed"
    assert LP.phase("US", at(15, 0)) == ("regular", 300) and LP.phase("US", at(22, 0)) == ("post", 600)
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
    assert list(q["q"]) == ["HK:0700"] and q["q"]["HK:0700"] == [356.0, 347.2, t[-1], 356.0, "regular"]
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


def test_keeper_starts_each_full_update_once_after_the_close():
    at = lambda h, m, d=14: datetime(2026, 12, d, h, m, tzinfo=timezone.utc)  # noqa: E731
    both = lambda m: {f"update-{m}-2026-12-14": "x", f"data-{m}-2026-12-14": "x"}   # noqa: E731
    assert LK.due_updates(at(8, 39), {}, "phase1") == []
    due = LK.due_updates(at(8, 40), {}, "phase1")
    # two steps: prices, scores and charts first (no company data), then the market's company data
    assert [k for k, _ in due] == ["update-HK-2026-12-14", "data-HK-2026-12-14"]
    assert due[0][1]["collect"] == "none" and due[1][1]["collect"] == "HK" and due[0][1]["phase"] == "phase1"
    assert due[0][1]["reason"] == "after the Hong Kong close: prices, scores and charts"
    assert [k for k, _ in LK.due_updates(at(9, 30), {"update-HK-2026-12-14": "x"}, "all")] == ["data-HK-2026-12-14"]
    assert LK.due_updates(at(9, 30), both("HK"), "all") == []
    assert [k for k, _ in LK.due_updates(at(10, 0), {}, "all")] == ["update-HK-2026-12-14", "data-HK-2026-12-14"]   # catch-up
    assert LK.due_updates(at(11, 41), {}, "all") == []                                     # too late: the timer's job
    assert [k for k, i in LK.due_updates(at(21, 25), both("HK"), "all")] == ["update-US-2026-12-14", "data-US-2026-12-14"]
    assert LK.due_updates(at(21, 25, 19), {}, "all") == []                                 # Saturday
    assert LK.next_update_time(at(10, 0), both("HK")) == at(21, 25)
    assert LK.next_update_time(at(10, 0), {"update-HK-2026-12-14": "x"}) == at(10, 0)       # the second step is due
    assert LK.next_update_time(at(22, 0), {**both("HK"), **both("US")}) == at(8, 40, 15)
    # a failed start is held back for 5 minutes, then tried again
    held = LK.held(both("HK") | {"update-HK-2026-12-14": "x"}, {"data-HK-2026-12-14": (1, at(8, 40).timestamp())}, at(8, 43))
    assert LK.due_updates(at(8, 43), {**held, "update-HK-2026-12-14": "x"}, "phase1") == []
    held2 = LK.held({"update-HK-2026-12-14": "x"}, {"data-HK-2026-12-14": (1, at(8, 40).timestamp())}, at(8, 46))
    assert [k for k, _ in LK.due_updates(at(8, 46), held2, "phase1")] == ["data-HK-2026-12-14"]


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
    """Yahoo's v8 spark answers HTTP 400 for extended hours (14 Dec 2026), v7 answers them; the closing auction's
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
    assert http.urls[0] == (LP.SPARK, "false") and http.urls[1] == (LP.SPARK_EXTENDED, "true")
    b = json.loads((tmp_path / "US" / "bars" / "US_ACN.json").read_text())
    assert [x[4] for x in b["bars"]] == [233.84, 233.8, 233.7]          # the 15:55 bar keeps the official close
    q = json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]["US:ACN"]
    assert q[0] == 233.7 and q[3] == 233.84 and q[4] == "post"


def test_a_new_days_previous_close_comes_from_the_last_session_not_an_old_one(tmp_path):
    """15 Dec 2026: the US pre-market answer gave Friday's close (127.53) as Tuesday's previous close; Monday's was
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
    assert json.loads((tmp_path / "US" / "quotes.json").read_text())["q"]["US:NVDA"][1] == 123.62
