"""The price parser must drop a still-trading (partial) day and keep completed ones."""
from datetime import date, datetime, timezone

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


# rows copied from HKEX's Daily Quotations of December 21, 2026 (shortened)
QUOTES = """<html><pre>
                                 QUOTATIONS

 CODE  NAME OF STOCK    CUR PRV.CLO./    ASK/    HIGH/      SHARES TRADED/
                            CLOSING      BID     LOW        TURNOVER ($)

     3 HK &amp; CHINA GAS   HKD    7.04     7.045    7.09           15,865,636
                               7.045    7.04     6.995         111,592,681
   853 MICROPORT        HKD TRADING SUSPENDED
  2096 SIMCERE PHARMA   HKD   10.39     9.275    9.565          33,933,527
                               9.265    9.265    8.90          316,481,052
  2822 CSOP A50 ETF     HKD   13.11    13.08    13.18            1,296,300
                              13.02    13.00    13.00           16,936,520
  4333 CISCO-T          HKD     N/A      -        -                      -
                                N/A   250.00      -                      -
  9638 FERRETTI         HKD   23.00    23.00      -                      -
                              23.00    20.00      -                      -
 55290 MS#HSI  RC2809L  HKD    0.050    0.058    0.058         211,875,720
                               0.050    0.050    0.035       3,897,030,000
                            SALES RECORDS FOR ALL STOCKS
 2096 SIMCERE PHARMA   [ 
                       D400-9.00 X4,000-9.30 4,000-9.55 13,000-9.56 1,000-9.565 14,000-9.55 
 2822 CSOP A50 ETF     [ 600-13.17 209,800-13.15 76,000-13.16 5,000-13.17 
                            SALES RECORDS OVER $500,000
 2822 CSOP A50 ETF     [ 209,800-13.15 ]
</pre></html>"""


def test_official_daily_quotations_are_read():
    from engine.data.hkex import parse_daily_quotations
    q = parse_daily_quotations(QUOTES)
    assert set(q) == {3, 853, 2096, 2822, 4333, 9638} and q[853] == {"n": "MICROPORT", "ccy": "HKD", "x": 1}                  # warrants: no row; a suspended share: no numbers
    assert q[2822] == {"n": "CSOP A50 ETF", "t": 16936520.0, "ccy": "HKD", "p": 13.11, "h": 13.18, "v": 1296300.0, "c": 13.02, "l": 13.0, "o": 13.17}
    assert q[2096]["o"] == 9.55 and q[2096]["c"] == 9.265 and q[2096]["v"] == 33933527       # odd lots and manual trades don't open the day
    assert q[9638]["c"] == 23.0 and q[9638]["v"] is None and q[4333]["c"] is None            # nominal price without a trade; no price at all


