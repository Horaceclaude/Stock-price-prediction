"""Chart data written nightly for the website: daily and weekly bars, dividends, results dates, 5-minute bars."""
import math

import numpy as np
import pandas as pd

from engine.pipeline import charts as CH
from engine.pipeline import shortterm as ST


def _px(n=1600, start="2020-09-01"):
    idx = pd.bdate_range(start, periods=n)
    c = np.linspace(100, 200, n)
    return pd.DataFrame({"open": c - 1, "high": c + 2, "low": c - 2, "close": c, "volume": np.arange(n) * 10.0,
                         "adjclose": c, "dividend": [0.5 if i % 250 == 0 and i else 0.0 for i in range(n)]}, index=idx)


def test_daily_and_weekly_bars():
    px = _px()
    px.loc[px.index[5], ["open", "high", "low"]] = np.nan          # a bar with only a close
    px.loc[px.index[7], "high"] = px.loc[px.index[7], "close"] - 5  # a high below the close (bad data)
    p = CH.daily_payload(px, {"results_dates": ["2023-02-01", None, "2024-02-01"]}, "USD")
    d, w = p["d"], p["w"]
    first_week = (px.index.max() - pd.DateOffset(years=CH.DAILY_YEARS)).to_period("W-FRI")
    assert len(d["t"]) == int((px.index.to_period("W-FRI") > first_week).sum())
    assert d["t"][-1] == (px.index[-1] - pd.Timestamp("1970-01-01")).days
    # the daily part starts a new week: the last weekly bar and the first daily bar are in different weeks
    assert pd.Timestamp("1970-01-01") + pd.Timedelta(days=w["t"][-1]) < pd.Timestamp("1970-01-01") + pd.Timedelta(days=d["t"][0])
    assert (pd.Timestamp("1970-01-01") + pd.Timedelta(days=w["t"][-1])).to_period("W-FRI") != \
        (pd.Timestamp("1970-01-01") + pd.Timedelta(days=d["t"][0])).to_period("W-FRI")
    cut = px.index[px.index.to_period("W-FRI") <= first_week].max()
    assert all(lo <= min(o, c) and hi >= max(o, c) for o, hi, lo, c in zip(d["o"], d["h"], d["l"], d["c"]))
    older = CH.clean_ohlc(px[px.index <= cut])
    wk = CH.weekly(older)
    first = older[older.index.to_period("W-FRI") == older.index[0].to_period("W-FRI")]
    assert w["o"][0] == CH._sig(first["open"].iloc[0]) and w["c"][0] == CH._sig(first["close"].iloc[-1])
    assert w["h"][0] == CH._sig(first["high"].max()) and w["v"][0] == int(first["volume"].sum())
    assert w["t"][0] == (first.index.max() - pd.Timestamp("1970-01-01")).days and len(w["t"]) == len(wk)
    assert CH.clean_ohlc(px).loc[px.index[5], "open"] == px.loc[px.index[5], "close"]
    assert len(p["div"]) == len(px) // 250 - (len(px) % 250 == 0) and p["div"][0][1] == 0.5
    assert p["results"] == sorted({(pd.Timestamp(x) - pd.Timestamp("1970-01-01")).days for x in ("2023-02-01", "2024-02-01")})
    assert CH._sig(123.456789123) == 123.457 and CH._sig(0.0012345678) == 0.00123457


def test_intraday_parse_uses_the_exchange_clock_and_skips_gaps():
    ts = [1765377000 + 300 * i for i in range(20)]
    q = {"open": [10.0] * 20, "high": [10.2] * 20, "low": [9.9] * 20, "close": [10.1] * 20, "volume": [100] * 20}
    q["close"][3] = None                                            # a missing bar
    q["high"][4] = 9.0                                              # a high below the close
    j = {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [q]},
                               "meta": {"gmtoffset": -18000, "exchangeTimezoneName": "America/New_York", "chartPreviousClose": 9.8}}]}}
    d = CH.parse_intraday(j)
    assert len(d["t"]) == 19 and d["t"][0] == ts[0] - 18000 and d["range_prev_close"] == 9.8
    assert d["h"][3] >= d["c"][3]                                   # bar 4 (index 3 after the gap) repaired
    assert CH.parse_intraday({"chart": {"result": []}}) is None


