"""Daily prices, dividends and splits from Yahoo Finance's public chart endpoint (no key, no token)."""
from __future__ import annotations

import logging
import re
import time
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from .. import config
from .http import Http

log = logging.getLogger(__name__)
CHART = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"
CLOSE_TIME = {"America/New_York": (16, 0), "Asia/Hong_Kong": (16, 10)}  # local regular-session close
# When a day's closing prices are final on Yahoo's free data, in the exchange's local time: Hong Kong after the
# 16:00-16:10 closing auction plus the 15-minute delay of free data, the US a little after the 16:00 close.
FINAL_CLOSE = {"HK": ("Asia/Hong_Kong", 16, 30), "US": ("America/New_York", 16, 20)}
EARLIER = {"HK": 4, "US": 3}            # hours earlier on a half day (Hong Kong closes at 12:00, New York at 13:00)
HK_INDEXES = {"^HSI", "^VHSI", "^HSCE", "^HSTECH"}


SOURCE = "Yahoo Finance"                # where every daily price comes from (price_history); what the exchange's own file replaces is noted by check_hk_prices


def symbol_market(symbol: str) -> str | None:
    """HK or US for a Yahoo symbol; None for a currency (traded around the clock)."""
    s = str(symbol or "").upper()
    if s.endswith("=X"):
        return None
    return "HK" if s.endswith(".HK") or s in HK_INDEXES else "US"


def last_final_close(market: str, now: float | None = None) -> float:
    """UTC seconds of the latest weekday moment, at or before `now`, at which the market's closing prices are final
    (FINAL_CLOSE; half days end EARLIER). Holidays are not looked up: on one they only cost one extra download."""
    zone, h, m = FINAL_CLOSE[market]
    tz = ZoneInfo(zone)
    local = datetime.fromtimestamp(time.time() if now is None else now, tz)
    day = local.date()
    for _ in range(8):
        cand = datetime(day.year, day.month, day.day, h - (EARLIER[market] if is_half(day, market) else 0), m, tzinfo=tz)
        if cand <= local and cand.weekday() < 5:
            break
        day -= timedelta(days=1)
    return cand.timestamp()


def expected_last_day(symbol: str, now: float | None = None):
    """The exchange-local date of the market's latest final close (None for a currency)."""
    m = symbol_market(symbol)
    if m is None:
        return None
    return datetime.fromtimestamp(last_final_close(m, now), ZoneInfo(FINAL_CLOSE[m][0])).date()


CALENDAR_FROM = date(2026, 12, 1)       # from here on the site's list of holidays (site/calendar.js) is complete


@lru_cache(maxsize=2)
def _calendar(name: str) -> dict[str, frozenset[str]]:
    try:
        text = (config.SITE_SRC / "calendar.js").read_text(encoding="utf-8")
    except OSError:
        return {}
    block = re.search(rf"const {name} = \{{(.*?)\}};", text, re.S)
    return {m: frozenset(re.findall(r"\d{4}-\d\d-\d\d", days)) for m, days in re.findall(r"(HK|US): days\((.*?)\)", block[1] if block else "", re.S)}


def holidays() -> dict[str, frozenset[str]]:
    """The days without trading of both exchanges, from the site's own list. Empty when it can't be read: then no day is
    ever called missing."""
    return _calendar("HOLIDAYS")


def half_days(market: str | None) -> list[date]:
    """The days on which the market closes early (site/calendar.js: those of the charts' five years, and all to come)."""
    return sorted(date.fromisoformat(d) for d in _calendar("HALF").get(market or "", ()))


def is_half(day: date, market: str | None) -> bool:
    return day.isoformat() in _calendar("HALF").get(market or "", ())


def lost_days(index, market: str | None, back: int = 10) -> list[date]:
    """The trading days that a price history lacks, among the `back` trading days before its last day, oldest first."""
    shut = holidays().get(market or "")
    if not shut or not len(index):
        return []
    last = index[-1].date()
    have, out, seen, d = {x.date() for x in index[-3 * back:]}, [], 0, last - timedelta(days=1)
    first = max(index[0].date(), CALENDAR_FROM)
    while seen < back and d >= first:
        if d.weekday() < 5 and d.isoformat() not in shut:
            seen += 1
            if d not in have:
                out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def complete_to(index, symbol: str):
    """The last day up to which a price history is complete: its last day, or the day before a gap in the 4 trading days
    before that. Yahoo sometimes loses the day before the last one for some hours after a close (Dec 23, 2026, 21:30 UTC:
    Dec 22 was missing in 583 of 584 US histories and back by 03:00 UTC), so such a copy is asked for again next run."""
    if not len(index):
        return None
    gap = lost_days(index, symbol_market(symbol), 4)
    return gap[0] - timedelta(days=1) if gap else index[-1].date()


