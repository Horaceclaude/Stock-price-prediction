"""Downloads are reused only while they include each market's latest final close (not merely while they are young)."""
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from engine.data import prices as PR
from engine.pipeline import collect as COL


def ts(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M")


def test_last_final_close_both_markets_and_daylight_saving():
    # Monday Dec 14, 2026, 10:00 UTC (18:00 HKT, 05:00 New York)
    assert iso(PR.last_final_close("HK", ts("2026-12-14T10:00"))) == "2026-12-14 08:30"
    assert iso(PR.last_final_close("US", ts("2026-12-14T10:00"))) == "2026-12-11 21:20"   # Friday, winter time
    # before the Hong Kong close on Monday: Friday's close
    assert iso(PR.last_final_close("HK", ts("2026-12-14T08:00"))) == "2026-12-11 08:30"
    # Sunday: Friday's closes
    assert iso(PR.last_final_close("HK", ts("2026-12-13T12:00"))) == "2026-12-11 08:30"
    # US summer time: 16:20 New York = 20:20 UTC
    assert iso(PR.last_final_close("US", ts("2026-07-15T21:00"))) == "2026-07-15 20:20"
    assert iso(PR.last_final_close("US", ts("2026-07-15T20:00"))) == "2026-07-14 20:20"


def test_is_current_measures_from_the_close_not_by_age():
    # the bug of Dec 14: prices fetched at 04:18 UTC (Hong Kong mid-session) were reused at 08:51 UTC
    assert not PR.is_current(ts("2026-12-14T04:18"), "0700.HK", ts("2026-12-14T08:51"))
    assert PR.is_current(ts("2026-12-14T04:18"), "AAPL", ts("2026-12-14T08:51"))          # no US close since
    assert PR.is_current(ts("2026-12-14T08:45"), "0700.HK", ts("2026-12-14T21:30"))
    assert not PR.is_current(ts("2026-12-14T08:45"), "AAPL", ts("2026-12-14T21:30"))     # US closed at 21:00
    assert PR.is_current(ts("2026-12-14T08:45"), "^GSPC", ts("2026-12-14T10:00"))
    assert not PR.is_current(ts("2026-12-14T07:00"), "^HSI", ts("2026-12-14T10:00"))
    # currencies: after both markets' latest closes
    assert PR.is_current(ts("2026-12-14T08:45"), "USDHKD=X", ts("2026-12-14T10:00"))
    assert not PR.is_current(ts("2026-12-14T08:45"), "USDHKD=X", ts("2026-12-14T21:30"))
    assert not PR.is_current(None, "AAPL")
    # more than a week old is never current
    assert not PR.is_current(ts("2026-12-01T22:00"), "AAPL", ts("2026-12-14T10:00"))


def test_cache_max_age_accepts_only_responses_after_the_close():
    now = ts("2026-12-14T10:00")
    assert abs(PR.cache_max_age("0700.HK", now) - 90 * 60) < 1     # fetched after 08:30 UTC
    assert PR.cache_max_age("0700.HK", ts("2026-12-14T08:30:30")) == 60.0


def _px(last_day, n=300):
    idx = pd.bdate_range(end=last_day, periods=n)
    c = np.linspace(10, 12, n)
    df = pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "adjclose": c, "volume": 1.0, "dividend": 0.0}, index=idx)
    df.attrs["stale_days"] = 0
    return df


def test_refresh_prices_updates_only_stale_markets_and_keeps_the_bundle_age(tmp_path, monkeypatch):
    monkeypatch.setattr(COL, "BUNDLES", tmp_path)
    now = ts("2026-12-14T09:00")
    hk = {"meta": {"id": "HK:0700", "yahoo": "0700.HK"}, "prices": _px("2026-12-11"), "collected": "2026-12-14T04:18:00"}
    us = {"meta": {"id": "US:AAPL", "yahoo": "AAPL"}, "prices": _px("2026-12-11"), "collected": "2026-12-14T04:20:00"}
    for b in (hk, us):
        COL.save_bundle(b)
    old_mtime = ts("2026-12-14T04:20")
    import os
    os.utime(COL.bundle_path("HK:0700"), (old_mtime, old_mtime))
    calls = []

    def fake(http, sym):
        calls.append(sym)
        return _px("2026-12-14")

    monkeypatch.setattr(COL, "price_history", fake)
    out = COL.refresh_prices(None, [hk, us], now=now)
    assert calls == ["0700.HK"] and out["refreshed"] == 1 and out["current"] == 1
    assert hk["prices"].index[-1] == pd.Timestamp("2026-12-14")
    assert COL.load_bundle("HK:0700")["prices"].index[-1] == pd.Timestamp("2026-12-14")
    assert abs(COL.bundle_path("HK:0700").stat().st_mtime - old_mtime) < 1   # company data keeps its age
    # a failed download (stale copy) leaves the bundle alone
    hk2 = {"meta": {"id": "HK:0005", "yahoo": "0005.HK"}, "prices": _px("2026-12-11"), "collected": "2026-12-14T04:18:00"}

    def stale(http, sym):
        df = _px("2026-12-11")
        df.attrs["stale_days"] = 3
        return df

    monkeypatch.setattr(COL, "price_history", stale)
    out = COL.refresh_prices(None, [hk2], now=now)
    assert out["failed"] == 1 and "prices_at" not in hk2


