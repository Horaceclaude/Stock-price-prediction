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
    # Monday 14 Dec 2026, 10:00 UTC (18:00 HKT, 05:00 New York)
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
    # the bug of 14 Dec: prices fetched at 04:18 UTC (Hong Kong mid-session) were reused at 08:51 UTC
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