def is_current(fetched_at: float | None, symbol: str, now: float | None = None, last_day=None) -> bool:
    """True when a download made at `fetched_at` already includes the latest final close of the symbol's market (for
    a currency: of both markets). The website is rebuilt after each market's close, so a cache that is merely a few
    hours old can miss a whole trading day: freshness is measured from the close, not by age. With `last_day` (the
    copy's last date, or the day before a gap: complete_to), a copy that still lacks the latest trading day is not current either, unless it was fetched
    in the last hour (Yahoo can be late with a day; an exchange holiday has none): it is asked for again next run."""
    if not fetched_at:
        return False
    now = time.time() if now is None else now
    m = symbol_market(symbol)
    marks = [last_final_close(m, now)] if m else [last_final_close("HK", now), last_final_close("US", now)]
    if not (fetched_at >= max(marks) and now - fetched_at < 7 * 86400):
        return False
    exp = expected_last_day(symbol, now)
    if last_day is not None and exp is not None and last_day < exp and now - fetched_at > 3600:
        return False
    return True


def cache_max_age(symbol: str, now: float | None = None) -> float:
    """A max_age (seconds) for Http.get that accepts only responses fetched after the market's latest final close."""
    now = time.time() if now is None else now
    m = symbol_market(symbol)
    marks = [last_final_close(m, now)] if m else [last_final_close("HK", now), last_final_close("US", now)]
    return max(60.0, now - max(marks))


def _parse_chart(j: dict, now: float | None = None) -> pd.DataFrame | None:
    try:
        res = j["chart"]["result"][0]
    except (KeyError, TypeError, IndexError):
        return None
    df = _chart_frame(res)
    if df is None:
        return None
    # While the exchange is still trading, the last bar is a partial day: drop it so every model uses
    # official closes only (e.g. a 19:00 UTC run uses the previous US close and today's HK close).
    meta = res.get("meta", {})
    reg = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
    now = time.time() if now is None else now
    partial = False
    if reg.get("start") and reg.get("end"):
        offset = meta.get("gmtoffset", 0) or 0
        session_day = pd.Timestamp(reg["start"] + offset, unit="s").normalize()
        partial = reg["start"] <= now < reg["end"] and len(df) > 0 and df.index[-1] >= session_day
    elif meta.get("exchangeTimezoneName") in CLOSE_TIME and len(df):
        # fallback: compare with the exchange's local closing time
        from zoneinfo import ZoneInfo

        local = pd.Timestamp(now, unit="s", tz="UTC").tz_convert(ZoneInfo(meta["exchangeTimezoneName"]))
        h, m = CLOSE_TIME[meta["exchangeTimezoneName"]]
        mk = "HK" if meta["exchangeTimezoneName"] == "Asia/Hong_Kong" else "US"
        h -= EARLIER[mk] if is_half(local.date(), mk) else 0
        partial = df.index[-1] >= local.normalize().tz_localize(None) and (local.hour, local.minute) < (h, m)
    if partial:
        ccy = df.attrs.get("currency")
        df = df.iloc[:-1].copy()
        df.attrs["currency"] = ccy
    return df


def _chart_frame(res: dict) -> pd.DataFrame | None:
    ts = res.get("timestamp")
    if not ts:
        return None
    offset = res.get("meta", {}).get("gmtoffset", 0) or 0
    dates = pd.to_datetime(np.asarray(ts) + offset, unit="s").normalize()
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({k: q.get(k) for k in ["open", "high", "low", "close", "volume"]}, index=dates)
    adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose")
    df["adjclose"] = adj if adj is not None else df["close"]
    df = df.astype(float)
    df["dividend"] = 0.0
    for ev in (res.get("events", {}).get("dividends") or {}).values():
        d = pd.Timestamp(ev["date"] + offset, unit="s").normalize()
        if d in df.index:
            df.loc[d, "dividend"] += float(ev["amount"])
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df[df["close"].notna() & (df["close"] > 0)]
    df.attrs["currency"] = res.get("meta", {}).get("currency")
    # a dividend whose day has no price yet: kept aside for repair_from_exchange, which can add the missing day
    lost: dict[str, float] = {}
    for ev in (res.get("events", {}).get("dividends") or {}).values():
        d = pd.Timestamp(ev["date"] + offset, unit="s").normalize()
        if len(df) and d > df.index[-1] - pd.Timedelta(days=30) and d not in df.index:
            lost[d.date().isoformat()] = lost.get(d.date().isoformat(), 0.0) + float(ev["amount"])
    if lost:
        df.attrs["dividends_without_price"] = lost
    return df