def test_a_copy_missing_the_latest_day_is_asked_for_again():
    # fetched after the Hong Kong close but still without Monday (Yahoo's daily row was empty): stale after an hour
    fri, mon = pd.Timestamp("2026-12-11").date(), pd.Timestamp("2026-12-14").date()
    assert PR.expected_last_day("0700.HK", ts("2026-12-14T19:00")) == mon
    assert PR.expected_last_day("AAPL", ts("2026-12-14T19:00")) == fri
    assert not PR.is_current(ts("2026-12-14T17:10"), "0700.HK", ts("2026-12-14T19:00"), last_day=fri)
    assert PR.is_current(ts("2026-12-14T18:30"), "0700.HK", ts("2026-12-14T19:00"), last_day=fri)   # just asked
    assert PR.is_current(ts("2026-12-14T17:10"), "0700.HK", ts("2026-12-14T19:00"), last_day=mon)
    assert PR.is_current(ts("2026-12-14T17:10"), "AAPL", ts("2026-12-14T19:00"), last_day=fri)


class FakeHttp:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def get_json(self, url, params=None, **kw):
        self.calls.append((url, params))
        return self.answer


def test_a_closed_day_is_built_from_the_quote_and_the_five_minute_bars():
    """Yahoo's daily row for Monday Dec 14 was empty at 18:30 UTC while the quote had the 16:08 HKT close."""
    df = _px("2026-12-11")
    off = 8 * 3600
    mon_open = int(ts("2026-12-14T01:30"))
    bars = {"meta": {"gmtoffset": off},
            "timestamp": [mon_open - 3 * 86400 + 300 * i for i in range(3)] + [mon_open + 300 * i for i in range(4)],
            "indicators": {"quote": [{"open": [9, 9, 9, 348.0, 349.0, 350.0, 351.0], "high": [9, 9, 9, 349.5, 350.5, 352.0, 351.5],
                                      "low": [9, 9, 9, 347.5, 348.5, 349.5, 350.5], "close": [9, 9, 9, 349.0, 350.0, 351.0, 351.2],
                                      "volume": [1, 1, 1, 100, 200, 300, 400]}]}}
    http = FakeHttp({"chart": {"result": [bars]}})
    res = {"meta": {"regularMarketPrice": 351.2, "regularMarketTime": int(ts("2026-12-14T08:08")), "gmtoffset": off,
                    "regularMarketDayHigh": 352.4, "regularMarketDayLow": 347.0, "regularMarketVolume": 12345678},
           "events": {"dividends": {}}}
    out = PR.fill_closed_day(df, res, http, "0700.HK", now=ts("2026-12-14T18:30"))
    last = out.iloc[-1]
    assert out.index[-1] == pd.Timestamp("2026-12-14") and out.attrs["filled_last_day"] == "2026-12-14"
    assert (last["open"], last["high"], last["low"], last["close"], last["volume"]) == (348.0, 352.4, 347.0, 351.2, 12345678)
    assert last["adjclose"] == 351.2 and len(out) == len(df) + 1
    assert http.calls[0][1] == {"interval": "5m", "range": "5d", "includePrePost": "false"}   # the charts' request
    # not while the day is still trading, and not when Yahoo's daily row is already there
    assert len(PR.fill_closed_day(df, res, FakeHttp({"chart": {"result": [bars]}}), "0700.HK", now=ts("2026-12-14T05:00"))) == len(df)
    full = _px("2026-12-14")
    assert len(PR.fill_closed_day(full, res, FakeHttp({"chart": {"result": [bars]}}), "0700.HK", now=ts("2026-12-14T18:30"))) == len(full)
    # no 5-minute bars for the day: left for the next run
    assert len(PR.fill_closed_day(df, res, FakeHttp(None), "0700.HK", now=ts("2026-12-14T18:30"))) == len(df)