def test_hong_kong_prices_are_repaired_from_the_exchange_file():
    """Dec 18, 2026: the price source gave 2822.HK a bar at 11.1966 without volume (the exchange: 13.11), and no bar for Dec 21."""
    from datetime import date
    from engine.data.prices import repair_from_exchange
    days = pd.to_datetime(["2026-12-16", "2026-12-17", "2026-12-18", "2026-12-22"])
    df = pd.DataFrame({"open": [13.31, 13.41, 11.1966, 12.98], "high": [13.45, 13.47, 11.1966, 13.01], "low": [13.27, 13.40, 11.1966, 12.94],
                       "close": [13.41, 13.42, 11.1966, 12.98], "volume": [973961.0, 2858014.0, 0.0, 2340926.0], "dividend": [0.0, 0, 0, 0]}, index=days)
    df["adjclose"] = df["close"] * [0.99, 0.99, 0.99, 1.0]
    df.attrs["dividends_without_price"] = {"2026-12-21": 0.13}
    rows = {date(2026, 12, 17): {"c": 13.42, "h": 13.47, "l": 13.40, "v": 2858014.0, "o": 13.41},
            date(2026, 12, 18): {"c": 13.11, "h": 13.13, "l": 13.06, "v": 2335606.0, "o": 13.07},
            date(2026, 12, 21): {"c": 13.02, "h": 13.18, "l": 13.00, "v": 1296300.0, "o": 13.17},
            date(2026, 12, 22): {"c": 12.98, "h": 13.01, "l": 12.94, "v": 2337326.0, "o": 12.98}, date(2026, 12, 23): None}
    out, info = repair_from_exchange(df, rows)
    assert info == {"equal": 2, "corrected": 1, "added": 1, "unclear": 0}
    assert list(out["close"]) == [13.41, 13.42, 13.11, 13.02, 12.98] and list(out.index[-3:].day) == [18, 21, 22]
    assert out.loc["2026-12-18", ["open", "high", "low", "volume"]].tolist() == [13.07, 13.13, 13.06, 2335606.0]
    assert out.loc["2026-12-18", "adjclose"] == pytest.approx(13.11 * 0.99)                  # its dividend adjustment stays
    assert out.loc["2026-12-21", "adjclose"] == pytest.approx(13.02) and out.loc["2026-12-21", "dividend"] == 0.13      # the lost dividend is back
    assert df.loc["2026-12-18", "close"] == 11.1966                                          # the input is not changed
    # a day without a trade is left alone; a day with volume that differs by more than 2% means another scale (a split): no change
    same, info = repair_from_exchange(df, {date(2026, 12, 21): {"c": 13.02, "h": None, "l": None, "v": None}})
    assert same is df and info["added"] == 0
    split, info = repair_from_exchange(df, {**rows, date(2026, 12, 17): {"c": 26.84, "h": 27, "l": 26, "v": 1e6}})
    assert split is df and info["unclear"] == 1


def test_nightly_check_of_hong_kong_prices(monkeypatch):
    from datetime import date
    from engine.pipeline import collect as COL
    q = {date(2026, 12, 21): {2822: {"c": 13.02, "h": 13.18, "l": 13.0, "v": 1296300.0, "o": 13.17}}, date(2026, 12, 22): {2822: {"c": 12.98, "h": 13.0, "l": 12.9, "v": 5.0}}}
    asked = []
    monkeypatch.setattr(COL.hkex, "daily_quotations", lambda http, d: asked.append(d) or q.get(d))
    monkeypatch.setattr(COL.hkex, "saved_quotations", lambda: {})
    px = pd.DataFrame({c: [13.0, 12.98] for c in ("open", "high", "low", "close", "adjclose")} | {"volume": [1.0, 1.0], "dividend": [0.0, 0.0]},
                      index=pd.to_datetime(["2026-12-18", "2026-12-22"]))
    b = [{"meta": {"id": "HK:2822", "market": "HK", "hk_code": 2822}, "prices": px}, {"meta": {"id": "US:SPY", "market": "US"}, "prices": px}]
    out = COL.check_hk_prices(None, b, today=date(2026, 12, 22), days=5)
    assert out["days"] == ["2026-12-21", "2026-12-22"] and out["added"] == 1 and out["repaired"] == ["HK:2822"]
    assert all(d.weekday() < 5 for d in asked) and len(b[0]["prices"]) == 3 and b[1]["prices"] is px
    assert asked[0] == date(2026, 12, 22) and asked == sorted(asked, reverse=True)           # the newest day first
    # the page names where its closing price comes from: the price source, unless the exchange's file gave the last day
    assert "price_source" not in b[0]["meta"] and "price_source" not in b[1]["meta"]         # only an earlier day was added
    late = [{"meta": {"id": "HK:2822", "market": "HK", "hk_code": 2822}, "prices": px.iloc[:1]}]
    COL.check_hk_prices(None, late, today=date(2026, 12, 22), days=5)
    assert late[0]["prices"]["close"].iloc[-1] == 12.98 and late[0]["meta"]["price_source"] == "Hong Kong stock exchange (HKEX)"
    # a site that hangs costs a limited time: after the budget no further day is asked for
    asked.clear()
    assert COL.check_hk_prices(None, b, today=date(2026, 12, 22), days=5, budget=-1)["days"] == [] and not asked


