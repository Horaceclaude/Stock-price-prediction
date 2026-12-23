"""Live prices for the website between the after-close runs.

For every security of a market that is trading, fetch today's prices from Yahoo's spark endpoint, 20 securities per
request (about 30 requests per market, paced by the site's polite HTTP client with its honest User-Agent); what Yahoo doesn't
answer comes from the backup source in the same round (live_backup.py). Turn them into 5-minute bars, and write:

    <out>/<market>/quotes.json        latest price, previous close, time and session for every security, and today's
                                      first price, high, low and volume (what the live quick-trade score needs)
    <out>/<market>/bars/<id>.json     today's 5-minute bars of one security (its chart), extended hours included

    python scripts/live_prices.py <out folder> [US|HK|auto] [site data URL or folder with index.json]

scripts/live_keeper.py calls run() every few minutes all trading day (.github/workflows/live.yml) and pushes the
files to the branch "live"; the website reads them from raw.githubusercontent.com, so nothing is republished.

Sessions (each exchange's own clock, so daylight saving is handled): Hong Kong 09:30-12:00 and 13:00-16:10 (closing
auction included); the US pre-market 04:00-09:30, regular session 09:30-16:00 and after hours 16:00-20:00. Hong Kong
prices are delayed at least 15 minutes (the exchange's rule for free data), so its windows run 25 minutes past each
part of the day. US extended-hours prices come from thin trading and are marked as such on the website.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine.data.http import Http  # noqa: E402
import live_backup as LB  # noqa: E402

# The regular session and the extended hours come from the v7 answer: besides the prices it gives the day's real high, low
# and volume and the time of the last trade. v8 has prices only and is the fallback (it answers HTTP 400 when asked for
# extended hours, a server error on its side, seen on 14 Dec 2026).
SPARK = "https://query1.finance.yahoo.com/v7/finance/spark"
SPARK_PRICES = "https://query1.finance.yahoo.com/v8/finance/spark"
BATCH = 20                 # the most securities one request may name (40 were refused with HTTP 400 on 23 December 2026)
AT_ONCE = 4                # requests under way at the same time; each answer takes about 0.2 s
GAP_S = 0.6                # seconds between the starts of two requests: a market's 30 requests take about 18 s
HOST = "query1.finance.yahoo.com"
ZONES = {"HK": "Asia/Hong_Kong", "US": "America/New_York"}
# Seconds between two refreshes: 5 minutes in regular trading, 10 in the thin US trading before the opening and after the close. Faster
# doesn't work for long: on 23 December 2026 the source answered 65 rounds 2 minutes apart (1,950 requests in 130 minutes), then refused
# all. With 5 and 10 minutes it had refused none in the runs of 22 and 23 December, the longest with 59 rounds (1,770 requests); a run
# that has made as many asks every 10 minutes from then on (live_keeper.py).
# With the download and the page's own check, a price on the page is at most about 6 minutes behind its source. The page's
# texts give the same numbers (EVERY in site/live.js).
REG, THIN = 300, 600
TRIED = 1770               # so many requests from one machine the source has answered without a refusal
# Fetch windows on the exchange's clock, weekdays: (from minute, to minute after local midnight, session, seconds
# between refreshes). Hong Kong: data delayed 15 minutes, so 09:35-12:25 and 13:10-16:35. US: real-time data.
WINDOWS = {
    "HK": [(9 * 60 + 35, 12 * 60 + 25, "regular", REG), (13 * 60 + 10, 16 * 60 + 35, "regular", REG)],
    "US": [(4 * 60, 9 * 60 + 30, "pre", THIN), (9 * 60 + 30, 16 * 60 + 5, "regular", REG), (16 * 60 + 5, 20 * 60 + 15, "post", THIN)],
}
# what each fetch asks for: 1-minute prices in the regular session (5-minute bars with a real high and low), 5-minute
# prices in the thin extended hours (much smaller answers)
FETCH = {"regular": {"interval": "1m", "includePrePost": "false", "indicators": "close", "includeTimestamps": "true"},
         "pre": {"interval": "5m", "includePrePost": "true", "indicators": "close", "includeTimestamps": "true"},
         "post": {"interval": "5m", "includePrePost": "true", "indicators": "close", "includeTimestamps": "true"}}
REGULAR = {"HK": (9 * 60 + 30, 16 * 60 + 10), "US": (9 * 60 + 30, 16 * 60)}   # regular session on the local clock
# half days: Hong Kong has only the morning session (closing auction until 12:10); New York closes at 13:00 and its late
# trading at 17:00
HALF_REGULAR = {"HK": (9 * 60 + 30, 12 * 60 + 10), "US": (9 * 60 + 30, 13 * 60)}
HALF_WINDOWS = {
    "HK": [(9 * 60 + 35, 12 * 60 + 35, "regular", REG)],
    "US": [(4 * 60, 9 * 60 + 30, "pre", THIN), (9 * 60 + 30, 13 * 60 + 5, "regular", REG), (13 * 60 + 5, 17 * 60 + 15, "post", THIN)],
}


def exchange_days() -> dict[str, dict[str, set[str]]]:
    """The exchanges' holidays and half days from the site's own list (site/calendar.js). Without it every weekday counts
    as a normal trading day, as before: on a holiday the prices just stay on the last day."""
    out: dict[str, dict[str, set[str]]] = {k: {"HK": set(), "US": set()} for k in ("HOLIDAYS", "HALF")}
    try:
        text = (Path(__file__).resolve().parents[1] / "site" / "calendar.js").read_text()
    except OSError:
        return out
    for name, by in out.items():
        block = re.search(rf"const {name} = \{{(.*?)\}};", text, re.S)
        for m, days in re.findall(r"(HK|US): days\((.*?)\)", block[1] if block else "", re.S):
            by[m] = set(re.findall(r"\d{4}-\d\d-\d\d", days))
    return out


DAYS = exchange_days()


def windows(market: str, day: str) -> list[tuple]:
    """The fetch windows of one day (YYYY-MM-DD on the exchange's clock)."""
    if day in DAYS["HOLIDAYS"][market]:
        return []
    return HALF_WINDOWS[market] if day in DAYS["HALF"][market] else WINDOWS[market]


def regular(market: str, day: str) -> tuple[int, int]:
    """First and last minute of the day's regular session."""
    return HALF_REGULAR[market] if day in DAYS["HALF"][market] else REGULAR[market]


def tz_offset(market: str, t: int) -> int:
    """Seconds to add to a UTC time to get the exchange's clock at that moment (daylight saving included); the
    nightly chart files use the exchange's clock too."""
    return int(datetime.fromtimestamp(int(t), timezone.utc).astimezone(ZoneInfo(ZONES[market])).utcoffset().total_seconds())


def local(market: str, now: datetime) -> datetime:
    return now.astimezone(ZoneInfo(ZONES[market]))


def phase(market: str, now: datetime) -> tuple[str, int]:
    """(session, seconds between refreshes) at `now` (a UTC datetime): "pre", "regular", "post" or "closed"."""
    lt = local(market, now)
    if lt.weekday() >= 5:
        return "closed", 0
    mins = lt.hour * 60 + lt.minute
    for a, b, name, every in windows(market, lt.date().isoformat()):
        if a <= mins < b:
            return name, every
    return "closed", 0


def next_window(market: str, now: datetime) -> datetime:
    """UTC start of the next fetch window (now, if one is open)."""
    if phase(market, now)[0] != "closed":
        return now
    tz = ZoneInfo(ZONES[market])
    lt = local(market, now)
    for k in range(8):
        d = (lt + timedelta(days=k)).date()
        if d.weekday() >= 5:
            continue
        for a, _b, _n, _e in windows(market, d.isoformat()):
            start = datetime(d.year, d.month, d.day, a // 60, a % 60, tzinfo=tz)
            if start > lt:
                return start.astimezone(timezone.utc)
    return now + timedelta(days=7)


def markets_open(now: datetime) -> list[str]:
    return [m for m in ZONES if phase(m, now)[0] != "closed"]


def session_of(market: str, t_local: int) -> str:
    """Session of a bar from its exchange-clock time (seconds): pre, regular or post."""
    mins = (int(t_local) % 86400) // 60
    a, b = regular(market, bar_day(t_local))
    return "pre" if mins < a else "post" if mins >= b else "regular"


def yahoo_symbol(row: dict) -> str | None:
    if row.get("y"):
        return row["y"]
    s = str(row.get("s") or "")
    if not s:
        return None
    if row.get("m") == "HK":
        return f"{int(s):04d}.HK" if s.isdigit() else s + ".HK"
    return s.replace(".", "-")


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and x > 0 else None


def parse_spark(j) -> dict[str, dict]:
    """Both answer shapes Yahoo has used: {"spark": {"result": [{"symbol", "response": [chart]}]}} and
    {symbol: {"timestamp", "close", "chartPreviousClose", ...}}. Returns symbol -> {t, c, prev, meta}."""
    out = {}
    if not isinstance(j, dict):
        return out
    res = (j.get("spark") or {}).get("result")
    if isinstance(res, list):
        for x in res:
            try:
                r = x["response"][0]
            except (KeyError, IndexError, TypeError):
                continue
            meta = r.get("meta") or {}
            q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
            out[x.get("symbol") or meta.get("symbol")] = {
                "t": r.get("timestamp") or [], "c": q.get("close") or [],
                "prev": _num(meta.get("chartPreviousClose")) or _num(meta.get("previousClose")), "meta": meta}
        return out
    for sym, r in j.items():
        if isinstance(r, dict) and "timestamp" in r:
            out[sym] = {"t": r.get("timestamp") or [], "c": r.get("close") or [],
                        "prev": _num(r.get("chartPreviousClose")) or _num(r.get("previousClose")), "meta": r}
    return out


def five_minute_bars(t: list, c: list, offset: int, defer_open: bool = False) -> list[list]:
    """1-minute (or 5-minute) closes -> 5-minute bars [local time (exchange clock, like the nightly chart files),
    open, high, low, close]. From 1-minute prices the open/high/low are those of the 1-minute closes (a little
    narrower than the true trade range); a bar with a single price opens at the previous bar's close, so its body
    shows the move (with defer_open its open is left as None, to be filled by fill_opens after merging)."""
    bars: dict[int, list] = {}
    n: dict[int, int] = {}
    for ti, ci in zip(t, c):
        ci = _num(ci)
        if ci is None or ti is None:
            continue
        k = int(ti) // 300 * 300
        b = bars.get(k)
        if b is None:
            bars[k] = [k + offset, ci, ci, ci, ci]
            n[k] = 1
        else:
            b[2], b[3], b[4] = max(b[2], ci), min(b[3], ci), ci
            n[k] += 1
    out = []
    for k, b in sorted(bars.items()):
        row = [b[0]] + [round(v, 6) for v in b[1:]]
        if n[k] == 1:
            row[1] = None
        out.append(row)
    return out if defer_open else fill_opens(out)


def fill_opens(bars: list[list], market: str | None = None) -> list[list]:
    """A bar without an open (a single price) opens at the previous bar's close (the first bar at its own close).
    The first bar of the regular session never opens at a pre-market price: its open is "today's first price"."""
    for i, b in enumerate(bars):
        if b[1] is None:
            first = not i or (market and session_of(market, b[0]) == "regular" != session_of(market, bars[i - 1][0]))
            o = b[4] if first else bars[i - 1][4]
            b[1], b[2], b[3] = o, max(b[2], o), min(b[3], o)
    return bars


def merge_bars(old: list[list], new: list[list]) -> list[list]:
    """Today's bars kept from earlier fetches (e.g. the pre-market, when the regular session is fetched without it),
    with every bar of the new fetch replacing the stored one at the same time."""
    by_t = {b[0]: b for b in old or []}
    by_t.update({b[0]: b for b in new or []})
    return [by_t[t] for t in sorted(by_t)]


def previous_close(stored: dict, day: str, earlier: list, answer_prev, regular_answer: bool, market: str):
    """The previous session's close for `day`. A regular-session answer's own previous close is right; an
    extended-hours answer's can belong to an older day (on 15 Dec 2026 the US pre-market answer gave Friday's close
    for Tuesday), so for a new day the previous session's last regular price is taken from the answer's earlier
    points or from our own bars of that session, and the day keeps it."""
    if regular_answer and answer_prev:
        return answer_prev
    if stored.get("day") == day and stored.get("prev"):
        return stored["prev"]
    if earlier:
        return earlier[-1][4]
    if stored.get("day") and stored["day"] < day:
        reg = [b for b in stored.get("bars") or [] if session_of(market, b[0]) == "regular"]
        if reg:
            return reg[-1][4]
    return answer_prev


def bar_day(t_local: int) -> str:
    return datetime.fromtimestamp(int(t_local), timezone.utc).strftime("%Y-%m-%d")


def day_numbers(meta: dict, offset: int) -> dict | None:
    """The regular session so far, as the exchange reports it: {day, t, p, h, l, v} (day on the exchange's clock, time and
    price of the last trade, the day's high, low and volume), or None when the answer doesn't have it."""
    t, p, h, l, v = (_num(meta.get("regularMarket" + k)) for k in ("Time", "Price", "DayHigh", "DayLow", "Volume"))
    if t is None or p is None:
        return None
    return {"day": bar_day(int(t) + offset), "t": int(t), "p": p, "h": max(h, p) if h else None, "l": min(l, p) if l else None, "v": v}


def trading_hours(metas: list[dict]) -> list[int] | None:
    """[start, end] of the regular session (UTC seconds) as most securities of the answer report it."""
    n: dict[tuple, int] = {}
    for m in metas:
        r = ((m or {}).get("currentTradingPeriod") or {}).get("regular") or {}
        if r.get("start") and r.get("end"):
            k = (int(r["start"]), int(r["end"]))
            n[k] = n.get(k, 0) + 1
    return list(max(n, key=n.get)) if n else None


def refused(http) -> bool:
    """The first source has said no in this round, or three times nothing at all."""
    return HOST in getattr(http, "open_circuit", ())


def ask(http: Http, chunk: list[str], params: dict, late, how: dict | None = None) -> tuple[dict, str] | None:
    """The answer for up to BATCH securities: (symbol -> prices, its shape), or None when the round's time is over."""
    if late():
        return None
    q, how = dict(params, symbols=",".join(chunk)), how or {"timeout": 30, "retries": 1}
    j = http.get_json(SPARK, q, max_age=0, cache=False, **how)
    got = parse_spark(j)
    if not got and params.get("includePrePost") != "true" and not refused(http):               # prices only, better than none
        j = http.get_json(SPARK_PRICES, q, max_age=0, cache=False, **how)
        got = parse_spark(j)
    return got, "spark.result" if isinstance(j, dict) and "spark" in j else "by-symbol" if got else "none"


def day_before(market: str, day: str) -> str:
    """The trading day before `day`."""
    d = datetime.strptime(day, "%Y-%m-%d").date() - timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in DAYS["HOLIDAYS"][market]:
        d -= timedelta(days=1)
    return d.isoformat()


def add_price(bars: list[list], t_local: int, p: float) -> list[list]:
    """One more price (all the backup source gives) into the day's 5-minute bars."""
    slot, out = t_local // 300 * 300, [list(b) for b in bars]
    for b in out:
        if b[0] == slot:
            b[2], b[3], b[4] = max(b[2], p), min(b[3], p), p
            return out
    return sorted(out + [[slot, None, p, p, p]])


def run(out: Path, market: str, index_rows: list[dict], http: Http, budget_s: float = 420, now: datetime | None = None,
        sess: str | None = None, gently: bool = False, backup: Http | None = None, main: bool = True, jumps: dict | None = None) -> dict:
    """One refresh of one market: fetch, merge with today's stored bars, write quotes.json and the bars files. Every security is
    counted once: "ok" was read now, "kept" gave no answer now and keeps its earlier prices of today, "failed" has none today.
    "quiet" lists the ones that were read but that nobody has traded today: the answer's last trade is from an earlier day.
    gently: the source refused last time, so one request goes first, and the others only when it is answered.
    backup: the reader of the second source, asked in the same round for what the first one didn't answer; main=False: the first source
    rests, so only the second is asked. jumps: large moves of the second source that wait for a second reading (live_backup.py)."""
    now = now or datetime.now(timezone.utc)
    sess = sess or phase(market, now)[0]
    params = dict(FETCH.get(sess if market == "US" else "regular", FETCH["regular"]), range="1d")
    today = local(market, now).strftime("%Y-%m-%d")
    rows = [r for r in index_rows if r.get("m") == market and yahoo_symbol(r)]
    rows += [{"id": i, "m": market, "y": y} for i, y, m in (("_GSPC", "^GSPC", "US"), ("_HSI", "^HSI", "HK")) if m == market]
    by_sym = {yahoo_symbol(r): r for r in rows}
    syms = list(by_sym)
    folder = out / market
    (folder / "bars").mkdir(parents=True, exist_ok=True)
    old_quotes = {}
    try:
        old_quotes = json.loads((folder / "quotes.json").read_text()).get("q") or {}
    except (OSError, ValueError):
        pass
    t0 = time.time()
    quotes, ok, failed, shapes, newest, kept, metas, missing, quiet = {}, 0, 0, set(), None, 0, [], [], []
    chunks = [syms[i:i + BATCH] for i in range(0, len(syms), BATCH)]
    late = lambda: time.time() - t0 > budget_s    # noqa: E731
    how = {"timeout": 15, "waits": LB.WAITS} if backup is not None else None
    first = [ask(http, chunks[0], params, late, how)] if main and gently and chunks else []
    if not main or (first and not (first[0] or ({},))[0]):
        answers = first + [None] * (len(chunks) - len(first))
    else:
        with ThreadPoolExecutor(AT_ONCE) as pool:
            answers = first + list(pool.map(lambda c: ask(http, c, params, late, how), chunks[len(first):]))
    # what the first source didn't answer, from the second: in regular trading, and once more for the closing price
    lt = local(market, now)
    open_, close = regular(market, today)
    has = {s for a in answers if a for s, d in a[0].items() if any(_num(x) for x in d["c"]) or _num((d.get("meta") or {}).get("regularMarketPrice"))}
    lacking = [by_sym[s] for s in syms if s not in has]
    spare, asked_too = {}, backup is not None and bool(lacking) and open_ <= lt.hour * 60 + lt.minute < close + 35
    if asked_too:
        spare = LB.fetch(backup, lacking, late)
    t_read, by, odd = time.time() - t0, [0, 0], {}
    for chunk, answer in zip(chunks, answers):
        got, shape = answer or ({}, "not asked")                         # the round's time was over: what we have stays
        shapes.add(shape)
        for sym in chunk:
            row = by_sym[sym]
            d = got.get(sym) if sym in has or row["id"] not in spare else spare[row["id"]]
            fid = row["id"].replace(":", "_")
            path = folder / "bars" / (fid + ".json")
            first_t = next((x for x in (d or {}).get("t") or [] if x is not None), None)
            off = int(((d or {}).get("meta") or {}).get("gmtoffset") or 0) or (tz_offset(market, first_t) if first_t else tz_offset(market, int(now.timestamp())))
            meta = (d or {}).get("meta") or {}
            full = day_numbers(meta, off) if d else None       # the exchange's own numbers for the regular session
            src = (d or {}).get("src", 0)
            if d and not src:
                metas.append(meta)
                last_x = max((int(x) for x in d["t"] if x is not None), default=0)
                if full and params.get("includePrePost") != "true" and full["t"] >= last_x > 0:
                    d = dict(d, t=[*d["t"], full["t"]], c=[*d["c"], full["p"]])       # the last trade ends the last bar
            t = d["t"] if d else []
            if d and (src or params.get("includePrePost") != "true"):
                # a regular-session answer: the closing auction's print (16:00:00 New York, 16:10 Hong Kong) is the
                # day's close, so it ends the last regular bar instead of opening an after-hours one
                end = lambda x: regular(market, bar_day(int(x) + off))[1] * 60    # noqa: E731
                t = [x if x is None or (int(x) + off) % 86400 < end(x) else int(x) - (int(x) + off) % 86400 + end(x) - 1 for x in t]
            new = five_minute_bars(t, d["c"], off, defer_open=True) if d else []
            stored = {}
            try:
                stored = json.loads(path.read_text())
            except (OSError, ValueError):
                pass
            now_stored = stored["bars"] if stored.get("day") == today and stored.get("bars") else []
            was = old_quotes.get(row["id"]) or []
            if src:
                # the backup's price: used only when it fits what we know (live_backup.believable)
                ours = stored.get("prev") if now_stored else next((b[4] for b in reversed(stored.get("bars") or []) if session_of(market, b[0]) == "regular"), None) \
                    if stored.get("day") == day_before(market, today) else _num(row.get("p")) if row.get("pd") == day_before(market, today) else None
                same_day = bool(was) and bool(now_stored)
                why = LB.believable(d, row["id"], full["day"] if full else "", today, ours, was[0] if same_day else None, was[2] if same_day else None, {} if jumps is None else jumps)
                if why == LB.NO_TRADE and full:                         # an answer: nobody has traded it today
                    d, new, full, src = None, [], dict(full, day=min(full["day"], day_before(market, today))), 0
                elif why:
                    odd[why] = odd.get(why, 0) + 1
                    d, new, full, src = None, [], None, 0
            if new and now_stored and bar_day(new[-1][0]) < today:
                new = []                                       # an old answer never replaces what we have of today
            # the source did answer, and its last trade is from an earlier day: nobody has traded it in today's regular session
            untraded = bool(full) and full["day"] < today and not any(session_of(market, b[0]) == "regular" for b in now_stored)
            if src:
                day, last_t = today, d["t"][0]
                bars = fill_opens(add_price(now_stored, int(t[0]) + off, d["c"][0]), market)
                prev = ours if ours and (now_stored or not d.get("prev") or abs(d["prev"] / ours - 1) > LB.SAME_CLOSE) else d.get("prev")
            elif new:
                day = bar_day(new[-1][0])
                earlier = [b for b in new if bar_day(b[0]) < day and session_of(market, b[0]) == "regular"]
                new = [b for b in new if bar_day(b[0]) == day]          # the latest day of the answer only
                base = stored.get("bars") if stored.get("day") == day else []
                if params["interval"] == "5m":
                    # an extended-hours fetch has coarse 5-minute prices for the whole day: it only decides the bars
                    # of its own session; the stored 1-minute-based bars of the other sessions win
                    own = [b for b in new if session_of(market, b[0]) == sess]
                    other = [b for b in new if session_of(market, b[0]) != sess]
                    bars = merge_bars(merge_bars(other, base), own)
                else:
                    bars = merge_bars(base, new)
                bars = fill_opens(bars, market)
                prev = previous_close(stored, day, earlier, d.get("prev"), params.get("includePrePost") != "true", market)
                last_t = max(int(x) for x, y in zip(d["t"], d["c"]) if _num(y) is not None and x is not None)
            elif now_stored:
                bars, day, prev = now_stored, today, stored.get("prev")               # keep what we had
                last_t = (old_quotes.get(row["id"]) or [None, None, None])[2] or bars[-1][0] - stored.get("tz_offset", off)
                kept += not untraded
            elif untraded:
                ok += 1
                quiet.append(row["id"])
                continue
            else:
                failed += 1
                missing.append(row["id"])
                continue
            ok += bool(new) or untraded
            last = bars[-1]
            reg = [b for b in bars if session_of(market, b[0]) == "regular"]
            if new:
                by[src] += 1
                full = full if full and full["day"] == day else None
                seen = ([full["h"], full["l"]] if full else [None, None]) if reg else [None, None]
                if reg:                                                 # without the exchange's numbers: the bars' own range
                    seen = [seen[0] or max(b[2] for b in reg), seen[1] or min(b[3] for b in reg)]
                nums = [(meta.get("first") if src else None) or (reg[0][1] if reg else None), *seen, full["v"] if full and reg else None, int(now.timestamp())]
            else:                                                       # no answer this time: what the last good one said
                nums = (was[5:10] + [None] * 5)[:5]
                if untraded:                                            # an answer: only traded before the opening so far
                    nums[4] = int(now.timestamp())
                src = was[10] if len(was) > 10 else 0
            regular_last, price = (full["p"] if new and full else reg[-1][4]) if reg else None, last[4]
            if new and not src and len(was) > 10 and was[10] and now_stored and was[2] > last_t:
                # Yahoo is back, but in Hong Kong it is 15 minutes late: the backup's newer price stays until Yahoo has caught up
                price, last_t, regular_last, src, nums = was[0], was[2], was[3], was[10], [nums[0], *[f(x for x in y if x) if any(y) else None for f, y in
                                                                          ((max, (nums[1], was[6])), (min, (nums[2], was[7])), (max, (nums[3], was[8])))], nums[4]]
            quotes[row["id"]] = [price, prev, last_t, regular_last, session_of(market, last[0]), *nums] + ([src] if src else [])
            newest = max(newest or "", day)
            path.write_text(json.dumps(dict({"id": row["id"], "day": day, "prev": prev, "tz_offset": off, "t_last": last_t, "bars": bars}, **({"src": src} if src else {})),
                                       separators=(",", ":")))
    doc = {"generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "market": market, "session": sess, "day": newest,
           "today": today, "source": "Yahoo Finance (delayed; Hong Kong at least 15 minutes); what it doesn't answer: Tencent", "sources": LB.NAMES, "by": by, "n": ok, "kept": kept, "failed": failed,
           "hours": trading_hours(metas), "missing": missing, "quiet": quiet,
           "fields": ["last price", "previous close", "time of last price (UTC seconds)",
                      "last regular-session price of the day", "session of the last price (pre, regular, post)",
                      "first regular-session price of the day", "the day's high", "the day's low", "the day's volume so far",
                      "when this row was last read (UTC seconds)", "source of the last price: 1 = Tencent; not given = Yahoo Finance"],
           "q": quotes}
    (folder / "quotes.json").write_text(json.dumps(doc, separators=(",", ":")))
    return {"market": market, "session": sess, "ok": ok, "failed": failed, "kept": kept, "quiet": len(quiet), "day": newest,
            "by": by, "refused": main and refused(http), "share": round(len(has) / max(1, len(syms)), 3), "asked_backup": len(lacking) if asked_too else 0, "odd": odd,
            "shapes": sorted(shapes), "volumes": sum(1 for q in quotes.values() if q[8]), "seconds": round(time.time() - t0, 1), "seconds_reading": round(t_read, 1)}


def load_index(src: str) -> list[dict]:
    if src.startswith("http"):
        import requests
        r = requests.get(src.rstrip("/") + "/index.json", timeout=60)
        r.raise_for_status()
        return r.json()
    return json.loads((Path(src) / "index.json").read_text())


def site_data_url() -> str:
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    return f"https://{owner.lower()}.github.io/{repo}/data"


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "live")
    which = sys.argv[2] if len(sys.argv) > 2 else "auto"
    src = sys.argv[3] if len(sys.argv) > 3 else None
    now = datetime.now(timezone.utc)
    mk = markets_open(now) if which == "auto" else [which]
    if not mk:
        print("no market is trading now; nothing to do")
        return
    index_rows = load_index(src or site_data_url())
    http = Http(cache_dir=Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "live_cache", gaps={HOST: GAP_S})
    for m in mk:
        s = phase(m, now)[0]
        print(json.dumps(run(out, m, index_rows, http, now=now, sess=s if s != "closed" else "regular")))


if __name__ == "__main__":
    main()
