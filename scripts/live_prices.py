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
from types import SimpleNamespace
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine.data.http import Http  # noqa: E402
import live_backup as LB  # noqa: E402

# The regular session and the extended hours come from the v7 answer: besides the prices it gives the day's real high, low
# and volume and the time of the last trade. v8 has prices only and is the fallback (it answers HTTP 400 when asked for
# extended hours, a server error on its side, seen on Dec 14, 2026).
SPARK = "https://query1.finance.yahoo.com/v7/finance/spark"
SPARK_PRICES = "https://query1.finance.yahoo.com/v8/finance/spark"
BATCH = 20                 # the most securities one request may name (40 were refused with HTTP 400 on December 23, 2026)
AT_ONCE = 4                # requests under way at the same time; each answer takes about 0.2 s
GAP_S = 0.6                # seconds between the starts of two requests: a market's 30 requests take about 18 s
HOST = "query1.finance.yahoo.com"
ZONES = {"HK": "Asia/Hong_Kong", "US": "America/New_York"}
# Seconds between two refreshes: 5 minutes in regular trading, 10 in the thin US trading before the opening and after the close. Faster
# doesn't work for long: on December 23, 2026 the source answered 65 rounds 2 minutes apart (1,950 requests in 130 minutes), then refused
# all. With 5 and 10 minutes it had refused none in the runs of December 22 and 23, the longest with 59 rounds (1,770 requests); a run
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


def _time(x):
    """A moment in UTC seconds (2000 to 2099), or None."""
    x = _num(x)
    return int(x) if x and 946684800 < x < 4102444800 else None


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _list(x) -> list:
    return x if isinstance(x, list) else []


def parse_spark(j) -> dict[str, dict]:
    """Both answer shapes Yahoo has used: {"spark": {"result": [{"symbol", "response": [chart]}]}} and
    {symbol: {"timestamp", "close", "chartPreviousClose", ...}}. Returns symbol -> {t, c, prev, meta}: as many times as prices, each a
    number or None. Whatever has another form counts as "no answer", so that the second source is asked for it."""
    out, j = {}, _dict(j)
    if "spark" in j:
        charts = []
        for x in map(_dict, _list(_dict(j["spark"]).get("result"))):
            r = _dict((_list(x.get("response")) or [None])[0])
            meta = _dict(r.get("meta"))
            quote = _dict((_list(_dict(r.get("indicators")).get("quote")) or [None])[0])
            charts.append((x.get("symbol") or meta.get("symbol"), meta, r.get("timestamp"), quote.get("close")) if r else (None,) * 4)
    else:
        charts = [(sym, r, r["timestamp"], r.get("close")) for sym, r in j.items() if isinstance(r, dict) and "timestamp" in r]
    for sym, meta, t, c in charts:
        if isinstance(sym, str) and sym:
            pairs = [(_time(ti), _num(ci)) for ti, ci in zip(_list(t), _list(c))]
            out[sym] = {"t": [x[0] for x in pairs], "c": [x[1] for x in pairs], "prev": _num(meta.get("chartPreviousClose")) or _num(meta.get("previousClose")), "meta": meta}
    return out


def has_price(d: dict) -> bool:
    return any(x and t for t, x in zip(d["t"], d["c"])) or day_numbers(d["meta"], 0) is not None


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


def split_ratio(a: float, b: float) -> bool:
    """Do two prices differ as after a share split or a consolidation: 3 to 2, 2, 2.5, 3, 4 ... to 1?"""
    r = max(a, b) / min(a, b)
    return r > 1.45 and abs(r * 2 - round(r * 2)) <= 0.02 * r


def previous_close(stored: dict, day: str, earlier: list, answer_prev, regular_answer: bool, market: str, price: float | None = None):
    """The previous session's close for `day`. A regular-session answer's own previous close is right; an
    extended-hours answer's can belong to an older day (on Dec 15, 2026 the US pre-market answer gave Friday's close
    for Tuesday), so for a new day the previous session's last regular price is taken from the answer's earlier
    points or from our own bars of that session, and the day keeps it. On the day of a share split both the price and
    the answer's previous close are in new shares: then the answer's is the right one."""
    if regular_answer and answer_prev:
        return answer_prev
    ours = answer_prev
    if stored.get("day") == day and stored.get("prev"):
        ours = stored["prev"]
    elif earlier:
        ours = earlier[-1][4]
    elif stored.get("day") and stored["day"] < day:
        ours = next((b[4] for b in reversed(stored.get("bars") or []) if session_of(market, b[0]) == "regular"), answer_prev)
    if price and ours and answer_prev and split_ratio(ours, answer_prev) and LB.near(price, [answer_prev], LB.JUMP) and not LB.near(price, [ours], LB.JUMP):
        return answer_prev
    return ours


