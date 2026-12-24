"""Price data for the website's charts (written nightly, read by site/chart.js; no AI involved).

For every security, data/prices/<id>.json holds:
  d  daily bars for the last 5 years       t = days since 1970-01-01, o/h/l/c prices, v volume (null: not known, never 0)
                                           (5 years so the stock page's "When to sell" tool can replay real days,
                                           including 2022's fall; the chart itself shows 5Y and MAX as weekly bars)
  w  weekly bars for all earlier history    (each week dated by its last trading day)
  div   dividends: [day, amount]            results: past results-announcement days
  close_only  days of d (if any) of which only the close is known: the source sent no volume and open = high = low = close
and data/intraday/<id>.json the last five trading days of 5-minute bars (t = exchange-local seconds), fetched from
Yahoo Finance's public chart endpoint like the daily history. Prices are split-adjusted as Yahoo reports them
(not dividend-adjusted, as on most charting platforms). Arrays are compact so a stock page loads them quickly.
"""
from __future__ import annotations

import bisect
import json
import logging
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from ..data.http import Http
from ..data.prices import CHART, cache_max_age

log = logging.getLogger(__name__)
DAILY_YEARS = 5
EPOCH = pd.Timestamp("1970-01-01")


def _sig(x, digits: int = 6):
    """A price rounded to 6 significant digits (enough for any tick size), None if missing."""
    if x is None or not np.isfinite(x):
        return None
    if x == 0:
        return 0.0
    return float(f"{float(x):.{digits}g}")


def _day(ts) -> int:
    return int((pd.Timestamp(ts).normalize() - EPOCH).days)


def _bars(df: pd.DataFrame) -> dict:
    return {"t": [_day(t) for t in df.index], "o": [_sig(v) for v in df["open"]], "h": [_sig(v) for v in df["high"]],
            "l": [_sig(v) for v in df["low"]], "c": [_sig(v) for v in df["close"]],
            "v": [int(v) if np.isfinite(v) else None for v in df["volume"]]}


def clean_ohlc(px: pd.DataFrame) -> pd.DataFrame:
    """Rows with a close; a missing open/high/low takes the close, and high/low always contain open and close. A volume of 0 with a
    high above the low isn't known (an index on its last day): there were trades. In a series without any volume none is known."""
    df = px[["open", "high", "low", "close", "volume"]].copy() if "volume" in px else px[["open", "high", "low", "close"]].assign(volume=np.nan)
    df["volume"] = df["volume"].where(((df["volume"] > 0) | ~(df["high"] > df["low"])) & (df["volume"] > 0).any())
    df = df[df["close"].notna() & (df["close"] > 0)]
    for k in ("open", "high", "low"):
        df[k] = df[k].where(df[k].notna() & (df[k] > 0), df["close"])
    df["high"] = df[["open", "high", "low", "close"]].max(axis=1)
    df["low"] = df[["open", "high", "low", "close"]].min(axis=1)
    return df.sort_index()


def weekly(df: pd.DataFrame) -> pd.DataFrame:
    """Weekly bars: first open, highest high, lowest low, last close, total volume of the days with a known one; dated by the week's
    last trading day."""
    if df.empty:
        return df
    g = df.groupby(df.index.to_period("W-FRI"))
    out = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                        "close": g["close"].last(), "volume": g["volume"].sum(min_count=1)})
    out.index = pd.DatetimeIndex(g.apply(lambda x: x.index.max()).values)
    return out


def daily_payload(px: pd.DataFrame, events: dict | None = None, currency: str | None = None,
                  years_daily: int = DAILY_YEARS) -> dict:
    df = clean_ohlc(px)
    if df.empty:
        return {}
    # the daily part starts on the first trading day of a week, so the weekly part below never splits a week
    first_week = (df.index.max() - pd.DateOffset(years=years_daily)).to_period("W-FRI")
    wk = df.index.to_period("W-FRI")
    recent, older = df[wk > first_week], df[wk <= first_week]
    out = {"currency": currency, "d": _bars(recent), "w": _bars(weekly(older)) if len(older) else None}
    bare = recent["volume"].isna() & (recent[["open", "high", "low"]].eq(recent["close"], axis=0)).all(axis=1)
    if bare.any() and not bare.all():
        out["close_only"] = [_day(t) for t in recent.index[bare]]
    if "dividend" in px:
        dv = px["dividend"].fillna(0.0)
        out["div"] = [[_day(t), _sig(v)] for t, v in dv[dv > 0].items()]
    res = [d for d in ((events or {}).get("results_dates") or []) if d]
    out["results"] = sorted({_day(d) for d in res if pd.notna(pd.to_datetime(d, errors="coerce"))})
    return out