def test_exchange_that_does_not_answer_is_left_alone_and_the_saved_days_are_used(monkeypatch):
    """HKEX refuses GitHub's computers for the daily file: after four days without an answer no more are asked for, and
    the official prices of Dec 18 and 21, 2026 kept with the code still repair the funds."""
    from datetime import date
    from engine.data import hkex
    from engine.pipeline import collect as COL
    saved = hkex.saved_quotations()
    assert set(saved) >= {date(2026, 12, 18), date(2026, 12, 21)}
    assert saved[date(2026, 12, 18)][2822] == {"c": 13.11, "h": 13.13, "l": 13.06, "v": 2335606, "o": 13.07}
    assert saved[date(2026, 12, 21)][2822] == {"c": 13.02, "h": 13.18, "l": 13, "v": 1296300, "o": 13.17}
    # (a fund's official close can lie outside the day's trades: it follows the last bid and ask prices; a day with odd
    # lots only has no high and low)
    assert all(len(t) > 150 and all(r["c"] > 0 and r["v"] > 0 and (r["h"] is None or 0 < r["l"] <= r["h"]) for r in t.values()) for t in saved.values())
    asked = []
    monkeypatch.setattr(COL.hkex, "daily_quotations", lambda http, d: asked.append(d))
    px = pd.DataFrame({c: [13.42, 11.1966, 12.98] for c in ("open", "high", "low", "close", "adjclose")} | {"volume": [5.0, 0.0, 5.0], "dividend": [0.0, 0.0, 0.0]},
                      index=pd.to_datetime(["2026-12-17", "2026-12-18", "2026-12-22"]))
    b = [{"meta": {"id": "HK:2822", "market": "HK", "hk_code": 2822}, "prices": px}]
    out = COL.check_hk_prices(None, b, today=date(2026, 12, 22))
    assert asked == [date(2026, 12, 22), date(2026, 12, 17), date(2026, 12, 16), date(2026, 12, 15)] and out["asked"] == 4
    assert out["corrected"] == 1 and out["added"] == 1 and list(b[0]["prices"]["close"]) == [13.42, 13.11, 13.02, 12.98]


def test_days_the_price_source_loses_are_kept_from_the_previous_download():
    from engine.data.prices import keep_known_days

    def frame(rows):
        df = pd.DataFrame([{"open": c, "high": c + .1, "low": c - .1, "close": c, "volume": v, "adjclose": c, "dividend": 0.0} for _, c, v in rows],
                          index=pd.to_datetime([d for d, _, _ in rows]))
        df.attrs["currency"] = "HKD"
        return df
    old = frame([("2026-12-17", 13.42, 9e5), ("2026-12-18", 13.11, 2e6), ("2026-12-21", 13.02, 1e6), ("2026-12-22", 12.98, 2e6)])
    # a day later: Dec 18 is a made-up bar without volume, Dec 21 is missing, Dec 22 is there with a slightly different close
    new = frame([("2026-12-17", 13.42, 9e5), ("2026-12-18", 11.1966, 0.0), ("2026-12-22", 12.99, 2e6), ("2026-12-23", 13.05, 1e6)])
    out, kept = keep_known_days(new, old)
    assert kept == 2 and list(out["close"]) == [13.42, 13.11, 13.02, 12.99, 13.05] and out.loc["2026-12-21", "high"] == pytest.approx(13.12)
    assert out.attrs["currency"] == "HKD" and len(new) == 4 and new.loc["2026-12-18", "close"] == 11.1966
    # a made-up bar in the previous copy (no volume) is never used; a share split between the two copies: nothing is kept
    assert keep_known_days(new.drop(pd.Timestamp("2026-12-18")), frame([("2026-12-18", 11.1966, 0.0), ("2026-12-22", 12.98, 2e6)]))[1] == 0
    half = frame([("2026-12-17", 6.71, 9e5), ("2026-12-22", 6.49, 2e6)])
    assert keep_known_days(half, old)[1] == 0 and keep_known_days(half, old)[0] is half
    assert keep_known_days(new, None)[1] == 0