def bar_day(t_local: int) -> str:
    return datetime.fromtimestamp(int(t_local), timezone.utc).strftime("%Y-%m-%d")


def day_numbers(meta: dict, offset: int) -> dict | None:
    """The regular session so far, as the exchange reports it: {day, t, p, h, l, v} (day on the exchange's clock, time and
    price of the last trade, the day's high, low and volume), or None when the answer doesn't have it."""
    p, h, l, v = (_num(meta.get("regularMarket" + k)) for k in ("Price", "DayHigh", "DayLow", "Volume"))
    t = _time(meta.get("regularMarketTime"))
    if t is None or p is None:
        return None
    return {"day": bar_day(t + offset), "t": t, "p": p, "h": max(h, p) if h else None, "l": min(l, p) if l else None, "v": v}


def trading_hours(metas: list[dict]) -> list[int] | None:
    """[start, end] of the regular session (UTC seconds) as most securities of the answer report it."""
    n: dict[tuple, int] = {}
    for m in metas:
        r = _dict(_dict(_dict(m).get("currentTradingPeriod")).get("regular"))
        k = (_time(r.get("start")), _time(r.get("end")))
        if all(k):
            n[k] = n.get(k, 0) + 1
    return list(max(n, key=n.get)) if n else None


def refused(http) -> bool:
    """The first source has said no in this round, or three times nothing at all."""
    return HOST in getattr(http, "open_circuit", ())


def ask(http: Http, chunk: list[str], params: dict, late, how: dict | None = None, empty: list | None = None, enough: int = 3) -> tuple[dict, str] | None:
    """The answer for up to BATCH securities: (symbol -> prices, its shape), or None when the round's time is over. empty: how many
    lists in a row came back without one price (HTTP 999, a web page, a new format, ...). After `enough` of them the source is left
    alone, as after a refusal."""
    if late():
        return None
    q, how = dict(params, symbols=",".join(chunk)), how or {"timeout": 30, "retries": 1}
    j = http.get_json(SPARK, q, max_age=0, cache=False, **how)
    got = parse_spark(j)
    if not got and params.get("includePrePost") != "true" and not refused(http):               # prices only, better than none
        j = http.get_json(SPARK_PRICES, q, max_age=0, cache=False, **how)
        got = parse_spark(j)
    if empty is not None:
        empty[0] = 0 if any(has_price(d) for d in got.values()) else empty[0] + 1
        if empty[0] >= enough:
            LB.stop(http, HOST, LB.EMPTY)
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


def known(folder: Path, row: dict, market: str, today: str, old_quotes: dict) -> SimpleNamespace:
    """What we have of a security: its stored file, today's bars and price row, the previous close as we know it (ours), and the prices we
    believe (refs): today's last ones, or the last close when there is none yet."""
    path, stored = folder / "bars" / (row["id"].replace(":", "_") + ".json"), {}
    try:
        stored = json.loads(path.read_text())
    except (OSError, ValueError):
        pass
    bars = stored["bars"] if stored.get("day") == today and stored.get("bars") else []
    was, before = old_quotes.get(row["id"]) or [], day_before(market, today)
    last = stored.get("prev") if bars else next((b[4] for b in reversed(stored.get("bars") or []) if session_of(market, b[0]) == "regular"), None)
    close = _num(row.get("p"))
    ours = last if bars or stored.get("day") == before else close if row.get("pd") == before else None
    refs = [was[0], was[3]] if was and bars else [bars[-1][4]] if bars else []
    if not refs or (was and was[4] == "pre"):            # nobody has traded it in today's regular session yet
        refs += [last, close]
    return SimpleNamespace(path=path, stored=stored, bars=bars, was=was if bars else [], old=was, ours=ours, refs=[x for x in refs if x])


def prepared(d: dict, market: str, now_s: int, regular_only: bool) -> dict:
    """An answer with its clock (off) and the exchange's own numbers (full); in a regular-session answer the last trade ends the last bar."""
    first_t = next((x for x in d["t"] if x is not None), None)
    try:
        off = int(d["meta"].get("gmtoffset") or 0)
    except (TypeError, ValueError, OverflowError):
        off = 0
    if not 0 < abs(off) <= 50400:
        off = tz_offset(market, first_t or now_s)
    full, last_x = day_numbers(d["meta"], off), max((x for x in d["t"] if x is not None), default=0)
    if regular_only and not d.get("src") and full and full["t"] >= last_x and (last_x or full["day"] == bar_day(now_s + off)):
        d = dict(d, t=[*d["t"], full["t"]], c=[*d["c"], full["p"]])
    return dict(d, off=off, full=full)