def _trading_periods(meta: dict) -> list[tuple[int, int, int]]:
    """(start, end, UTC offset) of each trading day in Yahoo's answer. The offset is per day, so bars from before a
    daylight-saving change keep their own clock time (meta.gmtoffset is only today's offset)."""
    tp = meta.get("tradingPeriods")
    if isinstance(tp, dict):
        tp = tp.get("regular")
    out = []

    def walk(x):
        if isinstance(x, dict):
            if all(isinstance(x.get(k), (int, float)) for k in ("start", "end", "gmtoffset")):
                out.append((int(x["start"]), int(x["end"]), int(x["gmtoffset"])))
        elif isinstance(x, list):
            for y in x:
                walk(y)
    walk(tp)
    return sorted(out)


def parse_intraday(j: dict) -> dict | None:
    """5-minute bars from Yahoo's chart answer; times shifted to the exchange's local clock (so a chart shows the
    exchange's own trading hours). range_prev_close is the close before the first day fetched (Yahoo's
    chartPreviousClose); the website takes the previous session's official close from the daily bars."""
    try:
        res = j["chart"]["result"][0]
    except (KeyError, TypeError, IndexError):
        return None
    ts = res.get("timestamp") or []
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    if not ts or not q:
        return None
    meta = res.get("meta") or {}
    off = int(meta.get("gmtoffset") or 0)
    periods = _trading_periods(meta)
    starts = [p[0] for p in periods]

    def offset(t: int) -> int:                      # the offset of the trading day the bar belongs to
        k = bisect.bisect_right(starts, t) - 1
        return periods[k][2] if k >= 0 else off
    rows = []
    for i, t in enumerate(ts):
        o, h, lo, c, v = (q.get(k, [None] * len(ts))[i] for k in ("open", "high", "low", "close", "volume"))
        if c is None or not math.isfinite(c) or c <= 0:
            continue
        o = o if o is not None and math.isfinite(o) and o > 0 else c
        h = max(x for x in (h, o, c) if x is not None and math.isfinite(x))
        lo = min(x for x in (lo, o, c) if x is not None and math.isfinite(x) and x > 0)
        rows.append((int(t) + offset(int(t)), _sig(o), _sig(h), _sig(lo), _sig(c), int(v) if v is not None and math.isfinite(v) else None))
    if len(rows) < 10:
        return None
    t, o, h, lo, c, v = (list(x) for x in zip(*rows))
    return {"t": t, "o": o, "h": h, "l": lo, "c": c, "v": v, "interval": "5m", "tz": meta.get("exchangeTimezoneName"),
            "range_prev_close": _sig(meta.get("chartPreviousClose"))}


def realized_variance(d: dict) -> list[dict]:
    """Daily realized variance from 5-minute bars (Andersen, Bollerslev, Diebold & Labys 2003): for each trading day,
    the sum of squared 5-minute log returns (the first one from that day's open), plus the squared overnight return
    from the previous day's last bar kept apart. Archived nightly so a HAR-RV volatility model (Corsi 2009) can be
    fitted and tested once months of history exist."""
    t, o, c = d.get("t") or [], d.get("o") or [], d.get("c") or []
    out, prev_close, cur, rv, n, first_open, last = [], None, None, 0.0, 0, None, None
    for ti, oi, ci in zip(t, o, c):
        day = int(ti // 86400)
        if day != cur:
            if cur is not None and n >= 10:
                out.append({"day": cur, "rv": rv, "bars": n, "overnight_sq": on_sq})
            on_sq = math.log(oi / prev_close) ** 2 if prev_close else None
            cur, rv, n, first_open = day, math.log(ci / oi) ** 2, 1, oi
        else:
            rv += math.log(ci / last) ** 2
            n += 1
        last = prev_close = ci
    if cur is not None and n >= 10:
        out.append({"day": cur, "rv": rv, "bars": n, "overnight_sq": on_sq})
    return out


def fetch_intraday(http: Http, symbol: str) -> dict | None:
    # a cached copy only if it was fetched after the market's latest final close (runs follow each close)
    j = http.get_json(CHART.format(symbol=symbol), {"interval": "5m", "range": "5d", "includePrePost": "false"},
                      max_age=cache_max_age(symbol))
    return parse_intraday(j) if j else None


def fetch_ahead(symbols: list, until: float) -> subprocess.Popen | None:
    """Download the intraday bars in a process of its own while the models are worked out: the same requests at the same pace, put
    into the download cache, where write_chart_data finds them. Whatever is missing then is asked for as before."""
    todo = ["^GSPC", "^HSI"] + [s for s in symbols if s]
    try:
        p = subprocess.Popen([sys.executable, "-m", "engine.pipeline.charts"], stdin=subprocess.PIPE, text=True, cwd=Path(config.__file__).parent.parent)
        p.stdin.write(json.dumps({"symbols": todo, "until": until}))
        p.stdin.close()
        return p
    except OSError as exc:
        log.warning("intraday bars not fetched ahead: %s", exc)
        return None


def _ahead(job: dict, http: Http) -> int:
    n = 0
    for s in job["symbols"]:
        if time.time() > job["until"] or http.open_circuit:      # out of time, or the source has had enough
            break
        try:
            n += fetch_intraday(http, s) is not None
        except Exception as exc:  # noqa: BLE001 - one bad answer must not stop the others
            log.debug("intraday %s failed: %s", s, exc)
    return n


def _dump(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False))


