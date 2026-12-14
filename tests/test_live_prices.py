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
    assert LP.markets_open(at(10, 0)) == [] and LP.markets_open(at(15, 0, 13)) == []   # between sessions; Sunday
    assert LP.markets_open(at(8, 34)) == ["HK"] and LP.markets_open(at(21, 19)) == ["US"]   # one run after each close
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
    res = LP.run(tmp_path, "HK", rows, FakeHttp(ans))
    assert res["ok"] == 1 and res["failed"] == 2                          # HSBC had no prices; the index had no answer
    q = json.loads((tmp_path / "HK" / "quotes.json").read_text())
    assert list(q["q"]) == ["HK:0700"] and q["q"]["HK:0700"] == [356.0, 347.2, t[-1]]
    b = json.loads((tmp_path / "HK" / "bars" / "HK_0700.json").read_text())
    assert b["tz_offset"] == 8 * 3600 and len(b["bars"]) == 2 and b["bars"][-1][4] == 356.0
    assert not (tmp_path / "HK" / "bars" / "HK_0005.json").exists()