def looked_at(d: dict, k: SimpleNamespace, row: dict, market: str, sess: str, today: str, latest: float, regular_only: bool, jumps: dict, odd) -> tuple[dict, str]:
    """An answer of the first source without what can't be right, and why the rest must not be used yet ("" when it fits what we know).
    The rule is in live_backup.py. latest: no trade can be later than this; odd(why, price): counts what was refused."""
    full, meta = d["full"], d["meta"]
    pts = [(t, c) for t, c in zip(d["t"], d["c"]) if t and c]
    last_t = max([t for t, _ in pts[-1:]] + ([full["t"]] if full else []), default=0)
    currency = meta.get("currency")
    if currency and row.get("c") and currency != row["c"]:
        return d, LB.CURRENCY
    if last_t > latest or any(t > latest for t, _ in pts):
        return d, LB.FUTURE
    if regular_only and k.was and k.was[3] and len(k.was) < 11 and last_t < k.was[2] - LB.OLD_S and k.was[2] <= latest:
        return d, LB.OLDER
    why, p = "", None
    if not regular_only:
        # extended hours: the regular session's price is the exchange's own number; the thin trades around it are judged by themselves
        thin = [(t, c) for t, c in pts if session_of(market, t + d["off"]) == sess and bar_day(t + d["off"]) == today]
        p = full["p"] if full and full["day"] == today else None
        why = LB.doubt(p, None, k.refs, None) if p else ""
        refs = [*k.refs, k.ours, p if not why else None]
        if thin and LB.doubt(thin[-1][1], None, refs, None):
            if not LB.again(jumps, row["id"] + "/" + sess, 0, thin[-1][1], thin[-1][0], None, refs, None):
                odd(LB.LARGE, thin[-1][1])
                keep = [(t, c) for t, c in pts if (t, c) not in thin]
                d, pts = dict(d, t=[t for t, _ in keep], c=[c for _, c in keep]), keep
        elif thin:
            jumps.pop(row["id"] + "/" + sess, None)
    elif pts:
        p, traded = pts[-1][1], bar_day(pts[-1][0] + d["off"]) == today       # an answer of an older day has an older previous close
        why = LB.doubt(p, d.get("prev"), k.refs or [d.get("prev")], k.ours if traded else None)
    # a single wrong price in the middle of the day would stay in the bars, the day's high or its low
    refs = [x for x in [*k.refs, k.ours, p, pts[-1][1] if pts else None] if x]
    if not why and refs:
        bad = [c for _, c in pts if not LB.within(c, refs)]
        if bad:
            odd(LB.POINT, bad[0])
            d = dict(d, c=[None if c in bad else c for c in d["c"]])
        if full:
            d["full"] = dict(full, **{x: full[x] if full[x] and LB.within(full[x], refs) else None for x in ("h", "l")})
    return dict(d, p=p), why