def write_chart_data(bundles: list[dict], results: list[dict], out: Path, http: Http, deadline: float,
                     indexes: dict[str, pd.DataFrame] | None = None, ahead: subprocess.Popen | None = None) -> dict:
    """Daily files for every analyzed security (from the prices already downloaded tonight), then intraday files for
    as many as the time left allows (each one request to Yahoo, paced politely by Http)."""
    by_id = {b["meta"]["id"]: b for b in bundles}
    stats = {"daily": 0, "intraday": 0, "intraday_failed": 0, "intraday_skipped": 0}
    for r in results:
        b = by_id.get(r["id"])
        if b is None or b.get("prices") is None:
            continue
        p = daily_payload(b["prices"], b.get("events"), r.get("currency"))
        if p:
            _dump(p, out / "prices" / (r["id"].replace(":", "_") + ".json"))
            stats["daily"] += 1
    for name, df in (indexes or {}).items():
        if df is not None and len(df):
            _dump(daily_payload(df, None, None), out / "prices" / f"{name}.json")
    symbols = [(name, sym) for name, sym in (("_GSPC", "^GSPC"), ("_HSI", "^HSI"))] + \
              [(r["id"].replace(":", "_"), (by_id.get(r["id"]) or {}).get("meta", {}).get("yahoo")) for r in results]
    rv_rows = []
    if ahead is not None:                           # two at a time would be twice the pace the source is asked at
        try:
            ahead.wait(timeout=max(1.0, deadline - time.time()))
        except subprocess.TimeoutExpired:
            ahead.kill()
    for name, sym in symbols:
        if not sym:
            continue
        if time.time() > deadline:
            stats["intraday_skipped"] += 1
            continue
        try:
            d = fetch_intraday(http, sym)
        except Exception as exc:  # noqa: BLE001 - one bad answer must not stop the run
            log.debug("intraday %s failed: %s", sym, exc)
            d = None
        if d:
            _dump(d, out / "intraday" / f"{name}.json")
            stats["intraday"] += 1
            try:   # one odd series must not stop the chart files of the securities after it
                rv_rows += [{"id": name, **row} for row in realized_variance(d)]
            except (ValueError, TypeError, ZeroDivisionError) as exc:
                log.debug("realized variance %s skipped: %s", name, exc)
        else:
            stats["intraday_failed"] += 1
    if rv_rows:
        try:   # archived on the data branch: the 5-minute bars themselves are only kept for 5 days
            p = Path(config.STORE) / "realized_vol" / f"{time.strftime('%Y-%m-%d', time.gmtime())}.csv.gz"
            p.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(rv_rows).to_csv(p, index=False, compression="gzip")
            stats["realized_vol_rows"] = len(rv_rows)
        except OSError as exc:
            log.warning("realized volatility archive not written: %s", exc)
    log.info("chart data: %s", stats)
    return stats


if __name__ == "__main__":                          # started by fetch_ahead
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    t = time.time()
    done = _ahead(json.load(sys.stdin), Http())
    log.info("intraday bars of %d securities fetched ahead in %.0fs", done, time.time() - t)