def test_refresh_prices_asks_again_for_a_history_without_the_latest_day(tmp_path, monkeypatch):
    monkeypatch.setattr(COL, "BUNDLES", tmp_path)
    b = {"meta": {"id": "HK:0700", "yahoo": "0700.HK"}, "prices": _px("2026-12-11"), "prices_at": ts("2026-12-14T17:10"),
         "collected": "2026-12-14T04:18:00"}
    COL.save_bundle(b)
    filled = _px("2026-12-14")
    filled.attrs["filled_last_day"] = "2026-12-14"
    monkeypatch.setattr(COL, "price_history", lambda http, sym: filled)
    out = COL.refresh_prices(None, [b], now=ts("2026-12-14T19:00"))
    assert out["refreshed"] == 1 and out["filled"] == 1 and b["prices"].index[-1] == pd.Timestamp("2026-12-14")


def test_names_far_below_the_last_place_are_not_downloaded_and_the_choice_stays_the_same(tmp_path, monkeypatch):
    monkeypatch.setattr(COL, "BUNDLES", tmp_path)
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()

    def b(i, value, day=today, etf=False, shares=True):
        px = _px(str(day.date()))
        n = value / float(px["close"].iloc[-1])
        fund = pd.DataFrame({"shares_outstanding": [n]}) if shares else pd.DataFrame()
        return {"meta": {"id": f"US:{i}", "yahoo": i, "market": "US", "is_etf": etf}, "prices": px, "fund": fund, "collected": "2020-01-01T00:00:00"}
    B = [b("A", 100), b("B", 90), b("C", 60), b("D", 41), b("E", 39), b("F", 10), b("OLD", 10, today - pd.Timedelta(days=11)), b("NONE", 5, shares=False), b("FUND", 1, etf=True)]
    far = COL.out_of_reach(B, {"US": 3})                             # last place: C with 60, so 40 is the line
    assert far == {"US:E", "US:F"}                                   # an old price, an unknown value and a fund are no reason to leave one out
    assert COL.out_of_reach(B, {"US": 100}) == set() and COL.out_of_reach(B, {"HK": 1}) == set()
    asked = []
    monkeypatch.setattr(COL, "price_history", lambda http, s: asked.append(s) or _px(str(today.date())))
    out = COL.refresh_prices(None, B, skip=far)
    assert set(asked) == {"A", "B", "C", "D", "OLD", "NONE", "FUND"} and out["not needed"] == 2 and out["refreshed"] == 7


def test_the_charts_bars_are_fetched_ahead_into_the_cache_the_charts_read(tmp_path, monkeypatch):
    import json
    import time

    from engine.data.http import Http
    from engine.pipeline import charts as CH

    class Web:                                                       # stands in for the price source
        def __init__(self):
            self.asked = []

        def get(self, url, params=None, headers=None, timeout=None):
            self.asked.append(url)
            t0 = int(time.time()) - 86400
            bars = {"timestamp": [t0 + 300 * k for k in range(20)], "meta": {"gmtoffset": 0, "chartPreviousClose": 9.5},
                    "indicators": {"quote": [{k: [10.0 + i / 10 for i in range(20)] for k in ("open", "high", "low", "close")} | {"volume": [5] * 20}]}}
            body = json.dumps({"chart": {"result": [bars]}}).encode()
            return type("R", (), {"status_code": 404 if "BAD" in url else 200, "content": body, "headers": {}})()

    def http():
        h = Http(tmp_path, gaps={"query1.finance.yahoo.com": 1e-9, "query2.finance.yahoo.com": 1e-9})
        h.session = web
        return h
    web = Web()
    job = {"symbols": ["^GSPC", "^HSI", "AAPL", "BAD"], "until": time.time() + 60}
    assert CH._ahead(job, http()) == 3 and len(web.asked) == 4
    assert CH._ahead(dict(job, until=0), http()) == 0 and len(web.asked) == 4       # out of time: nothing is asked for
    h = http()
    assert CH.fetch_intraday(h, "AAPL")["c"][-1] == 11.9 and len(web.asked) == 4    # the charts then read the same answer without asking again
    # the real process starts, reads its job and ends (no time left, so it asks for nothing)
    p = CH.fetch_ahead(["AAPL"], until=0)
    assert p.wait(timeout=60) == 0
