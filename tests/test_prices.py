"""The price parser must drop a still-trading (partial) day and keep completed ones."""
import pandas as pd

from engine.data.prices import _parse_chart

DAY = 86400
T0 = 1_780_000_000 - (1_780_000_000 % DAY)  # a UTC midnight


def chart(session_start, session_end):
    ts = [T0 + 14 * 3600 + k * DAY for k in range(3)]  # three daily bars, 14:00 UTC
    return {"chart": {"result": [{
        "meta": {"currency": "USD", "gmtoffset": 0,
                 "currentTradingPeriod": {"regular": {"start": session_start, "end": session_end}}},
        "timestamp": ts,
        "indicators": {"quote": [{"open": [1, 2, 3], "high": [1, 2, 3], "low": [1, 2, 3], "close": [1, 2, 3],
                                  "volume": [10, 10, 10]}], "adjclose": [{"adjclose": [1, 2, 3]}]},
    }]}}


def test_partial_day_is_dropped_while_market_open():
    start, end = T0 + 2 * DAY + 13 * 3600, T0 + 2 * DAY + 21 * 3600   # third day's session
    df = _parse_chart(chart(start, end), now=T0 + 2 * DAY + 19 * 3600)  # 19:00 UTC, still open
    assert len(df) == 2 and df["close"].iloc[-1] == 2
    assert df.attrs["currency"] == "USD"


def test_completed_day_is_kept_after_close():
    start, end = T0 + 2 * DAY + 1 * 3600, T0 + 2 * DAY + 8 * 3600     # e.g. Hong Kong session
    df = _parse_chart(chart(start, end), now=T0 + 2 * DAY + 19 * 3600)  # 19:00 UTC, closed
    assert len(df) == 3 and df.index[-1] == pd.Timestamp(T0 + 2 * DAY, unit="s")


def test_fallback_uses_exchange_close_time():
    j = chart(None, None)
    meta = j["chart"]["result"][0]["meta"]
    meta.pop("currentTradingPeriod")
    meta["exchangeTimezoneName"] = "America/New_York"
    # third bar is dated T0 + 2 days; 19:00 UTC that day = 14:00/15:00 in New York -> still open
    df = _parse_chart(j, now=T0 + 2 * DAY + 19 * 3600)
    assert len(df) == 2
    # 23:00 UTC = after the New York close -> keep the bar
    assert len(_parse_chart(j, now=T0 + 2 * DAY + 23 * 3600)) == 3