# ------------------------------------------------------------------ trading days the price source loses
def days_frame(days, close=100.0):
    return pd.DataFrame([{"open": close + i, "high": close + i + 1, "low": close + i - 1, "close": close + i, "volume": 1e6, "adjclose": close + i, "dividend": 0.0}
                         for i, _ in enumerate(days)], index=pd.to_datetime(days))


def test_a_lost_trading_day_is_seen_and_holidays_are_not():
    from engine.data.prices import complete_to, holidays, lost_days
    assert "2026-12-25" in holidays()["US"] and "2026-12-25" in holidays()["HK"]
    full = days_frame(["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"])
    gap = full.drop(pd.Timestamp("2026-12-22"))
    assert lost_days(full.index, "US") == [] and complete_to(full.index, "NVDA") == date(2026, 12, 23)
    assert lost_days(gap.index, "US") == [date(2026, 12, 22)] and complete_to(gap.index, "NVDA") == date(2026, 12, 21)
    # Christmas and the weekend behind it are no gap; a day before the list of holidays begins (December 1, 2026) is never judged
    xmas = days_frame(["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28"])
    assert lost_days(xmas.index, "US") == [] and lost_days(xmas.index, "HK") == []
    assert lost_days(days_frame(["2026-11-20", "2026-11-25", "2026-11-30", "2026-12-01"]).index, "US") == []
    # a gap more than 4 trading days back doesn't ask for a new download every night; a currency has no trading days
    old = days_frame(["2026-12-14", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"])
    assert lost_days(old.index, "US") == [date(2026, 12, 15)] and complete_to(old.index, "NVDA") == date(2026, 12, 23)
    assert complete_to(gap.index, "HKDUSD=X") == date(2026, 12, 23)


def test_a_lost_us_day_is_kept_from_the_copy_before_and_asked_for_again(tmp_path, monkeypatch):
    """Dec 23, 2026, 21:30 UTC: Yahoo's US histories had Dec 23 but not Dec 22, which was back some hours later."""
    import os
    import time
    from engine import config
    from engine.data import prices as PX
    days = [d.date().isoformat() for d in pd.bdate_range("2026-12-01", "2026-12-23")]
    full = days_frame(days)
    answer = {"df": full.drop(pd.Timestamp("2026-12-22"))}
    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setattr(PX, "_parse_chart", lambda j, now=None: answer["df"].copy())
    asked = []

    class Web:
        def get_json(self, *a, **k):
            asked.append(1)
            return {"chart": {"result": [{"meta": {}}]}}
    now = datetime(2026, 12, 23, 21, 40, tzinfo=timezone.utc).timestamp()
    monkeypatch.setattr(time, "time", lambda: now)
    (tmp_path / "prices").mkdir()
    # with the copy of the evening before, the day stays
    f = tmp_path / "prices" / "NVDA.parquet"
    full.iloc[:-1].to_parquet(f)
    os.utime(f, (now - 86400, now - 86400))
    out = PX.price_history(Web(), "NVDA")
    assert len(asked) == 1 and list(out.index) == list(full.index) and out.loc["2026-12-22", "close"] == full.loc["2026-12-22", "close"]
    # without one the day is missing: the copy counts as complete only up to Dec 21, so it is asked for again an hour later, and is then whole
    f.unlink()
    assert pd.Timestamp("2026-12-22") not in PX.price_history(Web(), "NVDA").index and len(asked) == 2
    os.utime(f, (now, now))
    now += 1800
    PX.price_history(Web(), "NVDA")
    assert len(asked) == 2                                                        # within the hour it isn't asked for again
    now += 3 * 3600
    answer["df"] = full
    assert list(PX.price_history(Web(), "NVDA").index) == list(full.index) and len(asked) == 3
    os.utime(f, (now, now))
    now += 3 * 3600
    PX.price_history(Web(), "NVDA")
    assert len(asked) == 3                                                        # complete: nothing to ask


def test_days_that_many_names_lack_are_reported():
    from engine.pipeline.collect import price_gaps
    full = days_frame(["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"])
    gap, b = full.drop(pd.Timestamp("2026-12-22")), lambda m, p: {"meta": {"market": m}, "prices": p}
    assert price_gaps([b("US", gap)] * 9 + [b("US", full)] + [b("HK", full)] * 5) == {"US": {"2026-12-22": 9}}
    assert price_gaps([b("HK", gap)] + [b("HK", full)] * 30) == {}                 # one name alone: a halt in its trading


def test_the_list_of_lost_days_reaches_the_file_unchanged():
    """engine/run.py used one name for two things, so the list of lost trading days became a list of numbers in meta.json, and the live
    job, which reads it, stopped (December 24, 2026). The name is given once and handed on."""
    import ast
    from pathlib import Path
    tree = ast.parse((Path(__file__).resolve().parents[1] / "engine" / "run.py").read_text(encoding="utf8"))
    given = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "lost_days" and isinstance(n.ctx, ast.Store)]
    assert len(given) == 1
    handed = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "export"]
    assert len(handed) == 1 and any(isinstance(a, ast.Name) and a.id == "lost_days" for a in handed[0].args)