def test_simulator_inputs_from_the_short_term_model():
    rng = np.random.default_rng(2)
    pts = ST.shock_points(rng.standard_t(5, 800))
    assert len(pts) == ST.SIM_POINTS and abs(np.mean(pts)) < 1e-3 and abs(np.std(pts) - 1) < 1e-3
    assert pts == sorted(pts)
    assert ST.shock_points(rng.standard_normal(100)) is None        # too few shocks: the browser uses t shocks
    g = ST.sim_garch({"ok": True, "omega": 1e-6, "alpha": 0.05, "beta": 0.9, "next_var_daily": 2e-4})
    assert g == {"omega": 1e-6, "alpha": 0.05, "gamma": 0.0, "beta": 0.9, "nu": 1e6, "var0": 2e-4}
    assert ST.sim_garch({"ok": False}) is None


def test_out_of_sample_forecasts_exported_for_the_accuracy_check():
    days = list(range(20000, 20120))
    v = np.linspace(1e-4, 3e-4, 120)
    out = ST.oos_export({"var": v, "days": days, "returns": np.zeros(120)})
    assert out["t"] == days and len(out["v"]) == 120
    assert out["v"][0] == 1e-4 and out["v"][-1] == 3e-4 and all(abs(a - b) <= 1e-3 * b for a, b in zip(out["v"], v))
    assert ST.oos_export(None) is None and ST.oos_export({"var": v, "returns": v}) is None          # no days
    assert ST.oos_export({"var": v[:40], "days": days[:40]}) is None                                 # too short
    assert ST.oos_export({"var": np.r_[v[:-1], np.nan], "days": days}) is None                       # a missing value


def test_intraday_keeps_each_days_own_clock_across_a_daylight_saving_change():
    # Friday Oct 31, 2025 (New York on UTC-4) and Monday Nov 3, 2025 (UTC-5): both sessions open at 09:30 local time
    fri, mon = 1761917400, 1762180200                               # 13:30 UTC and 14:30 UTC
    ts = [fri + 300 * i for i in range(10)] + [mon + 300 * i for i in range(10)]
    q = {k: [10.0] * 20 for k in ("open", "high", "low", "close")}
    q["volume"] = [1] * 20
    periods = [[{"timezone": "EDT", "start": fri, "end": fri + 23400, "gmtoffset": -14400}],
               [{"timezone": "EST", "start": mon, "end": mon + 23400, "gmtoffset": -18000}]]
    j = {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [q]},
                               "meta": {"gmtoffset": -18000, "tradingPeriods": periods}}]}}
    d = CH.parse_intraday(j)
    open_times = [t % 86400 for t in (d["t"][0], d["t"][10])]
    assert open_times == [9 * 3600 + 1800, 9 * 3600 + 1800]       # 09:30 on both days
    # without trading periods every bar takes today's offset (the old behavior)
    j["chart"]["result"][0]["meta"].pop("tradingPeriods")
    assert CH.parse_intraday(j)["t"][0] % 86400 == 8 * 3600 + 1800


def test_realized_variance_per_day_from_5_minute_bars():
    day1, day2 = 20000 * 86400 + 34200, 20001 * 86400 + 34200
    t = [day1 + 300 * i for i in range(12)] + [day2 + 300 * i for i in range(12)]
    o = [100.0] * 24
    c = [100.0 * math.exp(0.001 * (i + 1)) for i in range(12)] + [101.0 * math.exp(-0.002 * (i + 1)) for i in range(12)]
    o[12] = 101.0                                               # the second day opens at 101
    rows = CH.realized_variance({"t": t, "o": o, "c": c})
    assert [r["day"] for r in rows] == [20000, 20001] and rows[0]["bars"] == 12
    assert math.isclose(rows[0]["rv"], 12 * 0.001 ** 2, rel_tol=1e-9)   # 12 returns of 0.1%
    assert math.isclose(rows[1]["rv"], 12 * 0.002 ** 2, rel_tol=1e-9)
    assert rows[0]["overnight_sq"] is None and math.isclose(rows[1]["overnight_sq"], math.log(101.0 / c[11]) ** 2)