def run(out: Path, market: str, index_rows: list[dict], http: Http, budget_s: float = 420, now: datetime | None = None,
        sess: str | None = None, gently: bool = False, backup: Http | None = None, main: bool = True, jumps: dict | None = None, delay: float = 0) -> dict:
    """One refresh of one market: fetch, check, merge with today's stored bars, write quotes.json and the bars files. Every security is
    counted once: "ok" was read now, "kept" gave no usable answer now and keeps its earlier prices of today, "failed" has none today.
    "quiet" lists the ones that were read but that nobody has traded today: the answer's last trade is from an earlier day.
    gently: the source refused last time, so one request goes first, and the others only when it is answered.
    backup: the reader of the second source, asked in the same round for what the first one didn't answer or what looks wrong;
    main=False: the first source rests, so only the second is asked. jumps: large moves that wait for a second reading (live_backup.py).
    delay: seconds between `now` and this call."""
    now = now or datetime.now(timezone.utc)
    sess = sess or phase(market, now)[0]
    jumps = {} if jumps is None else jumps
    params = dict(FETCH.get(sess if market == "US" else "regular", FETCH["regular"]), range="1d")
    regular_only = params.get("includePrePost") != "true"
    today, now_s = local(market, now).strftime("%Y-%m-%d"), int(now.timestamp())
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
    how, empty = {"timeout": 15, "waits": LB.WAITS} if backup is not None else None, [0]
    first = [ask(http, chunks[0], params, late, how, empty, 1)] if main and gently and chunks else []
    if not main or (first and not (first[0] or ({},))[0]):
        answers = first + [None] * (len(chunks) - len(first))
    else:
        with ThreadPoolExecutor(AT_ONCE) as pool:
            answers = first + list(pool.map(lambda c: ask(http, c, params, late, how, empty), chunks[len(first):]))
    shapes = {(a or ({}, "not asked"))[1] for a in answers}                 # not asked: the round's time was over; what we have stays

    # every answer of the first source is checked against what we know; what looks wrong counts as not answered until it is confirmed
    odd, odd_names = {}, []

    def refuse(src: int, row: dict, price, why: str) -> None:
        k = f"{LB.NAMES[src]}: {why}"
        odd[k] = odd.get(k, 0) + 1
        if len(odd_names) < 8:
            odd_names.append([row["id"], LB.NAMES[src], price, (have[row["id"]].refs or [None])[0], why])
    latest = lambda: now_s + delay + time.time() - t0 + LB.FUTURE_S    # noqa: E731
    have = {r["id"]: known(folder, r, market, today, old_quotes) for r in rows}
    has = {s: prepared(d, market, now_s, regular_only) for a in answers if a for s, d in a[0].items() if s in by_sym and has_price(d)}
    metas = [d["meta"] for d in has.values()]
    end = latest()
    yahoo = {s: looked_at(d, have[by_sym[s]["id"]], by_sym[s], market, sess, today, end, regular_only, jumps, lambda why, p, r=by_sym[s]: refuse(0, r, p, why)) for s, d in has.items()}
    traded_today = lambda d: any(t and c and bar_day(t + d["off"]) == today for t, c in zip(d["t"], d["c"])) or bool(d["full"]) and d["full"]["day"] == today   # noqa: E731
    lacking = [by_sym[s] for s in syms if s not in yahoo or yahoo[s][1]]
    # from the second source: in regular trading, and once more for the closing price
    lt = local(market, now)
    mins, (open_, close) = lt.hour * 60 + lt.minute, regular(market, today)
    asked_too = backup is not None and open_ <= mins < close + 35
    # an hour after the opening the first source knows no trade of today at all: a holiday, or it sends old answers. 60 names of the other one tell
    old_news = asked_too and mins > open_ + 60 and len(has) > len(syms) / 2 and not any(traded_today(d) for d in has.values())
    probe = [by_sym[s] for s in syms if not yahoo.get(s, (0, 1))[1]][:LB.BATCH] if old_news else []
    asked_too = asked_too and bool(lacking or probe)
    spare = LB.fetch(backup, lacking + probe, late) if asked_too else {}
    spare = {i: prepared(d, market, now_s, True) for i, d in spare.items()}
    if probe and any(d.get("traded") and traded_today(d) for d in spare.values()):
        spare.update({i: prepared(d, market, now_s, True) for i, d in LB.fetch(backup, [r for r in rows if r["id"] not in spare], late).items()})
    t_read, by, end = time.time() - t0, [0, 0], latest()

    def choose(sym: str, row: dict, k: SimpleNamespace) -> tuple[dict | None, int]:
        """The answer that counts for one security, and its source (0 or 1); None: neither can be used now."""
        (d, why), s, sid = yahoo.get(sym, (None, "")), spare.get(row["id"]), row["id"]
        if d and not why and not (s and s.get("traded") and traded_today(s) and not traded_today(d)):
            jumps.pop(sid, None)
            return d, 0
        no = LB.believable(s, s["full"]["day"] if s["full"] else "", today, end, k.ours, k.refs or [s.get("prev")], k.was[2] if k.was else None) if s else None
        unsure, refs = (LB.CLOSE, LB.LARGE), k.refs or [x for x in ((d or s or {}).get("prev"),) if x]
        if d and why in unsure:
            prev, ours = (d.get("prev"), k.ours) if regular_only else (None, None)
            if s and no not in (LB.NO_TRADE, LB.FUTURE) and LB.agree(d["p"], prev, s, why):
                jumps.pop(sid, None)                             # both say the same: a real move, or a split
                return d, 0
            trade = max([t for t, c in zip(d["t"], d["c"]) if t and c], default=(d["full"] or {}).get("t", 0))
            if no != "" and not (no in unsure and LB.within(s["c"][0], refs)) and LB.again(jumps, sid, 0, d["p"], trade, prev, refs, ours):
                return d, 0
        if why:
            refuse(0, row, d.get("p") or (d["full"] or {}).get("p"), why)
        if no == "":
            jumps.pop(sid, None)
            return s, 1
        if no == LB.NO_TRADE and s["full"] and why not in unsure:              # an answer: nobody has traded it today
            return dict(s, t=[], c=[], src=0, full=dict(s["full"], day=min(s["full"]["day"], day_before(market, today)))), 0
        if no in unsure and not (why in unsure and LB.within(d["p"], refs)) and LB.again(jumps, sid, 1, s["c"][0], s["t"][0], s.get("prev"), refs, k.ours):
            return s, 1
        if no and no != LB.NO_TRADE:
            refuse(1, row, s["c"][0], no)
        return (d if d and not why else None), 0

    for sym in syms:
        row = by_sym[sym]
        k = have[row["id"]]
        d, src = choose(sym, row, k)
        stored, now_stored, was = k.stored, k.bars, k.old
        off, full, meta = (d["off"], d["full"], d["meta"]) if d else (tz_offset(market, now_s), None, {})
        t = d["t"] if d else []
        if d and (src or regular_only):
            # a regular-session answer: the closing auction's print (16:00:00 New York, 16:10 Hong Kong) is the
            # day's close, so it ends the last regular bar instead of opening an after-hours one
            shut = lambda x: regular(market, bar_day(x + off))[1] * 60    # noqa: E731
            t = [x if x is None or (x + off) % 86400 < shut(x) else x - (x + off) % 86400 + shut(x) - 1 for x in t]
        new = five_minute_bars(t, d["c"], off, defer_open=True) if d else []
        if new and now_stored and bar_day(new[-1][0]) < today:
            new = []                                       # an old answer never replaces what we have of today
        # the source did answer, and its last trade is from an earlier day: nobody has traded it in today's regular session
        untraded = bool(full) and full["day"] < today and not any(session_of(market, b[0]) == "regular" for b in now_stored)
        if src:
            day, last_t, ours, theirs = today, d["t"][0], k.ours, d.get("prev")
            bars = fill_opens(add_price(now_stored, int(t[0]) + off, d["c"][0]), market)
            # our own previous close, unless ours is not of the day before, or both sources (or two readings) say that a split has changed it
            gap = abs(theirs / ours - 1) if ours and theirs else 0
            prev = ours if ours and gap <= LB.OTHER_CLOSE and (now_stored or not theirs or gap > LB.SAME_CLOSE) else theirs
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
            prev = previous_close(stored, day, earlier, d.get("prev"), regular_only, market, bars[-1][4])
            last_t = max(x for x, y in zip(d["t"], d["c"]) if x and y)
        elif now_stored:
            bars, day, prev = now_stored, today, stored.get("prev")               # keep what we had
            last_t = (was or [None, None, None])[2] or bars[-1][0] - stored.get("tz_offset", off)
            kept += not untraded
        elif untraded:
            ok += 1
            quiet.append(row["id"])
            continue
        else:
            failed += 1
            missing.append(row["id"])
            if was and bar_day(was[2] + off) > str(row.get("pd") or "9"):      # the last good price of an earlier day, when no closing price has replaced it
                quotes[row["id"]] = was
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
        if new and not src and len(was) > 10 and was[10] and now_stored and end >= was[2] > last_t:
            # Yahoo is back, but in Hong Kong it is 15 minutes late: the backup's newer price stays until Yahoo has caught up
            price, last_t, regular_last, src, nums = was[0], was[2], was[3], was[10], [nums[0], *[f(x for x in y if x) if any(y) else None for f, y in
                                                                      ((max, (nums[1], was[6])), (min, (nums[2], was[7])), (max, (nums[3], was[8])))], nums[4]]
        quotes[row["id"]] = [price, prev, last_t, regular_last, session_of(market, last[0]), *nums] + ([src] if src else [])
        newest = max(newest or "", day)
        k.path.write_text(json.dumps(dict({"id": row["id"], "day": day, "prev": prev, "tz_offset": off, "t_last": last_t, "bars": bars}, **({"src": src} if src else {})),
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
            "by": by, "refused": main and refused(http), "share": round(len(has) / max(1, len(syms)), 3), "asked_backup": len(lacking) + len(probe) if asked_too else 0, "odd": odd, "odd_names": odd_names,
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