# ------------------------------------------------------------------ share splits that the source did not work into its older prices (December 28, 2026)
def _fund(jump_open, jump_close, before=300, after=100, start=100.0):
    n = before + after
    rng = np.random.default_rng(3)
    c = start * np.exp(np.cumsum(rng.normal(0, .005, n)))
    o = c * (1 + rng.normal(0, .001, n))
    c[before:] *= jump_close
    o[before:] *= jump_close
    o[before] = c[before - 1] * jump_open
    idx = pd.bdate_range("2025-05-01", periods=n)
    return pd.DataFrame({"open": o, "high": np.maximum(o, c), "low": np.minimum(o, c), "close": c, "adjclose": c, "volume": 1000.0, "dividend": 0.0}, index=idx)


def test_a_split_that_the_source_missed_is_worked_into_the_older_prices():
    from engine.data.prices import clean_prices, split_factor
    df = _fund(.2, .2)                                                                      # 3081: 105.55, then 21.12
    df.loc[df.index[10], "dividend"] = 5.0
    out, info = clean_prices(df, "etf")
    assert len(out) == len(df) and info["splits"] == [[str(df.index[300].date()), 0.2]] and not info["broken"] and info["history_cut"] is None
    assert np.abs(np.diff(np.log(out["close"]))).max() < .05 and out["close"].iloc[-1] == df["close"].iloc[-1] and out["close"].iloc[0] == pytest.approx(df["close"].iloc[0] / 5)
    assert out["volume"].iloc[0] == 5000 and out["volume"].iloc[-1] == 1000 and out["dividend"].iloc[10] == pytest.approx(1.0)
    assert split_factor(21.12 / 105.55) == .2 and split_factor(2.954 / .603) == 5 and split_factor(1.356 / .059) is None and split_factor(1.6) is None and split_factor(1 / 7.8) is None
    # leveraged fund, 23 times: 1 for 20 or 1 for 25? Not known, and too little history after it: the fund is left out; with a year of history the rest is kept
    assert clean_prices(_fund(23, 20), "li")[1]["broken"] and not clean_prices(_fund(23, 20), "li")[1]["splits"]
    out, info = clean_prices(_fund(23, 20, after=280), "li")
    assert len(out) == 280 and info["history_cut"] and not info["broken"]
    a, info = clean_prices(_fund(1, 1), "etf")                                              # nothing to repair
    assert len(a) == 400 and not info["splits"] and not info["broken"] and info["history_cut"] is None