def _pos(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) and x > 0 else None


def trading_days(a, b, market: str) -> int:
    """The trading days after day a, up to and with day b (weekends and the market's holidays don't count)."""
    return int(np.busday_count(a + pd.Timedelta(days=1), b + pd.Timedelta(days=1), holidays=sorted(holidays().get(market, frozenset()))))


def close_before(df: pd.DataFrame, market: str) -> float | None:
    """The official close of the trading day before the last one; None when that very day is missing in the data."""
    if len(df) < 2:
        return None
    day = df.index[-1] - pd.Timedelta(days=1)
    while day.weekday() >= 5 or str(day.date()) in holidays().get(market, frozenset()):
        day -= pd.Timedelta(days=1)
    return float(df["close"].iloc[-2]) if df.index[-2].date() == day.date() and df["close"].iloc[-2] > 0 else None


def fill_closed_day(df: pd.DataFrame | None, res: dict, http: Http | None, symbol: str, now: float | None = None):
    """Yahoo fills a Hong Kong share's daily bar hours after the close: until then the day's row has no prices (seen
    on Dec 14, 2026 at 18:30 UTC, ten hours after the close), while the quote in the answer's meta already has the
    closing price and time. When that day has closed (its final close is the market's latest), build its bar from
    the quote (close, day high and low, volume) and the day's 5-minute bars (open; the same request the charts make,
    so it is downloaded only once)."""
    m = symbol_market(symbol)
    if m is None or df is None or not len(df) or http is None:
        return df
    meta = res.get("meta") or {}
    price, t = _pos(meta.get("regularMarketPrice")), meta.get("regularMarketTime")
    if price is None or not t:
        return df
    now = time.time() if now is None else now
    zone = ZoneInfo(FINAL_CLOSE[m][0])
    day = expected_last_day(symbol, now)
    if datetime.fromtimestamp(int(t), zone).date() != day or df.index[-1].date() >= day:
        return df
    j = http.get_json(CHART.format(symbol=symbol), {"interval": "5m", "range": "5d", "includePrePost": "false"},
                      max_age=cache_max_age(symbol, now))
    o = hi = lo = None
    vol = 0.0
    try:
        r = j["chart"]["result"][0]
        off = (r.get("meta") or {}).get("gmtoffset", 0) or 0
        q = r["indicators"]["quote"][0]
        for i, ts in enumerate(r.get("timestamp") or []):
            if ts is None or datetime.fromtimestamp(int(ts) + off, timezone.utc).date() != day:
                continue
            bo, bh, bl = _pos(q["open"][i]), _pos(q["high"][i]), _pos(q["low"][i])
            if bo is None:
                continue
            o = bo if o is None else o
            hi = bh if hi is None or (bh and bh > hi) else hi
            lo = bl if lo is None or (bl and bl < lo) else lo
            vol += np.nan if q["volume"][i] is None else float(q["volume"][i])
    except (KeyError, IndexError, TypeError):
        return df
    if o is None:
        return df          # no 5-minute bars for the day either: the next run asks again
    hi = max(x for x in (hi, _pos(meta.get("regularMarketDayHigh")), price, o) if x)
    lo = min(x for x in (lo, _pos(meta.get("regularMarketDayLow")), price, o) if x)
    div = 0.0
    for ev in ((res.get("events") or {}).get("dividends") or {}).values():
        if datetime.fromtimestamp(int(ev["date"]) + (meta.get("gmtoffset", 0) or 0), timezone.utc).date() == day:
            div += float(ev["amount"])
    # there were trades (5-minute bars), so 0 or nothing for the day only means that the source doesn't have their volume
    row = pd.DataFrame({"open": [o], "high": [hi], "low": [lo], "close": [price], "volume": [_pos(meta.get("regularMarketVolume")) or _pos(vol) or np.nan],
                        "adjclose": [price], "dividend": [div]}, index=[pd.Timestamp(day)])
    out = pd.concat([df, row[df.columns]]) if set(df.columns) <= set(row.columns) else pd.concat([df, row])
    out.attrs.update(df.attrs)
    out.attrs["filled_last_day"] = str(day)
    return out


