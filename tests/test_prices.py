"""The price parser must drop a still-trading (partial) day and keep completed ones."""
import numpy as np
import pandas as pd
import pytest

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


def test_clean_prices_removes_bad_prints_and_breaks():
    from engine.data.prices import clean_prices
    idx = pd.bdate_range("2015-01-01", periods=1200)
    rng = np.random.default_rng(1)
    p = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(idx))))
    df = pd.DataFrame({"open": p, "high": p, "low": p, "close": p, "adjclose": p, "volume": 1e5}, index=idx)
    bad = df.copy()
    bad.iloc[500, :5] /= 7.8          # another counter's price mixed in for one day
    bad.iloc[-1, :5] /= 7.8           # and on the latest day
    out, info = clean_prices(bad, "etf")
    assert info["spikes_removed"] == 1 and info["last_print_dropped"] and len(out) == len(df) - 2
    assert np.abs(np.diff(np.log(out["adjclose"].values))).max() < 0.1
    brk = df.copy()
    brk.iloc[:300, :5] *= 8.0         # early history on a different scale
    out, info = clean_prices(brk, "etf")
    assert info["history_cut"] == str(idx[300].date()) and len(out) == len(df) - 300
    real = df.copy()
    real.iloc[700:, :5] *= 0.5        # a genuine 50% fall of a company's shares is kept
    out, info = clean_prices(real, "stock")
    assert len(out) == len(df) and info["history_cut"] is None


def test_clean_prices_removes_duplicated_distribution():
    from engine.data.prices import clean_prices
    idx = pd.bdate_range("2024-01-01", periods=400)
    p = np.full(len(idx), 60.0)
    df = pd.DataFrame({"open": p, "high": p, "low": p, "close": p, "adjclose": p, "volume": 1e5, "dividend": 0.0}, index=idx)
    df.iloc[100, df.columns.get_loc("dividend")] = 0.65
    df.iloc[102, df.columns.get_loc("dividend")] = 0.65   # recorded again two days later
    df.iloc[160, df.columns.get_loc("dividend")] = 0.65   # next quarter: a real one
    out, info = clean_prices(df, "etf")
    assert info["duplicate_dividends_removed"] == 1 and out["dividend"].sum() == pytest.approx(1.30)