def test_the_first_quote_of_a_code_that_belonged_to_another_company():
    from engine.data.prices import clean_prices
    df = _fund(1, 1)
    first = df.iloc[:1].copy()
    first.index = [pd.Timestamp("2025-02-01")]
    first[["open", "high", "low", "close", "adjclose"]], first["volume"] = 2.49, 0.0        # 0300: 2.49 in July 2024, 93.30 in October
    out, info = clean_prices(pd.concat([first, df]), "stock")
    assert len(out) == len(df) and info["history_cut"] == "2025-05-01"
    assert len(clean_prices(df, "stock")[0]) == len(df)
    jump = _fund(4, 4)                                                                      # a company's own large move stays (1396 in May 2024)
    assert len(clean_prices(jump, "stock")[0]) == len(jump) and not clean_prices(jump, "stock")[1]["splits"]


# ---------------------------------------------------------------------- a rights issue, a gift of shares: the older prices on the new scale
CRL = [27.66, 27.64, 26.96, 26.62, 26.42, 26.2, 26.18, 26.58, 26.88, 26.88, 26.78, 26.86, 26.76, 26.54]       # China Resources Land, 14 trading days to Dec 31, 2026


def crl(corrected=6, factor=.97554):
    """as the price source shows them: the last `corrected` days before December 30 are corrected for the rights issue"""
    days = pd.to_datetime(["2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31"])
    f = np.array([factor if 12 - corrected <= k < 12 else 1.0 for k in range(14)])
    c = np.array(CRL) * f
    return pd.DataFrame({"open": c, "high": c + .1 * f, "low": c - .1 * f, "close": c, "volume": 1e6 / f, "adjclose": c, "dividend": 0.0}, index=days)


def test_older_prices_are_brought_to_the_scale_after_a_rights_issue():
    from datetime import date
    from engine.data.prices import mend_older_days, on_new_scale, source_changes
    day, right = date(2026, 12, 30), np.array(CRL[:12]) * .97554
    for corrected in (6, 0):                                           # six days corrected by the source, or none (on the day itself)
        px = crl(corrected)
        out, notes = mend_older_days(px, [(day, 26.203 / 26.86)], {"2026-12-30"})
        assert notes[0][0] == "2026-12-30" and notes[0][2] == "scaled" and notes[0][1] == pytest.approx(.97554, abs=2e-5)
        assert out["close"].iloc[:12].to_numpy() == pytest.approx(right, rel=2e-5) and list(out["close"].iloc[12:]) == CRL[12:]
        assert (out["close"] * out["volume"]).iloc[0] == pytest.approx(27.66e6)                                      # as much money changed hands as before
        assert px["close"].iloc[0] == 27.66                                                                          # the input is not changed
    whole, notes = mend_older_days(crl(12), [(day, 26.203 / 26.86)], {"2026-12-30"})
    assert notes == [["2026-12-30", .97554, "done"]] and whole["close"].iloc[0] == pytest.approx(right[0])            # all corrected already: nothing to do
    # nothing announced and a small step: a dividend that the source has missed. One that it has: nothing
    paid, notes = mend_older_days(crl(0), [(day, 26.203 / 26.86)])
    assert notes[0][2] == "dividend" and paid["dividend"].iloc[12] == pytest.approx(.657) and paid["close"].iloc[0] == 27.66 and paid["adjclose"].iloc[0] == pytest.approx(27.66 * .97554, rel=1e-4)
    known = crl(0)
    known.loc["2026-12-30", "dividend"] = .657
    same, notes = mend_older_days(known, [(day, 26.203 / 26.86)])
    assert same is known and notes == []
    # without the exchange's file: from the source's own corrected prices
    assert [(d, round(f, 4)) for d, f in source_changes(crl(6))] == [(day, .9755)] and source_changes(crl(0)) == [] and source_changes(crl(12)) == []
    # the exchange's own prices of the days before are compared on the same scale
    rows = on_new_scale({date(2026, 12, 29): {"c": 26.86, "h": 27.1, "l": 26.68, "o": 26.88, "v": 100.0}, day: {"c": 26.76, "v": 5.0}}, [["2026-12-30", .97554, "scaled"]])
    assert rows[date(2026, 12, 29)]["c"] == pytest.approx(26.203, abs=1e-3) and rows[date(2026, 12, 29)]["v"] == pytest.approx(102.5, abs=.1) and rows[day]["c"] == 26.76