def price_history(http: Http, symbol: str, max_age_hours: float | None = None) -> pd.DataFrame | None:
    """Full daily history (open/high/low/close/adjclose/volume/dividend), cached as parquet. The cached copy is used
    only while it includes the market's latest final close (is_current), or, if max_age_hours is given, while it is
    younger than that."""
    folder = Path(config.CACHE) / "prices"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (symbol.replace("^", "_").replace("=", "_") + ".parquet")
    if path.exists():
        cached = pd.read_parquet(path)
        t = path.stat().st_mtime
        ok = (time.time() - t < max_age_hours * 3600) if max_age_hours is not None else \
            is_current(t, symbol, last_day=complete_to(cached.index, symbol))
        if ok:
            cached.attrs["stale_days"] = 0
            return cached
    # explicit period (range=max silently returns monthly bars)
    end = int(time.time() // 86400 + 1) * 86400
    j = http.get_json(CHART.format(symbol=symbol), {"period1": "0", "period2": str(end), "interval": "1d",
                                                    "events": "div,split"}, cache=False)
    df = _parse_chart(j) if j else None
    if df is not None and len(df) >= 5:
        try:
            df = fill_closed_day(df, j["chart"]["result"][0], http, symbol)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            log.warning("could not fill the last day of %s: %s", symbol, exc)
    if df is None or len(df) < 5:
        if path.exists():  # keep the previous copy; mark how old it is
            old = pd.read_parquet(path)
            old.attrs["stale_days"] = int((time.time() - path.stat().st_mtime) // 86400)
            return old
        return None
    currency = df.attrs.get("currency")
    if path.exists() and symbol_market(symbol):
        try:
            df, kept = keep_known_days(df, pd.read_parquet(path))
            if kept:
                log.info("%s: %d day(s) the price source has lost are kept from the previous download", symbol, kept)
        except Exception as exc:  # noqa: BLE001  (the new download as it is)
            log.warning("%s: previous download not compared: %s", symbol, exc)
    df.to_parquet(path)
    df.attrs["currency"] = currency
    df.attrs["stale_days"] = 0
    return df


def keep_known_days(new: pd.DataFrame, old: pd.DataFrame | None, days: int = 45) -> tuple[pd.DataFrame, int]:
    """Days the price source had and lost again. Yahoo's daily history of Hong Kong funds runs days behind: the last
    day comes from the closing quote (fill_closed_day), and a day later that day is missing (Dec 21, 2026: all 60 funds)
    or replaced by a made-up bar without volume (Dec 18: 21 funds). In US histories the day before the last one can be
    missing for some hours (Dec 22, in 583 of 584). Every day of the last `days` days that the previous
    copy has with volume, and the new one lacks or has without volume, is taken from the previous copy. Nothing is kept
    when the two copies differ by more than 2% on a day both have (a share split). Returns (prices, days kept)."""
    if old is None or not len(old) or not {"close", "high", "low", "open", "volume"} <= set(old.columns):
        return new, 0
    last = old[(old.index > new.index[-1] - pd.Timedelta(days=days)) & (old["volume"] > 0) & (old["close"] > 0)]
    rows = {d: {"c": r["close"], "h": r["high"], "l": r["low"], "v": r["volume"], "o": r["open"]} for d, r in last.iterrows()}
    out, info = repair_from_exchange(new, rows, gaps_only=True)
    return out, info["added"] + info["corrected"]


def repair_from_exchange(df: pd.DataFrame, rows: dict, tol: float = 2e-4, gaps_only: bool = False) -> tuple[pd.DataFrame, dict]:
    """Check the last days of a Hong Kong price history against the exchange's own daily quotations and repair it.

    rows: {date: {"c" close, "h" high, "l" low, "v" shares traded, "o" first trade} or None} (hkex.daily_quotations).
    Seen on Dec 22, 2026: 21 of 60 funds had a made-up bar for Dec 18 (no volume, a price between two price steps, some
    15% too low) and none had Dec 21. A day the exchange traded is added when it is missing and corrected when its close
    differs; a day on which it shows no trade is left alone, but a volume that wasn't known there (volume_check) is then a real 0. When a day with volume differs by more than 2%, the two sources don't
    show the same thing (a share split, another counter): then nothing is changed. gaps_only: `rows` is no better than
    the history itself (keep_known_days), so only missing days and days without volume are filled from it."""
    info = {"equal": 0, "corrected": 0, "added": 0, "unclear": 0}
    if df is None or not len(df) or "close" not in df:
        return df, info
    known = {pd.Timestamp(d): o for d, o in rows.items() if o and o.get("c") and o.get("v")}
    both = [d for d in known if d in df.index and df.loc[d, "volume"] > 0]
    if any(abs(df.loc[d, "close"] / known[d]["c"] - 1) > 0.02 for d in both):
        info["unclear"] = 1
        return df, info
    lost = df.attrs.get("dividends_without_price") or {}
    first, fixes = df.index[0], {}
    for d, o in sorted(known.items()):
        if d < first:
            continue
        hi, lo = max(o.get("h") or o["c"], o["c"]), min(o.get("l") or o["c"], o["c"])
        if d in df.index:
            r = df.loc[d]
            same = abs(r["close"] / o["c"] - 1) <= tol
            if gaps_only and r["volume"] > 0:
                info["equal"] += 1
                continue
            if same and r["volume"] > 0 and abs(r["high"] / hi - 1) <= tol and abs(r["low"] / lo - 1) <= tol:
                info["equal"] += 1
                continue
            info["equal" if same else "corrected"] += 1
            f, div = r["adjclose"] / r["close"], r.get("dividend", 0.0)
            # a bar without volume is a stand-in (open = high = low = close on past half days): the exchange's first trade counts
            start = r["open"] if same and r["open"] > 0 and r["volume"] > 0 else (o.get("o") or o["c"])
            vol = r["volume"] if same and r["volume"] > 0 else o["v"]
        else:
            info["added"] += 1
            later = df.index[df.index > d]
            f = 1.0
            if len(later):                               # the dividend adjustment of the day after, one step back
                n = df.loc[later[0]]
                f = n["adjclose"] / n["close"] * (1 - (n.get("dividend", 0.0) or 0.0) / o["c"])
            div, start, vol = lost.get(d.date().isoformat(), 0.0), o.get("o") or o["c"], o["v"]
        fixes[d] = {"open": min(max(start, lo), hi), "high": hi, "low": lo, "close": o["c"], "volume": vol, "adjclose": o["c"] * f, "dividend": div}
    quiet = [] if gaps_only else [d for d in map(pd.Timestamp, [d for d, o in rows.items() if o and o.get("c") and not o.get("v")]) if d in df.index and np.isnan(df.loc[d, "volume"])]
    if not fixes and not quiet:
        return df, info
    out = df.copy()
    out.loc[quiet, "volume"] = 0.0
    for d, row in fixes.items():
        for k, v in row.items():
            if k in out.columns:
                out.loc[d, k] = float(v)
    out = out.sort_index()
    out.attrs.update(df.attrs)
    return out, info


MEND_BACK = 260                         # trading days before a change whose scale is looked at one by one


def _scales(prices: np.ndarray, factor: float, etp: bool) -> str | None:
    """Is a day's bar on the old scale ("raw": every price on a step of the exchange) or already multiplied by the factor ("done": every price
    would be on one after dividing by it)? None: it can't be told."""
    from ..equations.microstructure import tick_size
    v = prices[np.isfinite(prices) & (prices > 0)]
    if not len(v):
        return None
    off = lambda x: max(abs(q / (t := tick_size("HK", q, etp)) - round(q / t)) for q in x)        # noqa: E731
    if off(v) < 0.03:
        return "raw"
    return "done" if off(v / factor) < 0.2 else None


def source_changes(df: pd.DataFrame, back: int = MEND_BACK) -> list[tuple[date, float]]:
    """The same from the price source alone, for a Hong Kong share and a day the exchange's file isn't at hand for: at least four days in a row whose
    prices lie between the exchange's steps, right after five days whose prices lie on them. The factor is the one that puts every price of
    those days back on a step; where two would do, none is given. (Great Eagle, before March 12, 2026: 0.99777.)"""
    from ..equations.microstructure import tick_size
    if df is None or len(df) < 12:
        return []
    P = df[["open", "high", "low", "close"]].to_numpy(float)[-back:]
    first, raw = len(df) - len(P), [_scales(q, 1.0, False) == "raw" for q in P]
    out, k = [], 5
    while k < len(P):
        if raw[k] or not all(raw[k - 5:k]):
            k += 1
            continue
        end = k
        while end < len(P) and not raw[end]:
            end += 1
        if 4 <= end - k <= 15 and end < len(P):
            v = np.unique(P[k:end][np.isfinite(P[k:end]) & (P[k:end] > 0)])
            c, found = P[end - 1][3], []
            s = tick_size("HK", c)
            for n in range(int(c / s * 0.99), int(c / s * 1.6) + 2):
                f = c / (n * s)
                if abs(f - 1) > 5e-4:
                    e = max(abs(q / f / (t := tick_size("HK", q / f)) - round(q / f / t)) for q in v)
                    found.append((e, f))
            found.sort()
            if len(found) > 1 and found[0][0] < 0.03 and found[1][0] > 2 * found[0][0] + 0.005:
                out.append((df.index[first + end].date(), found[0][1]))
        k = end
    return out


def mend_older_days(df: pd.DataFrame, changes: list[tuple[date, float]], known: set[str] = frozenset(), etp: bool = False) -> tuple[pd.DataFrame, list]:
    """Work a change of a Hong Kong share's rights into the prices before it. changes: hkex.price_changes, the exchange's own factors.

    Yahoo puts only the last six trading days before such a day on the new scale and leaves the older ones as they were: China Resources Land's
    rights issue (December 30, 2026, factor 0.97554) and Yuexiu Property's gift of trust units (December 3, factor 0.97284). The older highs then look
    higher than they are, and so does the fall from them. For each change that the recorded dividends don't explain:
      * the days right before it are already on the new scale: the older ones that are not are multiplied by the factor;
      * they are not, and the change is an announced one (known: days of filings.hk_changes), or no dividend could be so large (above 20%): the same;
      * they are not, and nothing was announced: a cash dividend the price source has missed. It is recorded as one.
    Returns (prices, [[day, factor, "scaled" / "dividend" / "done"]]); the input is not changed."""
    out, notes = df, []
    if df is None or not len(df):
        return df, notes
    for day, factor in sorted(changes, reverse=True):
        t = pd.Timestamp(day)
        i = int(out.index.searchsorted(t))
        if i <= 0 or i >= len(out) or not 0.02 < factor < 50:
            continue
        paid = float(out["dividend"].iloc[i]) if out.index[i] == t and "dividend" in out else 0.0
        first = max(0, i - MEND_BACK)
        P = out[["open", "high", "low", "close"]].to_numpy(float)[first:i]
        states = [_scales(q, factor, etp) for q in P]
        told = [(k, s) for k, s in enumerate(states) if s]
        done = bool(told) and [s for _, s in told[-3:]].count("done") >= 2
        last = P[-1][3] / (factor if done else 1.0)
        if paid > 0:
            if abs((1 - paid / last) - factor) < 0.004:
                continue                                                 # an ordinary dividend: closing prices stay as they were traded
            factor /= max(1 - paid / last, 0.05)                         # what the recorded dividend doesn't explain
        if not told:
            notes.append([str(day), round(factor, 5), "unclear"])
            continue
        if not done and str(day) not in known and 0.8 < factor < 1:
            if out is df:
                out = df.copy()
            out["dividend"] = out["dividend"].astype(float)
            out.iloc[i, out.columns.get_loc("dividend")] = round(paid + last * (1 - factor), 4)
            if "adjclose" in out:
                out["adjclose"] = out["adjclose"].astype(float)
                out.loc[out.index[:i], "adjclose"] *= factor
            notes.append([str(day), round(factor, 5), "dividend"])
            continue
        # the newest day still on the old scale: it and everything before it
        cut = next((k for k in range(len(told) - 1, -1, -1) if told[k][1] == "raw" and [s for _, s in told[max(0, k - 2):k + 1]].count("raw") >= min(2, k + 1)), None)
        if cut is None:
            notes.append([str(day), round(factor, 5), "done"])
            continue
        end = first + told[cut][0] + 1
        if done:                                                         # the exact factor of the source: the exchange prints a rounded price
            from ..equations.microstructure import tick_size
            r = [c / (round(c / factor / (s := tick_size("HK", c / factor, etp))) * s) for c in P[told[cut][0] + 1:, 3] if c > 0]
            factor = float(np.median(r)) if r else factor
        if out is df:
            out = df.copy()
        old = out.index[:end]
        for c in ("open", "high", "low", "close", "adjclose", "dividend"):
            if c in out:
                out[c] = out[c].astype(float)
                out.loc[old, c] *= factor
        if "volume" in out:
            out["volume"] = out["volume"].astype(float)
            out.loc[old, "volume"] /= factor
        notes.append([str(day), round(factor, 5), "scaled"])
    if out is not df:
        out.attrs.update(df.attrs)
    return out, notes


def on_new_scale(rows: dict, notes: list) -> dict:
    """The exchange's own prices of the days before a change, brought to the scale of the mended history (mend_older_days)."""
    for day, factor, what in notes:
        if what in ("scaled", "done"):
            rows = {d: {**o, **{k: o[k] * factor for k in "chlo" if o.get(k)}, "v": o["v"] / factor if o.get("v") else o.get("v")} if o and str(d) < day else o for d, o in rows.items()}
    return rows


MIN_NAMES = 20                          # with fewer names on a day nothing is said about the whole market
BUSY = {"HK": 5e6, "US": 1e6}           # usual turnover a day (local currency) from which a day without one trade is not credible


def volume_check(c: np.ndarray, h: np.ndarray, l: np.ndarray, v: np.ndarray, market: str, shut=None) -> tuple[np.ndarray, np.ndarray]:
    """Which volumes of 0 are not real? One market's daily closes, highs, lows and volumes (days x names, NaN: no price that day).
    Returns (days on which the exchange was closed, volumes that are not known).

    Yahoo sends 0 for nearly every Hong Kong name on past half days, with open = high = low = close (Dec 24 and 31, 2025, Feb 16
    2026), and on four closed days (Aug 14, 2013, Aug 2 and Oct 21, 2016, Aug 23, 2017) it repeats the day before with volume 0.
      closed   most names have no volume and the price of (nearly) all of them stands still, or the calendar (`shut`) says so
      unknown  a 0 on any other day on which most names have one; a 0 although the high is above the low; and a 0 with another
               price than the day before in a busy security that traded on every one of the 20 days before
    Every other 0 is real and stays. That the price moved proves nothing by itself: without a trade the exchange's own closing
    price follows the bid and ask prices (122 of 477 Hong Kong securities without a trade on Dec 18, 2026, by its daily file)."""
    has = np.isfinite(c)
    n, none = has.sum(1), has & ~(v > 0)
    last, row = np.full(c.shape, np.nan, c.dtype), np.full(c.shape[1], np.nan, c.dtype)      # each name's close before
    for t in range(len(c)):
        last[t] = row
        row = np.where(has[t], c[t], row)
    with np.errstate(invalid="ignore", divide="ignore"):
        moved = has & (np.abs(c / last - 1) > 1e-6)
    both, lost = (has & np.isfinite(last)).sum(1), (n >= MIN_NAMES) & (none.sum(1) > 0.5 * n)
    closed = lost & (both >= MIN_NAMES) & (moved.sum(1) <= 0.05 * both)
    if shut is not None:
        closed |= lost & np.asarray(shut, bool)
    unknown = has & ((none & lost[:, None]) | ~np.isfinite(v) | ((v == 0) & (h > l * (1 + 1e-6))))
    seen = lambda x: np.vstack([np.zeros((1, x.shape[1]), np.int32), np.cumsum(x, 0, dtype=np.int32)])       # noqa: E731
    zeros, some, back = seen((v == 0) & ~unknown), seen(v > 0), np.maximum(np.arange(len(c)) - 20, 0)
    odd = (v == 0) & moved & ~unknown & (zeros[:-1] == zeros[back]) & (some[:-1] - some[back] >= 15)
    for t, j in np.argwhere(odd):
        tv = c[back[t]:t, j] * v[back[t]:t, j]
        unknown[t, j] = np.median(tv[tv > 0]) >= BUSY[market]
    return closed, unknown


def settle_volumes(frames: list[pd.DataFrame], market: str) -> tuple[list[pd.DataFrame], dict]:
    """The price histories of one market with volume_check applied: days without trading at the exchange are taken out, and a volume
    that isn't known is NaN, never 0. Returns (histories, {"closed": [days], "unknown": {day: names}})."""
    info: dict = {"closed": [], "unknown": {}}
    if len(frames) < MIN_NAMES:
        return frames, info
    days = np.unique(np.concatenate([f.index.values for f in frames]))
    at = [np.searchsorted(days, f.index.values) for f in frames]

    def table(k):
        out = np.full((len(days), len(frames)), np.nan, np.float32)
        for j, f in enumerate(frames):
            out[at[j], j] = f[k].to_numpy(float)
        return out
    iso = [str(d)[:10] for d in days]
    shut = np.isin(iso, list(holidays().get(market, ())))
    closed, unknown = volume_check(*(table(k) for k in ("close", "high", "low", "volume")), market, shut)
    out = []
    for j, f in enumerate(frames):
        gone, lost = closed[at[j]], unknown[at[j], j]
        if gone.any() or (lost & f["volume"].notna().to_numpy()).any():
            attrs = f.attrs
            f = f.assign(volume=f["volume"].where(~lost))[~gone]
            f.attrs.update(attrs)
        out.append(f)
    info["closed"] = [d for d, x in zip(iso, closed) if x]
    k = (unknown & ~closed[:, None]).sum(1)
    info["unknown"] = {iso[t]: int(k[t]) for t in np.flatnonzero(k)}
    return out, info


def adjusted_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    """Scale OHLC by adjclose/close so that range-based volatility is not distorted by dividends/splits."""
    f = (df["adjclose"] / df["close"]).replace([np.inf, -np.inf], np.nan).ffill().fillna(1.0)
    out = pd.DataFrame({c: df[c] * f for c in ["open", "high", "low", "close"]})
    out["volume"] = df["volume"]
    return out.dropna()


SPLITS = (2, 3, 4, 5, 10, 15, 20, 25, 30, 40, 50, 100)          # without 8: a jump of 7.8 times is the US-dollar counter of a Hong Kong fund


def split_factor(ratio: float, room: float = 0.12) -> float | None:
    """The share split that a jump of a fund's price stands for: new price / old price for one share held before, e.g. 0.2 for a split of 1 into 5.
    None when no usual split is within 12%, or when two of them could be meant (a jump of 23 times: 20 or 25?)."""
    q = ratio if ratio > 1 else 1 / ratio
    near = sorted((abs(np.log(q / n)), n) for n in SPLITS)
    if near[0][0] > room or near[1][0] < 2 * near[0][0] or near[1][0] < room:
        return None
    return float(near[0][1]) if ratio > 1 else 1 / near[0][1]


def clean_prices(df: pd.DataFrame, kind: str = "stock") -> tuple[pd.DataFrame, dict]:
    """Remove obvious data errors from a daily price history (Yahoo occasionally mixes in another
    trading counter's price, e.g. a US-dollar counter's price inside a Hong Kong-dollar series, or
    shows an unadjusted split). kind: "stock", "etf" (plain fund) or "li" (leveraged/inverse fund).

    1. Spikes: a day whose price jumps by more than a threshold and then reverses next day by about the
       same amount is a bad print, and is removed (repeated until none is left).
    2. A bad last print (a jump that cannot be confirmed yet) is dropped for funds.
    3. Level breaks in funds: a one-day move larger than any real fund move (plain: 50% up or 33% down;
       leveraged: 150% up or 60% down) marks a data break. When it is a share split that the source hasn't worked into its older prices
       (December 29, 2025: Hong Kong's 3081 from 105.55 to 21.12), those are brought to today's scale. Otherwise only the history after
       the last break is kept, and where that is less than a year the prices can't be used ("broken": the fund is left out).
    4. A share's first quotes without any trade, at less than half or more than twice the price of its first real trading day, are another
       company's (Hong Kong gives codes a second time) and are left out.
    Genuine large moves of company shares are kept."""
    info = {"spikes_removed": 0, "last_print_dropped": False, "history_cut": None, "splits": [], "broken": False}
    if df is None or len(df) < 30 or "adjclose" not in df:
        return df, info
    thr = {"stock": 0.5, "etf": 0.3, "li": 0.6}.get(kind, 0.5)
    out = df[(df["adjclose"] > 0) & (df["close"] > 0)].copy()
    for _ in range(200):
        lp = np.log(out["adjclose"].values)
        r = np.diff(lp)
        if len(r) < 3:
            break
        a, b = r[:-1], r[1:]
        spike = (np.abs(a) > thr) & (np.abs(b) > thr) & (np.sign(a) != np.sign(b)) & (np.abs(a + b) < 0.35 * np.minimum(np.abs(a), np.abs(b)))
        idx = np.where(spike)[0] + 1   # the day in the middle
        if not len(idx):
            break
        out = out.drop(out.index[idx])
        info["spikes_removed"] += int(len(idx))
    if kind in ("etf", "li") and len(out) > 30:
        r = np.diff(np.log(out["adjclose"].values))
        if abs(r[-1]) > thr and np.median(np.abs(r[-21:-1])) < thr / 10:
            out = out.iloc[:-1]
            info["last_print_dropped"] = True
        brk = np.log(1.5) if kind == "etf" else np.log(2.5)
        r = np.diff(np.log(out["adjclose"].values))
        for cut in np.where(np.abs(r) > brk)[0][::-1] + 1:                       # the newest first
            f = split_factor(float(out["open"].iloc[cut] / out["close"].iloc[cut - 1])) if "open" in out else None
            if f:
                old = out.index[:cut]
                for c in ("open", "high", "low", "close", "adjclose", "dividend"):
                    if c in out:
                        out[c] = out[c].astype(float)
                        out.loc[old, c] *= f
                if "volume" in out:
                    out["volume"] = out["volume"].astype(float)
                    out.loc[old, "volume"] /= f
                info["splits"].append([str(out.index[cut].date()), round(f, 4)])
                continue
            if len(out) - cut >= 260:
                info["history_cut"] = str(out.index[cut].date())
                out = out.iloc[cut:]
            else:
                info["broken"] = True
            break
    if kind == "stock" and "volume" in out:
        k = int(np.argmax(out["volume"].fillna(0).values > 0))
        if 0 < k <= 5 and abs(np.log(out["close"].iloc[k] / out["close"].iloc[k - 1])) > np.log(2):
            info["history_cut"] = str(out.index[k].date())
            out = out.iloc[k:]
    # the same distribution recorded twice a few days apart (seen in Yahoo data for some Hong Kong funds)
    if "dividend" in out:
        d = out["dividend"].fillna(0.0)
        pay = d[d > 0]
        dup = [b for a, b in zip(pay.index[:-1], pay.index[1:])
               if (b - a).days <= 7 and abs(pay[b] - pay[a]) <= 0.02 * max(pay[a], pay[b])]
        if dup:
            out.loc[dup, "dividend"] = 0.0
            info["duplicate_dividends_removed"] = len(dup)
    out.attrs.update(df.attrs)
    return out, info