def test_the_exchange_says_by_how_much_a_share_is_worth_less(monkeypatch, tmp_path):
    """The file of each day prints the previous close, already lowered: by a dividend, a rights issue, a gift. Kept days fill in what was before the archive."""
    import gzip
    from datetime import date
    from engine import config
    from engine.data import hkex
    from engine.pipeline import collect as COL
    q = lambda c, p: {"c": c, "p": p}      # noqa: E731
    days = {date(2026, 12, 28): {1109: q(26.78, 26.88)}, date(2026, 12, 29): {1109: q(26.86, 26.78)}, date(2026, 12, 30): {1109: q(26.76, 26.203), 5: q(1, 2)}}
    assert hkex.price_changes(days, frozenset()) == {1109: [(date(2026, 12, 30), 26.203 / 26.86)]}
    assert hkex.price_changes({d: v for d, v in days.items() if d.day != 29}, frozenset()) == {}                       # a day is missing: nothing is said
    assert hkex.price_changes({d: v for d, v in days.items() if d.day != 29}, frozenset({"2026-12-29"}))[1109][0][0].day == 30       # unless it was a holiday
    saved = hkex.saved_changes()
    assert round(saved[123][0][1], 5) == .97284 and [round(f, 5) for _, f in saved[41]] == [.99773, .99777]
    # the whole step of the nightly update: archive, announced terms, repair
    (tmp_path / "hk_market").mkdir()
    lines = ["date,code,name,currency,prev,open,high,low,close,volume,turnover,suspended"] + [f"{d},1109,,HKD,{r[1109]['p']},,,,{r[1109]['c']},1000000,," for d, r in days.items()]
    (tmp_path / "hk_market" / "2026-12.csv.gz").write_bytes(gzip.compress("\n".join(lines).encode()))
    monkeypatch.setattr(config, "STORE", tmp_path)
    monkeypatch.setattr(COL.hkex, "daily_quotations", lambda http, d: None)
    rights = {"HK:1109": [{"k": "rights", "x": "2026-12-30", "n": 15, "per": 100, "p": 21.82}]}
    for corrected, with_file in ((6, True), (0, True), (6, False), (0, False)):
        if not with_file:                                              # on the evening of the day itself: the terms alone
            (tmp_path / "hk_market" / "2026-12.csv.gz").unlink(missing_ok=True)
        b = [{"meta": {"id": "HK:1109", "market": "HK", "hk_code": 1109}, "prices": crl(corrected)}]
        out = COL.check_hk_prices(None, b, today=date(2026, 12, 31), announced=rights)
        assert out["scaled"]["HK:1109"][0][::2] == ["2026-12-30", "scaled"] and b[0]["prices"]["close"].iloc[0] == pytest.approx(27.66 * .97554, rel=3e-5), (corrected, with_file)
    b = [{"meta": {"id": "HK:1109", "market": "HK", "hk_code": 1109}, "prices": crl(0)}]
    assert COL.check_hk_prices(None, b, today=date(2026, 12, 31))["scaled"] == {} and "price_changes" not in b[0]["meta"]       # nothing known: nothing is changed
